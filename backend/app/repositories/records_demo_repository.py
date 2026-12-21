"""In-memory DEMO-ONLY repository for the Medical Document Vault."""

from __future__ import annotations

import copy
import threading
import uuid
from datetime import date, datetime, timezone
from typing import Any

from app.repositories.records_base import HealthRecordRepository
from app.repositories.user_data_base import UserDataRepository
from app.schemas.records import RecordType, StoredRecord


class InMemoryDemoHealthRecordRepository(HealthRecordRepository):
    """Thread-safe local in-memory record store (blocked in production)."""

    is_persistent: bool = False

    def __init__(self, user_repo: UserDataRepository) -> None:
        self._user_repo = user_repo
        self._lock = threading.Lock()
        self._records: dict[str, dict[str, Any]] = {}
        self._files: dict[str, tuple[bytes, str, str]] = {}

    def _to_schema(self, row: dict[str, Any], member_name: str | None) -> StoredRecord:
        return StoredRecord(
            record_id=row["record_id"],
            member_id=row["member_id"],
            member_name=member_name,
            record_type=row["record_type"],
            title=row["title"],
            record_date=row.get("record_date"),
            original_filename=row.get("original_filename"),
            mime_type=row.get("mime_type"),
            file_size_bytes=row.get("file_size_bytes"),
            file_sha256=row.get("file_sha256"),
            has_file=row["record_id"] in self._files,
            summary=row.get("summary"),
            ocr_raw_text=row.get("ocr_raw_text"),
            extracted_medicines=copy.deepcopy(row.get("extracted_medicines") or []),
            extracted_tests=copy.deepcopy(row.get("extracted_tests") or []),
            source_tag=row.get("source_tag") or "User Upload",
            notes=row.get("notes"),
            uploaded_at=row["uploaded_at"],
        )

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
        member = self._user_repo.get_member(user_id, member_id)
        if member is None:
            return None
        with self._lock:
            record_id = str(uuid.uuid4())
            now = datetime.now(timezone.utc)
            row = {
                "record_id": record_id,
                "user_id": user_id,
                "member_id": member_id,
                "record_type": record_type,
                "title": title,
                "record_date": record_date,
                "original_filename": original_filename,
                "mime_type": mime_type,
                "file_size_bytes": file_size_bytes,
                "file_sha256": file_sha256,
                "summary": summary,
                "ocr_raw_text": ocr_raw_text,
                "extracted_medicines": copy.deepcopy(extracted_medicines),
                "extracted_tests": copy.deepcopy(extracted_tests),
                "source_tag": source_tag,
                "notes": notes,
                "uploaded_at": now,
            }
            self._records[record_id] = row
            if file_bytes is not None and mime_type:
                self._files[record_id] = (
                    bytes(file_bytes),
                    mime_type,
                    original_filename or "medical_document",
                )
            return self._to_schema(row, member.name)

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
        members = {m.member_id: m.name for m in self._user_repo.list_members(user_id)}
        q_norm = (query or "").strip().lower()
        with self._lock:
            matched: list[StoredRecord] = []
            for row in self._records.values():
                if row["user_id"] != user_id or row["member_id"] not in members:
                    continue
                if member_id and row["member_id"] != member_id:
                    continue
                if record_type and row["record_type"] != record_type:
                    continue
                eff_date = row.get("record_date") or row["uploaded_at"].date()
                if date_from and eff_date < date_from:
                    continue
                if date_to and eff_date > date_to:
                    continue
                if q_norm:
                    haystack = " ".join(
                        str(x)
                        for x in (
                            row.get("title") or "",
                            row.get("original_filename") or "",
                            row.get("summary") or "",
                            row.get("ocr_raw_text") or "",
                            row.get("notes") or "",
                            members.get(row["member_id"]) or "",
                        )
                    ).lower()
                    if q_norm not in haystack:
                        continue
                matched.append(self._to_schema(row, members.get(row["member_id"])))
            matched.sort(
                key=lambda r: (
                    r.record_date or r.uploaded_at.date(),
                    r.uploaded_at,
                ),
                reverse=True,
            )
            total = len(matched)
            return matched[offset : offset + limit], total

    def get_record(self, user_id: str, record_id: str) -> StoredRecord | None:
        with self._lock:
            row = self._records.get(record_id)
            if row is None or row["user_id"] != user_id:
                return None
            member = self._user_repo.get_member(user_id, row["member_id"])
            if member is None:
                return None
            return self._to_schema(row, member.name)

    def get_record_file(
        self, user_id: str, record_id: str
    ) -> tuple[bytes, str, str] | None:
        with self._lock:
            row = self._records.get(record_id)
            if row is None or row["user_id"] != user_id:
                return None
            if self._user_repo.get_member(user_id, row["member_id"]) is None:
                return None
            blob = self._files.get(record_id)
            if blob is None:
                return None
            return (blob[0], blob[1], blob[2])

    def update_record(
        self,
        user_id: str,
        record_id: str,
        updates: dict[str, Any],
    ) -> StoredRecord | None:
        if "member_id" in updates and updates["member_id"] is not None:
            if self._user_repo.get_member(user_id, updates["member_id"]) is None:
                return None
        with self._lock:
            row = self._records.get(record_id)
            if row is None or row["user_id"] != user_id:
                return None
            for k in ("member_id", "record_type", "title", "record_date", "summary", "notes"):
                if k in updates:
                    row[k] = updates[k]
            member = self._user_repo.get_member(user_id, row["member_id"])
            return self._to_schema(row, member.name if member else None)

    def delete_record(self, user_id: str, record_id: str) -> bool:
        with self._lock:
            row = self._records.get(record_id)
            if row is None or row["user_id"] != user_id:
                return False
            del self._records[record_id]
            self._files.pop(record_id, None)
            return True

    def delete_all_for_user(self, user_id: str) -> int:
        with self._lock:
            ids = [rid for rid, r in self._records.items() if r["user_id"] == user_id]
            for rid in ids:
                del self._records[rid]
                self._files.pop(rid, None)
            return len(ids)
