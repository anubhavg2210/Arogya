"""In-memory DEMO-ONLY repository for temporary QR-based doctor sharing."""

from __future__ import annotations

import copy
import hmac
import threading
import uuid
from datetime import datetime, timezone
from typing import Any

from app.repositories.shares_base import ShareRepository
from app.schemas.shares import ShareAccessLogItem


class InMemoryDemoShareRepository(ShareRepository):
    """Thread-safe local in-memory share store (blocked in production)."""

    is_persistent: bool = False

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._shares: dict[str, dict[str, Any]] = {}
        self._logs: dict[str, list[ShareAccessLogItem]] = {}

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
        with self._lock:
            share_id = str(uuid.uuid4())
            now = datetime.now(timezone.utc)
            row: dict[str, Any] = {
                "share_id": share_id,
                "user_id": user_id,
                "member_id": member_id,
                "token_hash": token_hash,
                "token_hint": token_hint,
                "label": label,
                "patient_display_name": patient_display_name,
                "include_basic_profile": include_basic_profile,
                "basic_profile_json": copy.deepcopy(basic_profile_json),
                "shared_records_json": copy.deepcopy(shared_records_json),
                "expires_at": expires_at,
                "revoked_at": None,
                "access_count": 0,
                "last_accessed_at": None,
                "created_at": now,
            }
            self._shares[share_id] = row
            self._logs[share_id] = []
            return copy.deepcopy(row)

    def list_shares(
        self,
        user_id: str,
        *,
        member_id: str | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            rows = [
                copy.deepcopy(r)
                for r in self._shares.values()
                if r["user_id"] == user_id
                and (member_id is None or r["member_id"] == member_id)
            ]
            rows.sort(key=lambda r: r["created_at"], reverse=True)
            return rows

    def get_share_by_id(self, user_id: str, share_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._shares.get(share_id)
            if row is None or row["user_id"] != user_id:
                return None
            return copy.deepcopy(row)

    def get_share_by_token_hash(self, token_hash: str) -> dict[str, Any] | None:
        with self._lock:
            matched: dict[str, Any] | None = None
            for row in self._shares.values():
                if hmac.compare_digest(row["token_hash"], token_hash):
                    matched = row
            return copy.deepcopy(matched) if matched is not None else None

    def record_public_access(
        self,
        *,
        share_id: str,
        accessed_at: datetime,
        viewer_agent: str,
        ip_hash: str,
    ) -> dict[str, Any] | None:
        with self._lock:
            row = self._shares.get(share_id)
            if row is None:
                return None
            if row["revoked_at"] is not None or row["expires_at"] <= accessed_at:
                return None
            row["access_count"] = int(row.get("access_count", 0)) + 1
            row["last_accessed_at"] = accessed_at
            log = ShareAccessLogItem(
                log_id=str(uuid.uuid4()),
                accessed_at=accessed_at,
                viewer_agent=viewer_agent,
                ip_hash=ip_hash,
            )
            self._logs.setdefault(share_id, []).insert(0, log)
            return copy.deepcopy(row)

    def revoke_share(
        self,
        user_id: str,
        share_id: str,
        *,
        revoked_at: datetime,
    ) -> dict[str, Any] | None:
        with self._lock:
            row = self._shares.get(share_id)
            if row is None or row["user_id"] != user_id:
                return None
            if row["revoked_at"] is None:
                row["revoked_at"] = revoked_at
            return copy.deepcopy(row)

    def revoke_all_for_user(self, user_id: str, *, revoked_at: datetime) -> int:
        with self._lock:
            count = 0
            for row in self._shares.values():
                if row["user_id"] == user_id and row["revoked_at"] is None:
                    row["revoked_at"] = revoked_at
                    count += 1
            return count

    def list_access_logs(
        self,
        user_id: str,
        share_id: str,
    ) -> list[ShareAccessLogItem] | None:
        with self._lock:
            row = self._shares.get(share_id)
            if row is None or row["user_id"] != user_id:
                return None
            return [item.model_copy(deep=True) for item in self._logs.get(share_id, [])]
