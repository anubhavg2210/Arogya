"""FastAPI dependency provider for the active FacilityRepository adapter.

To plug in a real database adapter later, register it in ``get_facility_repository``
based on ``Settings.repository_backend`` (or override the dependency in tests).
"""

from __future__ import annotations

from functools import lru_cache

from fastapi import Depends

from app.config import Settings, get_settings
from app.repositories.base import FacilityRepository
from app.repositories.data_repositories import DataFacilityRepository
from app.repositories.demo_repository import DemoFacilityRepository


@lru_cache(maxsize=1)
def _build_default_repository(backend_name: str) -> FacilityRepository:
    if backend_name == "demo":
        return DemoFacilityRepository()
    if backend_name == "data":
        return DataFacilityRepository()
    raise ValueError(
        f"Unsupported REPOSITORY_BACKEND '{backend_name}'. "
        "Supported values: 'demo', 'data'."
    )


def get_facility_repository(
    settings: Settings = Depends(get_settings),
) -> FacilityRepository:
    """Return the configured FacilityRepository adapter."""
    return _build_default_repository(settings.repository_backend)
