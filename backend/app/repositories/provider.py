"""FastAPI dependency provider for the active FacilityRepository adapter.

To plug in a real database adapter later, register it in ``get_facility_repository``
based on ``Settings.repository_backend`` (or override the dependency in tests).
"""

from __future__ import annotations

from functools import lru_cache

from app.config import get_settings
from app.repositories.base import FacilityRepository
from app.repositories.demo_repository import DemoFacilityRepository


@lru_cache(maxsize=1)
def _build_default_repository(backend_name: str) -> FacilityRepository:
    if backend_name == "demo":
        return DemoFacilityRepository()
    raise ValueError(
        f"Unsupported REPOSITORY_BACKEND '{backend_name}'. "
        "Only 'demo' is configured in Backend Module 1."
    )


def get_facility_repository() -> FacilityRepository:
    """Return the configured FacilityRepository adapter."""
    settings = get_settings()
    return _build_default_repository(settings.repository_backend)
