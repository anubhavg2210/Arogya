"""FastAPI dependency provider for the active MedicineStoreRepository adapter."""

from __future__ import annotations

from functools import lru_cache

from fastapi import Depends

from app.config import Settings, get_settings
from app.repositories.data_repositories import DataMedicineStoreRepository
from app.repositories.medicine_base import MedicineStoreRepository
from app.repositories.medicine_demo_repository import DemoMedicineStoreRepository


@lru_cache(maxsize=1)
def _build_default_medicine_store_repository(
    backend_name: str,
) -> MedicineStoreRepository:
    if backend_name == "demo":
        return DemoMedicineStoreRepository()
    if backend_name == "data":
        return DataMedicineStoreRepository()
    raise ValueError(
        f"Unsupported REPOSITORY_BACKEND '{backend_name}'. "
        "Supported values: 'demo', 'data'."
    )


def get_medicine_store_repository(
    settings: Settings = Depends(get_settings),
) -> MedicineStoreRepository:
    """Return the configured MedicineStoreRepository adapter."""
    return _build_default_medicine_store_repository(settings.repository_backend)
