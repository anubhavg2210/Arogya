"""PostgreSQL/Supabase repository for the authenticated Medical Document Vault."""

from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine, RowMapping

from app.repositories.records_base import HealthRecordRepository
from app.schemas.records import RecordType, StoredRecord


def _parse_uuid(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return str(uuid.UUID(str(value).strip()))
    except (ValueError, TypeError, AttributeError):
        return None


def _decode_json_list(val: Any) -> list[dict[str, Any]]:
    if isinstance(val, list):
        return [item for item in val if isinstance(item, dict)]
    if isinstance(val, str):
        try:
            parsed = json.loads(val)
            if isinstance(parsed, list):
                return [item for item in parsed if isinstance(item, dict)]
        except json.JSONDecodeError:
            return []
    return []


def _row_to_record(row: RowMapping) -> StoredRecord:
    return StoredRecord(
        record_id=str(row["record_id"]),
        member_id=str(row["member_id"]),
        member_name=row.get("member_name"),
        record_type=row["record_type"],
        title=str(row.get("title") or row.get("original_filename") or "Medical Document"),
        record_date=row.get("record_date"),
        original_filename=row.get("original_filename"),
        mime_type=row.get("mime_type"),
        file_size_bytes=row.get("file_size_bytes"),
        file_sha256=row.get("file_sha256"),
        has_file=bool(row.get("has_file", False)),
        summary=row.get("ai_summary"),
        ocr_raw_text=row.get("ocr_raw_text"),
        extracted_medicines=_decode_json_list(row.get("extracted_medicines_json")),
        extracted_tests=_decode_json_list(row.get("extracted_tests_json")),
        source_tag=str(row.get("source_tag") or "User Upload"),
        notes=row.get("notes"),
        uploaded_at=row.get("uploaded_at") or datetime.now(timezone.utc),
    )


_RECORD_SELECT = """
    hr.record_id,
    hr.member_id,
    fm.name AS member_name,
    hr.record_type,
    hr.title,
    hr.record_date,
    hr.original_filename,
    hr.mime_type,
    hr.file_size_bytes,
    hr.file_sha256,
    EXISTS (
        SELECT 1 FROM health_record_files hrf WHERE hrf.record_id = hr.record_id
    ) AS has_file,
    hr.ai_summary,
    hr.ocr_raw_text,
    hr.extracted_medicines_json,
    hr.extracted_tests_json,
    hr.source_tag,
    hr.notes,
    hr.uploaded_at
"""


class PostgresHealthRecordRepository(HealthRecordRepository):
    """Owner-scoped, RLS-backed PostgreSQL adapter for stored medical documents."""

    is_persistent: bool = True

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def create_record(
        self,
        *,
        user_id: str,
        member_id: str,
        record_type: RecordType,
        title: str,
        record_date: date | None,
        original_filename: str | None,
        mime_type: str | None,
        file_size_bytes: int | None,
        file_sha256: str | None,
        file_bytes: bytes | None,
        summary: str | None,
        ocr_raw_text: str | None,
        extracted_medicines: list[dict[str, Any]],
        extracted_tests: list[dict[str, Any]],
        source_tag: str,
        notes: str | None,
    ) -> StoredRecord | None:
        uid = _parse_uuid(user_id)
        mid = _parse_uuid(member_id)
        if uid is None or mid is None:
            return None
        with self._engine.begin() as conn:
            owned = conn.execute(
                text(
                    """
                    SELECT name
                    FROM family_members
                    WHERE member_id = CAST(:mid AS uuid)
                      AND user_id = CAST(:uid AS uuid)
                    """
                ),
                {"mid": mid, "uid": uid},
            ).first()
            if owned is None:
                return None
            member_name = str(owned[0])
            row = conn.execute(
                text(
                    """
                    INSERT INTO health_records (
                        member_id, record_type, title, record_date,
                        original_filename, mime_type, file_size_bytes, file_sha256,
                        ai_summary, ocr_raw_text,
                        extracted_medicines_json, extracted_tests_json,
                        source_tag, notes
                    )
                    VALUES (
                        CAST(:mid AS uuid), :record_type, :title, :record_date,
                        :original_filename, :mime_type, :file_size_bytes, :file_sha256,
                        :ai_summary, :ocr_raw_text,
                        CAST(:meds AS jsonb), CAST(:tests AS jsonb),
                        :source_tag, :notes
                    )
                    RETURNING record_id, member_id, record_type, title, record_date,
                              original_filename, mime_type, file_size_bytes, file_sha256,
                              ai_summary, ocr_raw_text,
                              extracted_medicines_json, extracted_tests_json,
                              source_tag, notes, uploaded_at
                    """
                ),
                {
                    "mid": mid,
                    "record_type": record_type,
                    "title": title,
                    "record_date": record_date,
                    "original_filename": original_filename,
                    "mime_type": mime_type,
                    "file_size_bytes": file_size_bytes,
                    "file_sha256": file_sha256,
                    "ai_summary": summary,
                    "ocr_raw_text": ocr_raw_text,
                    "meds": json.dumps(extracted_medicines),
                    "tests": json.dumps(extracted_tests),
                    "source_tag": source_tag,
                    "notes": notes,
                },
            ).mappings().one()

            has_file = False
            if file_bytes is not None and mime_type and file_size_bytes is not None and file_sha256:
                conn.execute(
                    text(
                        """
                        INSERT INTO health_record_files (
                            record_id, mime_type, file_size_bytes, file_sha256, file_bytes
                        )
                        VALUES (
                            CAST(:rid AS uuid), :mime_type, :file_size_bytes, :file_sha256, :file_bytes
                        )
                        """
                    ),
                    {
                        "rid": str(row["record_id"]),
                        "mime_type": mime_type,
                        "file_size_bytes": file_size_bytes,
                        "file_sha256": file_sha256,
                        "file_bytes": file_bytes,
                    },
                )
                has_file = True

            data = dict(row)
            data["member_name"] = member_name
            data["has_file"] = has_file
            return _row_to_record(data)  # type: ignore[arg-type]

    def list_records(
        self,
        user_id: str,
        *,
        member_id: str | None = None,
        record_type: RecordType | None = None,
        query: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[StoredRecord], int]:
        uid = _parse_uuid(user_id)
        if uid is None:
            return ([], 0)
        where_parts = ["fm.user_id = CAST(:uid AS uuid)"]
        params: dict[str, Any] = {"uid": uid, "limit": limit, "offset": offset}
        if member_id is not None:
            mid = _parse_uuid(member_id)
            if mid is None:
                return ([], 0)
            where_parts.append("hr.member_id = CAST(:mid AS uuid)")
            params["mid"] = mid
        if record_type is not None:
            where_parts.append("hr.record_type = :record_type")
            params["record_type"] = record_type
        if date_from is not None:
            where_parts.append("COALESCE(hr.record_date, (hr.uploaded_at AT TIME ZONE 'UTC')::date) >= :date_from")
            params["date_from"] = date_from
        if date_to is not None:
            where_parts.append("COALESCE(hr.record_date, (hr.uploaded_at AT TIME ZONE 'UTC')::date) <= :date_to")
            params["date_to"] = date_to
        if query and query.strip():
            where_parts.append(
                """
                (
                    COALESCE(hr.title, '') ILIKE :q_like
                    OR COALESCE(hr.original_filename, '') ILIKE :q_like
                    OR COALESCE(hr.ai_summary, '') ILIKE :q_like
                    OR COALESCE(hr.ocr_raw_text, '') ILIKE :q_like
                    OR COALESCE(hr.notes, '') ILIKE :q_like
                    OR COALESCE(fm.name, '') ILIKE :q_like
                )
                """
            )
            params["q_like"] = f"%{query.strip()}%"

        where_sql = " AND ".join(where_parts)
        with self._engine.connect() as conn:
            total = int(
                conn.execute(
                    text(
                        f"""
                        SELECT COUNT(*)
                        FROM health_records hr
                        JOIN family_members fm ON fm.member_id = hr.member_id
                        WHERE {where_sql}
                        """
                    ),
                    params,
                ).scalar_one()
            )
            rows = conn.execute(
                text(
                    f"""
                    SELECT {_RECORD_SELECT}
                    FROM health_records hr
                    JOIN family_members fm ON fm.member_id = hr.member_id
                    WHERE {where_sql}
                    ORDER BY COALESCE(hr.record_date, (hr.uploaded_at AT TIME ZONE 'UTC')::date) DESC,
                             hr.uploaded_at DESC,
                             hr.record_id DESC
                    LIMIT :limit OFFSET :offset
                    """
                ),
                params,
            ).mappings().all()
            return ([_row_to_record(r) for r in rows], total)

    def get_record(self, user_id: str, record_id: str) -> StoredRecord | None:
        uid = _parse_uuid(user_id)
        rid = _parse_uuid(record_id)
        if uid is None or rid is None:
            return None
        with self._engine.connect() as conn:
            row = conn.execute(
                text(
                    f"""
                    SELECT {_RECORD_SELECT}
                    FROM health_records hr
                    JOIN family_members fm ON fm.member_id = hr.member_id
                    WHERE hr.record_id = CAST(:rid AS uuid)
                      AND fm.user_id = CAST(:uid AS uuid)
                    """
                ),
                {"rid": rid, "uid": uid},
            ).mappings().first()
            return _row_to_record(row) if row is not None else None

    def get_record_file(
        self, user_id: str, record_id: str
    ) -> tuple[bytes, str, str] | None:
        uid = _parse_uuid(user_id)
        rid = _parse_uuid(record_id)
        if uid is None or rid is None:
            return None
        with self._engine.connect() as conn:
            row = conn.execute(
                text(
                    """
                    SELECT hrf.file_bytes, hrf.mime_type, hr.original_filename
                    FROM health_record_files hrf
                    JOIN health_records hr ON hr.record_id = hrf.record_id
                    JOIN family_members fm ON fm.member_id = hr.member_id
                    WHERE hrf.record_id = CAST(:rid AS uuid)
                      AND fm.user_id = CAST(:uid AS uuid)
                    """
                ),
                {"rid": rid, "uid": uid},
            ).mappings().first()
            if row is None:
                return None
            return (
                bytes(row["file_bytes"]),
                str(row["mime_type"]),
                str(row.get("original_filename") or "medical_document"),
            )

    def update_record(
        self,
        user_id: str,
        record_id: str,
        updates: dict[str, Any],
    ) -> StoredRecord | None:
        uid = _parse_uuid(user_id)
        rid = _parse_uuid(record_id)
        if uid is None or rid is None:
            return None
        allowed_map = {
            "member_id": "member_id",
            "record_type": "record_type",
            "title": "title",
            "record_date": "record_date",
            "summary": "ai_summary",
            "notes": "notes",
        }
        set_parts: list[str] = []
        params: dict[str, Any] = {"rid": rid, "uid": uid}

        with self._engine.begin() as conn:
            if "member_id" in updates and updates["member_id"] is not None:
                new_mid = _parse_uuid(updates["member_id"])
                if new_mid is None:
                    return None
                owned_target = conn.execute(
                    text(
                        """
                        SELECT 1
                        FROM family_members
                        WHERE member_id = CAST(:mid AS uuid)
                          AND user_id = CAST(:uid AS uuid)
                        """
                    ),
                    {"mid": new_mid, "uid": uid},
                ).first()
                if owned_target is None:
                    return None
                set_parts.append("member_id = CAST(:new_mid AS uuid)")
                params["new_mid"] = new_mid

            for key, val in updates.items():
                if key == "member_id" or key not in allowed_map:
                    continue
                col = allowed_map[key]
                set_parts.append(f"{col} = :{key}")
                params[key] = val

            if set_parts:
                updated = conn.execute(
                    text(
                        f"""
                        UPDATE health_records hr
                        SET {", ".join(set_parts)}
                        FROM family_members fm
                        WHERE hr.member_id = fm.member_id
                          AND hr.record_id = CAST(:rid AS uuid)
                          AND fm.user_id = CAST(:uid AS uuid)
                        RETURNING hr.record_id
                        """
                    ),
                    params,
                ).first()
                if updated is None:
                    return None

            row = conn.execute(
                text(
                    f"""
                    SELECT {_RECORD_SELECT}
                    FROM health_records hr
                    JOIN family_members fm ON fm.member_id = hr.member_id
                    WHERE hr.record_id = CAST(:rid AS uuid)
                      AND fm.user_id = CAST(:uid AS uuid)
                    """
                ),
                {"rid": rid, "uid": uid},
            ).mappings().first()
            return _row_to_record(row) if row is not None else None

    def delete_record(self, user_id: str, record_id: str) -> bool:
        uid = _parse_uuid(user_id)
        rid = _parse_uuid(record_id)
        if uid is None or rid is None:
            return False
        with self._engine.begin() as conn:
            res = conn.execute(
                text(
                    """
                    DELETE FROM health_records hr
                    USING family_members fm
                    WHERE hr.member_id = fm.member_id
                      AND hr.record_id = CAST(:rid AS uuid)
                      AND fm.user_id = CAST(:uid AS uuid)
                    """
                ),
                {"rid": rid, "uid": uid},
            )
            return int(res.rowcount or 0) > 0

    def delete_all_for_user(self, user_id: str) -> int:
        uid = _parse_uuid(user_id)
        if uid is None:
            return 0
        with self._engine.begin() as conn:
            res = conn.execute(
                text(
                    """
                    DELETE FROM health_records hr
                    USING family_members fm
                    WHERE hr.member_id = fm.member_id
                      AND fm.user_id = CAST(:uid AS uuid)
                    """
                ),
                {"uid": uid},
            )
            return int(res.rowcount or 0)
