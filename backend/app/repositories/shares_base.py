"""Abstract repository interface for temporary QR-based doctor record sharing."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

from app.schemas.shares import ShareAccessLogItem


class ShareRepository(ABC):
    """Storage abstraction for doctor share links and access logs."""

    is_persistent: bool = False

    @abstractmethod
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
        """Persist a new share record and return its raw row dict."""

    @abstractmethod
    def list_shares(
        self,
        user_id: str,
        *,
        member_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """List shares owned by ``user_id``, newest first."""

    @abstractmethod
    def get_share_by_id(self, user_id: str, share_id: str) -> dict[str, Any] | None:
        """Fetch an owner-scoped share row by ``share_id``."""

    @abstractmethod
    def get_share_by_token_hash(self, token_hash: str) -> dict[str, Any] | None:
        """Fetch a share row by its SHA-256 ``token_hash`` (for public read-only access)."""

    @abstractmethod
    def record_public_access(
        self,
        *,
        share_id: str,
        accessed_at: datetime,
        viewer_agent: str,
        ip_hash: str,
    ) -> dict[str, Any] | None:
        """Atomically verify active status, increment access_count, and log the open."""

    @abstractmethod
    def revoke_share(
        self,
        user_id: str,
        share_id: str,
        *,
        revoked_at: datetime,
    ) -> dict[str, Any] | None:
        """Immediately revoke an owner-scoped share (idempotent)."""

    @abstractmethod
    def revoke_all_for_user(self, user_id: str, *, revoked_at: datetime) -> int:
        """Revoke all currently unrevoked shares belonging to ``user_id``."""

    @abstractmethod
    def list_access_logs(
        self,
        user_id: str,
        share_id: str,
    ) -> list[ShareAccessLogItem] | None:
        """Return access logs for an owner-scoped share, or None if not owned/found."""
