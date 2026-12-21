"""Service logic for temporary QR-based doctor record sharing."""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from app.exceptions import AppError, InvalidParametersError, NotFoundError
from app.repositories.shares_base import ShareRepository
from app.repositories.user_data_base import UserDataRepository
from app.schemas.common import ApiResponse, ResponseMeta
from app.schemas.family_plans import UserProfile
from app.schemas.shares import (
    CreateShareRequest,
    DoctorShareView,
    RevokeAllSharesData,
    RevokeShareData,
    ShareAccessLogItem,
    ShareBasicProfile,
    ShareCreatedData,
    SharedReportView,
    ShareStatus,
    ShareSummary,
)

_TOKEN_FORMAT_RE = re.compile(r"^[A-Za-z0-9_\-]{32,128}$")

_SHARE_SECURITY_NOTE = (
    "Share tokens use 256-bit CSPRNG entropy; only SHA-256 hashes are stored server-side. "
    "Doctors receive read-only snapshots of explicitly selected records with no account access."
)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _hash_client_ip(client_ip: str | None, share_id: str) -> str:
    raw = f"{share_id}:{client_ip or 'unknown'}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def summarize_user_agent(user_agent: str | None) -> str:
    """Convert raw User-Agent into a coarse, non-fingerprinting label."""
    if not user_agent or not user_agent.strip():
        return "Unknown browser"
    ua = user_agent.lower()
    if any(tok in ua for tok in ("iphone", "android", "mobile")):
        device = "Mobile"
    elif "ipad" in ua or "tablet" in ua:
        device = "Tablet"
    else:
        device = "Desktop"

    if "edg/" in ua:
        browser = "Edge"
    elif "chrome/" in ua and "chromium" not in ua:
        browser = "Chrome"
    elif "firefox/" in ua:
        browser = "Firefox"
    elif "safari/" in ua and "chrome/" not in ua:
        browser = "Safari"
    elif "curl" in ua or "python-httpx" in ua or "testclient" in ua:
        browser = "API Client"
    else:
        browser = "Browser"
    return f"{device} · {browser}"


def _derive_status(row: dict[str, Any], now: datetime) -> ShareStatus:
    if row.get("revoked_at") is not None:
        return "revoked"
    if row["expires_at"] <= now:
        return "expired"
    return "active"


def _share_meta(
    repo: ShareRepository,
    *,
    count: int | None = None,
    total: int | None = None,
    extra_notes: list[str] | None = None,
) -> ResponseMeta:
    is_persistent = bool(getattr(repo, "is_persistent", False))
    notes = [
        (
            "Temporary doctor shares are persisted in PostgreSQL with owner-scoped controls."
            if is_persistent
            else "Temporary doctor shares are stored in a local DEMO-ONLY in-memory repository."
        ),
        _SHARE_SECURITY_NOTE,
    ]
    if extra_notes:
        notes.extend(extra_notes)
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
    return ResponseMeta(**kwargs)


def _row_to_summary(row: dict[str, Any], now: datetime) -> ShareSummary:
    records = row.get("shared_records_json") or []
    titles = [str(r.get("title") or "Untitled Record") for r in records if isinstance(r, dict)]
    return ShareSummary(
        share_id=row["share_id"],
        member_id=row["member_id"],
        label=row.get("label"),
        token_hint=row["token_hint"],
        patient_display_name=row["patient_display_name"],
        include_basic_profile=bool(row.get("include_basic_profile", False)),
        record_count=len(titles),
        record_titles=titles,
        status=_derive_status(row, now),
        expires_at=row["expires_at"],
        revoked_at=row.get("revoked_at"),
        access_count=int(row.get("access_count", 0)),
        last_accessed_at=row.get("last_accessed_at"),
        created_at=row["created_at"],
    )


def create_share(
    share_repo: ShareRepository,
    user_repo: UserDataRepository,
    user: UserProfile,
    payload: CreateShareRequest,
) -> ApiResponse[ShareCreatedData]:
    if not user.privacy_consent_accepted:
        raise InvalidParametersError(
            code="privacy_consent_required",
            message="Grant health data storage consent before creating a doctor share link.",
            details={"field": "privacy_consent_accepted"},
        )

    member = user_repo.get_member(user.user_id, payload.member_id)
    if member is None:
        raise NotFoundError(
            code="member_not_found",
            message="Family member was not found.",
            details={},
        )

    # Deduplicate selected report IDs while preserving caller order.
    seen_ids: set[str] = set()
    selected_records: list[dict[str, Any]] = []
    for rec in payload.records:
        if rec.id in seen_ids:
            continue
        seen_ids.add(rec.id)
        selected_records.append(rec.model_dump())

    if not selected_records:
        raise InvalidParametersError(
            code="validation_error",
            message="Select at least one medical report to share.",
            details={"field": "records"},
        )

    display_name = (payload.patient_display_name or member.name or "Patient").strip()[:120]
    basic_profile: dict[str, Any] | None = None
    if payload.include_basic_profile:
        basic_profile = {
            "age": member.age,
            "blood_group": member.blood_group,
            "known_conditions": member.known_conditions,
        }

    raw_token = secrets.token_urlsafe(32)
    token_hash = _hash_token(raw_token)
    token_hint = f"••••{raw_token[-4:]}"
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=int(payload.expires_in_minutes))

    row = share_repo.create_share(
        user_id=user.user_id,
        member_id=member.member_id,
        token_hash=token_hash,
        token_hint=token_hint,
        label=payload.label,
        patient_display_name=display_name,
        include_basic_profile=payload.include_basic_profile,
        basic_profile_json=basic_profile,
        shared_records_json=selected_records,
        expires_at=expires_at,
    )
    summary = _row_to_summary(row, now)
    created = ShareCreatedData(
        **summary.model_dump(),
        share_token=raw_token,
        share_path=f"#share/{raw_token}",
    )
    return ApiResponse(
        data=created,
        meta=_share_meta(
            share_repo,
            extra_notes=["Plaintext share_token is returned only once on creation."],
        ),
        error=None,
    )


