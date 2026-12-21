"""FastAPI dependency provider for ShareRepository (temporary QR doctor sharing)."""

from __future__ import annotations

from functools import lru_cache

from fastapi import Depends

from app.config import Settings, get_settings
from app.exceptions import ServiceUnavailableError
from app.repositories.shares_base import ShareRepository
from app.repositories.shares_demo_repository import InMemoryDemoShareRepository


@lru_cache(maxsize=1)
def _build_demo_share_repository() -> ShareRepository:
    return InMemoryDemoShareRepository()


@lru_cache(maxsize=1)
def _build_postgres_share_repository() -> ShareRepository | None:
    from app.db import engine

    if engine is None:
        return None
    from app.repositories.shares_postgres_repository import PostgresShareRepository

    return PostgresShareRepository(engine)


def get_share_repository(
    settings: Settings = Depends(get_settings),
) -> ShareRepository:
    """Return the configured ShareRepository adapter."""
    backend = settings.repository_backend.strip().lower()
    if backend == "demo":
        if settings.app_env.strip().lower() == "production":
            raise ServiceUnavailableError(
                code="persistent_repository_required",
                message=(
                    "The in-memory demo share repository cannot be used in production mode. "
                    "Configure DATABASE_URL."
                ),
                details={"repository_backend": "demo", "app_env": settings.app_env},
            )
        return _build_demo_share_repository()

    if backend in {"data", "postgres", "supabase"}:
        pg_repo = _build_postgres_share_repository()
        if pg_repo is not None:
            return pg_repo
        raise ServiceUnavailableError(
            code="persistent_repository_required",
            message=(
                f"REPOSITORY_BACKEND='{settings.repository_backend}' requires DATABASE_URL "
                "to be configured for persistent QR doctor share storage."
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
