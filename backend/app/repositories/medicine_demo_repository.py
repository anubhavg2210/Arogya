"""In-memory synthetic demo implementation of MedicineStoreRepository."""

from __future__ import annotations

from app.repositories.medicine_base import MedicineStoreRepository
from app.repositories.medicine_demo_data import (
    DEMO_JAN_AUSHADHI_STORES,
    DEMO_MEDICINES,
)
from app.schemas.records import JanAushadhiStore, Medicine


class DemoMedicineStoreRepository(MedicineStoreRepository):
    """Read-only adapter backed by synthetic demo medicine and store records."""

    def __init__(self) -> None:
        self._medicines: list[Medicine] = list(DEMO_MEDICINES)
        self._stores: list[JanAushadhiStore] = list(DEMO_JAN_AUSHADHI_STORES)

    def list_medicines(self) -> list[Medicine]:
        return [m.model_copy(deep=True) for m in self._medicines]

    def list_jan_aushadhi_stores(self) -> list[JanAushadhiStore]:
        return [s.model_copy(deep=True) for s in self._stores]
