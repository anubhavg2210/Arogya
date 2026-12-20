"""FastAPI dependency provider for EmergencySymptomRepository (Module 5)."""

from __future__ import annotations

from functools import lru_cache

from fastapi import Depends

from app.config import Settings, get_settings
from app.repositories.data_repositories import DataEmergencySymptomRepository
from app.repositories.emergency_symptoms_base import EmergencySymptomRepository
from app.repositories.emergency_symptoms_demo_repository import (
    DemoEmergencySymptomRepository,
)


@lru_cache(maxsize=1)
def _build_default_emergency_symptom_repository(
    backend_name: str,
) -> EmergencySymptomRepository:
    if backend_name == "demo":
        return DemoEmergencySymptomRepository()
    if backend_name == "data":
        return DataEmergencySymptomRepository()
    raise ValueError(
        f"Unsupported REPOSITORY_BACKEND '{backend_name}'. "
        "Supported values: 'demo', 'data'."
    )


def get_emergency_symptom_repository(
    settings: Settings = Depends(get_settings),
) -> EmergencySymptomRepository:
    """Return the configured EmergencySymptomRepository adapter."""
    return _build_default_emergency_symptom_repository(settings.repository_backend)
