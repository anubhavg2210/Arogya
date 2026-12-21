"""Service logic for the authenticated Medical Document Vault (/api/records)."""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from typing import Any

from fastapi import UploadFile

from app.exceptions import InvalidParametersError, NotFoundError
from app.repositories.records_base import HealthRecordRepository
from app.repositories.user_data_base import UserDataRepository
from app.schemas.common import ApiResponse, ResponseMeta
from app.schemas.family_plans import UserProfile
from app.schemas.records import (
    DeleteRecordData,
    RecordType,
    StoredRecord,
    UpdateRecordRequest,
    WipeRecordsData,
)
from app.services.document_validation import validate_medical_document_upload

_VAULT_PRIVACY_NOTE = (
    "Stored medical documents and binary files are owner-scoped, encrypted at rest in "
    "database storage, protected by RLS, and accessible only with a verified Bearer token."
)


def _vault_meta(
    repo: HealthRecordRepository,
    *,
    count: int | None = None,
    total: int | None = None,
    limit: int | None = None,
    offset: int | None = None,
) -> ResponseMeta:
    is_persistent = bool(getattr(repo, "is_persistent", False))
    notes = [
        (
            "Medical documents are persisted in PostgreSQL with owner-scoped access."
            if is_persistent
            else "Medical documents are stored in a local DEMO-ONLY in-memory repository."
        ),
        _VAULT_PRIVACY_NOTE,
    ]
    kwargs: dict[str, Any] = {
        "source": "provider_supplied" if is_persistent else "synthetic_demo",
        "data_status": "unverified" if is_persistent else "synthetic",
        "last_verified": None,
        "notes": notes,
    }
    if count is not None:
        kwargs["count"] = count
    if total is not None:
        kwargs["total"] = total
    if limit is not None:
        kwargs["limit"] = limit
    if offset is not None:
        kwargs["offset"] = offset
    return ResponseMeta(**kwargs)


def _parse_json_list_field(raw: str | None, field_name: str) -> list[dict[str, Any]]:
    if raw is None or not raw.strip():
        return []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise InvalidParametersError(
            code="validation_error",
            message=f"'{field_name}' must be valid JSON.",
            details={"field": field_name},
        ) from exc
    if not isinstance(parsed, list):
        raise InvalidParametersError(
            code="validation_error",
            message=f"'{field_name}' must be a JSON array.",
            details={"field": field_name},
        )
    return [item for item in parsed[:50] if isinstance(item, dict)]


async def create_record(
    *,
    record_repo: HealthRecordRepository,
    user_repo: UserDataRepository,
    user: UserProfile,
    member_id: str,
    record_type: RecordType,
    title: str | None,
    record_date: date | None,
    summary: str | None,
    ocr_raw_text: str | None,
    extracted_medicines_json: str | None,
    extracted_tests_json: str | None,
    source_tag: str | None,
    notes: str | None,
    upload: UploadFile | None,
    max_upload_bytes: int,
) -> ApiResponse[StoredRecord]:
    if not user.privacy_consent_accepted:
        raise InvalidParametersError(
            code="privacy_consent_required",
            message="Grant health data storage consent before saving medical documents.",
            details={"field": "privacy_consent_accepted"},
        )

    clean_member_id = (member_id or "").strip()
    if not clean_member_id:
        raise InvalidParametersError(
            code="validation_error",
            message="'member_id' is required.",
            details={"field": "member_id"},
        )

    member = user_repo.get_member(user.user_id, clean_member_id)
    if member is None:
        raise NotFoundError(
            code="member_not_found",
            message="Family member was not found.",
            details={},
        )

    clean_summary = (summary or "").strip() or None
    clean_ocr = (ocr_raw_text or "").strip() or None
    clean_notes = (notes or "").strip() or None
    clean_source = (source_tag or "").strip()[:120] or "User Upload"

    validated = None
    if upload is not None:
        validated = await validate_medical_document_upload(
            upload, max_upload_bytes=max_upload_bytes
        )

    if validated is None and clean_summary is None and clean_ocr is None and clean_notes is None:
        raise InvalidParametersError(
            code="validation_error",
            message="Attach a valid file or provide document notes/summary to save.",
            details={"field": "file"},
        )

    default_label = {
        "prescription": "Prescription",
        "lab_report": "Diagnostic Report",
        "bill": "Medical Bill",
    }[record_type]
    eff_date = record_date or datetime.now(timezone.utc).date()
    clean_title = (title or "").strip()[:200]
    if not clean_title:
        clean_title = (
            validated.safe_filename
            if validated is not None
            else f"{default_label} ({eff_date.isoformat()})"
        )

    meds = _parse_json_list_field(extracted_medicines_json, "extracted_medicines_json")
    tests = _parse_json_list_field(extracted_tests_json, "extracted_tests_json")

    stored = record_repo.create_record(
        user_id=user.user_id,
        member_id=clean_member_id,
        record_type=record_type,
        title=clean_title,
        record_date=eff_date,
        original_filename=validated.safe_filename if validated else None,
        mime_type=validated.mime_type if validated else None,
        file_size_bytes=validated.size_bytes if validated else None,
        file_sha256=validated.sha256_hex if validated else None,
        file_bytes=validated.raw_bytes if validated else None,
        summary=clean_summary[:2000] if clean_summary else None,
        ocr_raw_text=clean_ocr[:12000] if clean_ocr else None,
        extracted_medicines=meds,
        extracted_tests=tests,
        source_tag=clean_source,
        notes=clean_notes[:2000] if clean_notes else None,
    )
    if stored is None:
        raise NotFoundError(
            code="member_not_found",
            message="Family member was not found.",
            details={},
        )
    return ApiResponse(data=stored, meta=_vault_meta(record_repo), error=None)


