"""Abstract repository interface for the authenticated Medical Document Vault."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from typing import Any

from app.schemas.records import RecordType, StoredRecord


class HealthRecordRepository(ABC):
    """Owner-scoped storage abstraction for uploaded medical records and binaries."""

    is_persistent: bool = False

    @abstractmethod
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
        """Persist a medical document (and optional binary file) for an owned member."""

    @abstractmethod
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
        """List owner-scoped records matching filters along with total count."""

    @abstractmethod
    def get_record(self, user_id: str, record_id: str) -> StoredRecord | None:
        """Fetch an owner-scoped record by ID."""

    @abstractmethod
    def get_record_file(
        self, user_id: str, record_id: str
    ) -> tuple[bytes, str, str] | None:
        """Return ``(file_bytes, mime_type, filename)`` for an owned record, or None."""

    @abstractmethod
    def update_record(
        self,
        user_id: str,
        record_id: str,
        updates: dict[str, Any],
    ) -> StoredRecord | None:
        """Update allowed metadata on an owner-scoped record (including reassigning owned member)."""

    @abstractmethod
    def delete_record(self, user_id: str, record_id: str) -> bool:
        """Delete an owner-scoped record and its stored file."""

    @abstractmethod
    def delete_all_for_user(self, user_id: str) -> int:
        """Delete all stored medical records and binaries belonging to ``user_id``."""
