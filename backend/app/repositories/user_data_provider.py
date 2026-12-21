"""FastAPI dependency provider for UserDataRepository (Backend Module 4)."""

from __future__ import annotations

from functools import lru_cache

from fastapi import Depends

from app.config import Settings, get_settings
from app.exceptions import ServiceUnavailableError
from app.repositories.user_data_base import UserDataRepository
from app.repositories.user_data_demo_repository import InMemoryDemoUserDataRepository


@lru_cache(maxsize=1)
def _build_demo_user_data_repository() -> UserDataRepository:
    return InMemoryDemoUserDataRepository()


@lru_cache(maxsize=1)
def _build_postgres_user_data_repository() -> UserDataRepository | None:
    from app.db import engine

    if engine is None:
        return None
    from app.repositories.user_data_postgres_repository import PostgresUserDataRepository

    return PostgresUserDataRepository(engine)


def get_user_data_repository(
    settings: Settings = Depends(get_settings),
) -> UserDataRepository:
    """Return the configured UserDataRepository adapter.

    - ``demo``: local in-memory demo store (blocked when ``APP_ENV=production``).
    - ``data`` / ``postgres`` / ``supabase``: persistent PostgreSQL adapter via ``DATABASE_URL``.
    """
    backend = settings.repository_backend.strip().lower()
    if backend == "demo":
        if settings.app_env.strip().lower() == "production":
            raise ServiceUnavailableError(
                code="persistent_repository_required",
                message=(
                    "The in-memory demo repository cannot be used for authenticated "
                    "user data in production mode. Configure a persistent database adapter."
                ),
                details={"repository_backend": "demo", "app_env": settings.app_env},
            )
        return _build_demo_user_data_repository()

    if backend in {"data", "postgres", "supabase"}:
        pg_repo = _build_postgres_user_data_repository()
        if pg_repo is not None:
            return pg_repo
        raise ServiceUnavailableError(
            code="persistent_repository_required",
            message=(
                f"REPOSITORY_BACKEND='{settings.repository_backend}' requires DATABASE_URL "
                "to be configured for persistent Module 4 user data storage (or set "
                "REPOSITORY_BACKEND=demo for local development only)."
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