def list_shares(
    share_repo: ShareRepository,
    user: UserProfile,
    *,
    member_id: str | None = None,
) -> ApiResponse[list[ShareSummary]]:
    now = datetime.now(timezone.utc)
    rows = share_repo.list_shares(user.user_id, member_id=member_id)
    items = [_row_to_summary(r, now) for r in rows]
    return ApiResponse(
        data=items,
        meta=_share_meta(share_repo, count=len(items), total=len(items)),
        error=None,
    )


def revoke_share(
    share_repo: ShareRepository,
    user: UserProfile,
    share_id: str,
) -> ApiResponse[RevokeShareData]:
    now = datetime.now(timezone.utc)
    row = share_repo.revoke_share(user.user_id, share_id, revoked_at=now)
    if row is None:
        raise NotFoundError(
            code="share_not_found",
            message="Share link was not found.",
            details={},
        )
    return ApiResponse(
        data=RevokeShareData(
            share_id=row["share_id"],
            status="revoked",
            revoked_at=row["revoked_at"],
        ),
        meta=_share_meta(share_repo),
        error=None,
    )


def revoke_all_shares(
    share_repo: ShareRepository,
    user: UserProfile,
) -> ApiResponse[RevokeAllSharesData]:
    now = datetime.now(timezone.utc)
    revoked_count = share_repo.revoke_all_for_user(user.user_id, revoked_at=now)
    return ApiResponse(
        data=RevokeAllSharesData(revoked_count=revoked_count),
        meta=_share_meta(share_repo),
        error=None,
    )


def list_access_logs(
    share_repo: ShareRepository,
    user: UserProfile,
    share_id: str,
) -> ApiResponse[list[ShareAccessLogItem]]:
    logs = share_repo.list_access_logs(user.user_id, share_id)
    if logs is None:
        raise NotFoundError(
            code="share_not_found",
            message="Share link was not found.",
            details={},
        )
    return ApiResponse(
        data=logs,
        meta=_share_meta(share_repo, count=len(logs), total=len(logs)),
        error=None,
    )


def open_public_share(
    share_repo: ShareRepository,
    token: str,
    *,
    user_agent: str | None = None,
    client_ip: str | None = None,
) -> ApiResponse[DoctorShareView]:
    cleaned = (token or "").strip()
    if not _TOKEN_FORMAT_RE.fullmatch(cleaned):
        raise NotFoundError(
            code="share_not_found",
            message="This share link is invalid or no longer exists.",
            details={},
        )

    token_hash = _hash_token(cleaned)
    row = share_repo.get_share_by_token_hash(token_hash)
    if row is None:
        raise NotFoundError(
            code="share_not_found",
            message="This share link is invalid or no longer exists.",
            details={},
        )

    now = datetime.now(timezone.utc)
    if row.get("revoked_at") is not None:
        raise AppError(
            status_code=410,
            code="share_revoked",
            message="This share link has been revoked by the patient.",
            details={},
        )
    if row["expires_at"] <= now:
        raise AppError(
            status_code=410,
            code="share_expired",
            message="This temporary share link has expired.",
            details={},
        )

    viewer_agent = summarize_user_agent(user_agent)
    ip_hash = _hash_client_ip(client_ip, row["share_id"])
    updated = share_repo.record_public_access(
        share_id=row["share_id"],
        accessed_at=now,
        viewer_agent=viewer_agent,
        ip_hash=ip_hash,
    )
    if updated is None:
        # Handle concurrent revoke/expiry cleanly between read and atomic update
        fresh = share_repo.get_share_by_token_hash(token_hash)
        if fresh is not None and fresh.get("revoked_at") is not None:
            raise AppError(
                status_code=410,
                code="share_revoked",
                message="This share link has been revoked by the patient.",
                details={},
            )
        raise AppError(
            status_code=410,
            code="share_expired",
            message="This temporary share link has expired.",
            details={},
        )

    basic_profile: ShareBasicProfile | None = None
    if updated.get("include_basic_profile") and isinstance(updated.get("basic_profile_json"), dict):
        bp = updated["basic_profile_json"]
        basic_profile = ShareBasicProfile(
            age=bp.get("age"),
            blood_group=bp.get("blood_group"),
            known_conditions=bp.get("known_conditions"),
        )

    records = [
        SharedReportView(
            id=str(r.get("id") or ""),
            title=str(r.get("title") or "Untitled Record"),
            date=r.get("date"),
            type=str(r.get("type") or "lab_report"),
            summary=r.get("summary"),
            source=r.get("source"),
            raw_text=r.get("raw_text"),
        )
        for r in (updated.get("shared_records_json") or [])
        if isinstance(r, dict)
    ]

    return ApiResponse(
        data=DoctorShareView(
            patient_display_name=updated["patient_display_name"],
            label=updated.get("label"),
            basic_profile=basic_profile,
            records=records,
            created_at=updated["created_at"],
            expires_at=updated["expires_at"],
        ),
        meta=_share_meta(share_repo, count=len(records), total=len(records)),
        error=None,
    )
