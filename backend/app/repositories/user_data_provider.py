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


def get_user_data_repository(
    settings: Settings = Depends(get_settings),
) -> UserDataRepository:
    """Return the configured UserDataRepository adapter.

    Blocks the in-memory demo store when ``APP_ENV=production`` so authenticated
    user data is never stored in a non-persistent process-local dictionary in prod.
    """
    if settings.repository_backend == "demo":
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

    raise ServiceUnavailableError(
        code="unsupported_repository_backend",
        message=(
            f"Unsupported REPOSITORY_BACKEND '{settings.repository_backend}'. "
            "No persistent database adapter is wired in this repository yet."
        ),
        details={"repository_backend": settings.repository_backend},
    )