def list_records(
    *,
    record_repo: HealthRecordRepository,
    user_repo: UserDataRepository,
    user: UserProfile,
    member_id: str | None = None,
    record_type: RecordType | None = None,
    query: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> ApiResponse[list[StoredRecord]]:
    if date_from is not None and date_to is not None and date_from > date_to:
        raise InvalidParametersError(
            code="validation_error",
            message="'date_from' cannot be after 'date_to'.",
            details={"date_from": date_from.isoformat(), "date_to": date_to.isoformat()},
        )
    if member_id is not None and user_repo.get_member(user.user_id, member_id) is None:
        return ApiResponse(
            data=[],
            meta=_vault_meta(record_repo, count=0, total=0, limit=limit, offset=offset),
            error=None,
        )
    items, total = record_repo.list_records(
        user.user_id,
        member_id=member_id,
        record_type=record_type,
        query=query,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )
    return ApiResponse(
        data=items,
        meta=_vault_meta(
            record_repo, count=len(items), total=total, limit=limit, offset=offset
        ),
        error=None,
    )


def get_record(
    *,
    record_repo: HealthRecordRepository,
    user: UserProfile,
    record_id: str,
) -> ApiResponse[StoredRecord]:
    item = record_repo.get_record(user.user_id, record_id)
    if item is None:
        raise NotFoundError(
            code="record_not_found",
            message="Medical record was not found.",
            details={},
        )
    return ApiResponse(data=item, meta=_vault_meta(record_repo), error=None)


def get_record_file(
    *,
    record_repo: HealthRecordRepository,
    user: UserProfile,
    record_id: str,
) -> tuple[bytes, str, str]:
    blob = record_repo.get_record_file(user.user_id, record_id)
    if blob is None:
        raise NotFoundError(
            code="record_file_not_found",
            message="Stored document file was not found.",
            details={},
        )
    return blob


def update_record(
    *,
    record_repo: HealthRecordRepository,
    user_repo: UserDataRepository,
    user: UserProfile,
    record_id: str,
    payload: UpdateRecordRequest,
) -> ApiResponse[StoredRecord]:
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise InvalidParametersError(
            code="validation_error",
            message="Provide at least one allowed field to update.",
            details={},
        )
    if "member_id" in updates:
        if updates["member_id"] is None:
            raise InvalidParametersError(
                code="validation_error",
                message="'member_id' cannot be null.",
                details={"field": "member_id"},
            )
        if user_repo.get_member(user.user_id, updates["member_id"]) is None:
            raise NotFoundError(
                code="member_not_found",
                message="Target family member was not found.",
                details={},
            )
    if "title" in updates and updates["title"] is None:
        raise InvalidParametersError(
            code="validation_error",
            message="'title' cannot be null.",
            details={"field": "title"},
        )
    if "record_type" in updates and updates["record_type"] is None:
        raise InvalidParametersError(
            code="validation_error",
            message="'record_type' cannot be null.",
            details={"field": "record_type"},
        )

    updated = record_repo.update_record(user.user_id, record_id, updates)
    if updated is None:
        raise NotFoundError(
            code="record_not_found",
            message="Medical record was not found.",
            details={},
        )
    return ApiResponse(data=updated, meta=_vault_meta(record_repo), error=None)


def delete_record(
    *,
    record_repo: HealthRecordRepository,
    user: UserProfile,
    record_id: str,
) -> ApiResponse[DeleteRecordData]:
    if not record_repo.delete_record(user.user_id, record_id):
        raise NotFoundError(
            code="record_not_found",
            message="Medical record was not found.",
            details={},
        )
    return ApiResponse(
        data=DeleteRecordData(deleted=True, record_id=record_id),
        meta=_vault_meta(record_repo),
        error=None,
    )


def wipe_all_records(
    *,
    record_repo: HealthRecordRepository,
    user: UserProfile,
) -> ApiResponse[WipeRecordsData]:
    deleted_count = record_repo.delete_all_for_user(user.user_id)
    return ApiResponse(
        data=WipeRecordsData(deleted_count=deleted_count),
        meta=_vault_meta(record_repo),
        error=None,
    )
