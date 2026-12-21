"""FastAPI dependency provider for HealthRecordRepository (Medical Document Vault)."""

from __future__ import annotations

from functools import lru_cache

from fastapi import Depends

from app.config import Settings, get_settings
from app.exceptions import ServiceUnavailableError
from app.repositories.records_base import HealthRecordRepository
from app.repositories.records_demo_repository import InMemoryDemoHealthRecordRepository
from app.repositories.user_data_base import UserDataRepository
from app.repositories.user_data_provider import get_user_data_repository


@lru_cache(maxsize=4)
def _build_demo_record_repository(user_repo: UserDataRepository) -> HealthRecordRepository:
    return InMemoryDemoHealthRecordRepository(user_repo)


@lru_cache(maxsize=1)
def _build_postgres_record_repository() -> HealthRecordRepository | None:
    from app.db import engine

    if engine is None:
        return None
    from app.repositories.records_postgres_repository import PostgresHealthRecordRepository

    return PostgresHealthRecordRepository(engine)


def get_health_record_repository(
    settings: Settings = Depends(get_settings),
    user_repo: UserDataRepository = Depends(get_user_data_repository),
) -> HealthRecordRepository:
    """Return the configured HealthRecordRepository adapter."""
    backend = settings.repository_backend.strip().lower()
    if backend == "demo":
        if settings.app_env.strip().lower() == "production":
            raise ServiceUnavailableError(
                code="persistent_repository_required",
                message=(
                    "The in-memory demo record repository cannot be used in production mode. "
                    "Configure DATABASE_URL."
                ),
                details={"repository_backend": "demo", "app_env": settings.app_env},
            )
        return _build_demo_record_repository(user_repo)

    if backend in {"data", "postgres", "supabase"}:
        pg_repo = _build_postgres_record_repository()
        if pg_repo is not None:
            return pg_repo
        raise ServiceUnavailableError(
            code="persistent_repository_required",
            message=(
                f"REPOSITORY_BACKEND='{settings.repository_backend}' requires DATABASE_URL "
                "to be configured for persistent medical document storage."
            ),
            details={"repository_backend": settings.repository_backend},
        )

    raise ServiceUnavailableError(
        code="unsupported_repository_backend",
        message=(
            f"Unsupported REPOSITORY_BACKEND '{settings.repository_backend}'. "
            "Use 'data'/'postgres'/'supabase' (with DATABASE_URL) or 'demo'."
        ),
        details={"repository_backend": settings.repository_backend},
    )
