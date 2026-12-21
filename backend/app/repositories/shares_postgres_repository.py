"""PostgreSQL/Supabase repository for temporary QR-based doctor sharing."""

from __future__ import annotations

import hmac
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine, RowMapping

from app.repositories.shares_base import ShareRepository
from app.schemas.shares import ShareAccessLogItem


def _parse_uuid(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return str(uuid.UUID(str(value).strip()))
    except (ValueError, TypeError, AttributeError):
        return None


def _decode_json_value(val: Any, default: Any) -> Any:
    if val is None:
        return default
    if isinstance(val, (dict, list)):
        return val
    if isinstance(val, str):
        try:
            return json.loads(val)
        except json.JSONDecodeError:
            return default
    return default


def _row_to_dict(row: RowMapping) -> dict[str, Any]:
    return {
        "share_id": str(row["share_id"]),
        "user_id": str(row["user_id"]),
        "member_id": str(row["member_id"]),
        "token_hash": str(row["token_hash"]),
        "token_hint": str(row["token_hint"]),
        "label": row.get("label"),
        "patient_display_name": str(row["patient_display_name"]),
        "include_basic_profile": bool(row.get("include_basic_profile", False)),
        "basic_profile_json": _decode_json_value(row.get("basic_profile_json"), None),
        "shared_records_json": _decode_json_value(row.get("shared_records_json"), []),
        "expires_at": row["expires_at"],
        "revoked_at": row.get("revoked_at"),
        "access_count": int(row.get("access_count", 0)),
        "last_accessed_at": row.get("last_accessed_at"),
        "created_at": row.get("created_at") or datetime.now(timezone.utc),
    }


_SHARE_COLUMNS = (
    "share_id, user_id, member_id, token_hash, token_hint, label, "
    "patient_display_name, include_basic_profile, basic_profile_json, "
    "shared_records_json, expires_at, revoked_at, access_count, "
    "last_accessed_at, created_at"
)


class PostgresShareRepository(ShareRepository):
    """Owner-scoped, RLS-backed PostgreSQL adapter for doctor record shares."""

    is_persistent: bool = True

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def create_share(
        self,
        *,
        user_id: str,
        member_id: str,
        token_hash: str,
        token_hint: str,
        label: str | None,
        patient_display_name: str,
        include_basic_profile: bool,
        basic_profile_json: dict[str, Any] | None,
        shared_records_json: list[dict[str, Any]],
        expires_at: datetime,
    ) -> dict[str, Any]:
        uid = _parse_uuid(user_id)
        mid = _parse_uuid(member_id)
        if uid is None or mid is None:
            raise ValueError("Invalid UUID supplied for share creation.")
        with self._engine.begin() as conn:
            row = conn.execute(
                text(
                    f"""
                    INSERT INTO record_shares (
                        user_id, member_id, token_hash, token_hint, label,
                        patient_display_name, include_basic_profile,
                        basic_profile_json, shared_records_json, expires_at
                    )
                    VALUES (
                        CAST(:user_id AS uuid), CAST(:member_id AS uuid),
                        :token_hash, :token_hint, :label,
                        :patient_display_name, :include_basic_profile,
                        CAST(:basic_profile_json AS jsonb),
                        CAST(:shared_records_json AS jsonb),
                        :expires_at
                    )
                    RETURNING {_SHARE_COLUMNS}
                    """
                ),
                {
                    "user_id": uid,
                    "member_id": mid,
                    "token_hash": token_hash,
                    "token_hint": token_hint,
                    "label": label,
                    "patient_display_name": patient_display_name,
                    "include_basic_profile": include_basic_profile,
                    "basic_profile_json": (
                        json.dumps(basic_profile_json)
                        if basic_profile_json is not None
                        else None
                    ),
                    "shared_records_json": json.dumps(shared_records_json),
                    "expires_at": expires_at,
                },
            ).mappings().one()
            return _row_to_dict(row)

    def list_shares(
        self,
        user_id: str,
        *,
        member_id: str | None = None,
    ) -> list[dict[str, Any]]:
        uid = _parse_uuid(user_id)
        if uid is None:
            return []
        params: dict[str, Any] = {"user_id": uid}
        member_clause = ""
        if member_id is not None:
            mid = _parse_uuid(member_id)
            if mid is None:
                return []
            member_clause = "AND member_id = CAST(:member_id AS uuid)"
            params["member_id"] = mid
        with self._engine.connect() as conn:
            rows = conn.execute(
                text(
                    f"""
                    SELECT {_SHARE_COLUMNS}
                    FROM record_shares
                    WHERE user_id = CAST(:user_id AS uuid)
                    {member_clause}
                    ORDER BY created_at DESC, share_id DESC
                    LIMIT 100
                    """
                ),
                params,
            ).mappings().all()
            return [_row_to_dict(r) for r in rows]

    def get_share_by_id(self, user_id: str, share_id: str) -> dict[str, Any] | None:
        uid = _parse_uuid(user_id)
        sid = _parse_uuid(share_id)
        if uid is None or sid is None:
            return None
        with self._engine.connect() as conn:
            row = conn.execute(
                text(
                    f"""
                    SELECT {_SHARE_COLUMNS}
                    FROM record_shares
                    WHERE share_id = CAST(:share_id AS uuid)
                      AND user_id = CAST(:user_id AS uuid)
                    """
                ),
                {"share_id": sid, "user_id": uid},
            ).mappings().first()
            return _row_to_dict(row) if row is not None else None

    def get_share_by_token_hash(self, token_hash: str) -> dict[str, Any] | None:
        with self._engine.connect() as conn:
            row = conn.execute(
                text(
                    f"""
                    SELECT {_SHARE_COLUMNS}
                    FROM record_shares
                    WHERE token_hash = :token_hash
                    """
                ),
                {"token_hash": token_hash},
            ).mappings().first()
            if row is None:
                return None
            if not hmac.compare_digest(str(row["token_hash"]), token_hash):
                return None
            return _row_to_dict(row)

    def record_public_access(
        self,
        *,
        share_id: str,
        accessed_at: datetime,
        viewer_agent: str,
        ip_hash: str,
    ) -> dict[str, Any] | None:
        sid = _parse_uuid(share_id)
        if sid is None:
            return None
        with self._engine.begin() as conn:
            row = conn.execute(
                text(
                    f"""
                    UPDATE record_shares
                    SET access_count = access_count + 1,
                        last_accessed_at = :accessed_at
                    WHERE share_id = CAST(:share_id AS uuid)
                      AND revoked_at IS NULL
                      AND expires_at > :accessed_at
                    RETURNING {_SHARE_COLUMNS}
                    """
                ),
                {"share_id": sid, "accessed_at": accessed_at},
            ).mappings().first()
            if row is None:
                return None
            conn.execute(
                text(
                    """
                    INSERT INTO record_share_access_logs (
                        share_id, accessed_at, viewer_agent, ip_hash
                    )
                    VALUES (
                        CAST(:share_id AS uuid), :accessed_at, :viewer_agent, :ip_hash
                    )
                    """
                ),
                {
                    "share_id": sid,
                    "accessed_at": accessed_at,
                    "viewer_agent": viewer_agent,
                    "ip_hash": ip_hash,
                },
            )
            return _row_to_dict(row)

    def revoke_share(
        self,
        user_id: str,
        share_id: str,
        *,
        revoked_at: datetime,
    ) -> dict[str, Any] | None:
        uid = _parse_uuid(user_id)
        sid = _parse_uuid(share_id)
        if uid is None or sid is None:
            return None
        with self._engine.begin() as conn:
            row = conn.execute(
                text(
                    f"""
                    UPDATE record_shares
                    SET revoked_at = COALESCE(revoked_at, :revoked_at)
                    WHERE share_id = CAST(:share_id AS uuid)
                      AND user_id = CAST(:user_id AS uuid)
                    RETURNING {_SHARE_COLUMNS}
                    """
                ),
                {"share_id": sid, "user_id": uid, "revoked_at": revoked_at},
            ).mappings().first()
            return _row_to_dict(row) if row is not None else None

    def revoke_all_for_user(self, user_id: str, *, revoked_at: datetime) -> int:
        uid = _parse_uuid(user_id)
        if uid is None:
            return 0
        with self._engine.begin() as conn:
            res = conn.execute(
                text(
                    """
                    UPDATE record_shares
                    SET revoked_at = :revoked_at
                    WHERE user_id = CAST(:user_id AS uuid)
                      AND revoked_at IS NULL
                    """
                ),
                {"user_id": uid, "revoked_at": revoked_at},
            )
            return int(res.rowcount or 0)

    def list_access_logs(
        self,
        user_id: str,
        share_id: str,
    ) -> list[ShareAccessLogItem] | None:
        uid = _parse_uuid(user_id)
        sid = _parse_uuid(share_id)
        if uid is None or sid is None:
            return None
        with self._engine.connect() as conn:
            owned = conn.execute(
                text(
                    """
                    SELECT 1
                    FROM record_shares
                    WHERE share_id = CAST(:share_id AS uuid)
                      AND user_id = CAST(:user_id AS uuid)
                    """
                ),
                {"share_id": sid, "user_id": uid},
            ).first()
            if owned is None:
                return None
            rows = conn.execute(
                text(
                    """
                    SELECT log_id, accessed_at, viewer_agent, ip_hash
                    FROM record_share_access_logs
                    WHERE share_id = CAST(:share_id AS uuid)
                    ORDER BY accessed_at DESC, log_id DESC
                    LIMIT 100
                    """
                ),
                {"share_id": sid},
            ).mappings().all()
            return [
                ShareAccessLogItem(
                    log_id=str(r["log_id"]),
                    accessed_at=r["accessed_at"],
                    viewer_agent=str(r.get("viewer_agent") or "Unknown browser"),
                    ip_hash=str(r.get("ip_hash") or "unknown"),
                )
                for r in rows
            ]
