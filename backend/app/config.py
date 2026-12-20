"""Environment-driven configuration for ArogyaNav Facility Discovery API."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_origins(raw: str | None) -> list[str]:
    if not raw or not raw.strip():
        return []
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""

    app_name: str = field(
        default_factory=lambda: os.getenv("APP_NAME", "ArogyaNav Facility Discovery API")
    )
    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    app_version: str = field(default_factory=lambda: os.getenv("APP_VERSION", "0.1.0"))
    cors_origins: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            _parse_origins(
                os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173")
            )
        )
    )
    cors_allow_credentials: bool = field(
        default_factory=lambda: _parse_bool(
            os.getenv("CORS_ALLOW_CREDENTIALS"), default=False
        )
    )
    default_page_limit: int = field(
        default_factory=lambda: int(os.getenv("DEFAULT_PAGE_LIMIT", "20"))
    )
    max_page_limit: int = field(
        default_factory=lambda: int(os.getenv("MAX_PAGE_LIMIT", "100"))
    )
    repository_backend: str = field(
        default_factory=lambda: os.getenv("REPOSITORY_BACKEND", "demo").strip().lower()
    )
    max_upload_bytes: int = field(
        default_factory=lambda: int(os.getenv("MAX_UPLOAD_BYTES", str(5 * 1024 * 1024)))
    )
    ocr_backend: str = field(
        default_factory=lambda: os.getenv("OCR_BACKEND", "rapidocr").strip().lower()
    )
    google_client_id: str | None = field(
        default_factory=lambda: (os.getenv("GOOGLE_CLIENT_ID") or "").strip() or None
    )
    admin_google_subs: tuple[str, ...] = field(
        default_factory=lambda: tuple(_parse_origins(os.getenv("ADMIN_GOOGLE_SUBS")))
    )
    admin_emails: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            email.lower() for email in _parse_origins(os.getenv("ADMIN_EMAILS"))
        )
    )

    def __post_init__(self) -> None:
        if "*" in self.cors_origins and self.cors_allow_credentials:
            raise ValueError(
                "Invalid CORS configuration: wildcard origin '*' cannot be combined "
                "with CORS_ALLOW_CREDENTIALS=true."
            )
        if self.default_page_limit < 1 or self.max_page_limit < 1:
            raise ValueError("Pagination limits must be positive integers.")
        if self.default_page_limit > self.max_page_limit:
            raise ValueError("DEFAULT_PAGE_LIMIT cannot exceed MAX_PAGE_LIMIT.")
        if self.max_upload_bytes < 1:
            raise ValueError("MAX_UPLOAD_BYTES must be a positive integer.")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
