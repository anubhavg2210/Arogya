"""Abstract repository interface for Module 3 medicines & Jan Aushadhi stores."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.schemas.records import JanAushadhiStore, Medicine


class MedicineStoreRepository(ABC):
    """Read-only repository contract for medicines and Jan Aushadhi stores."""

    @abstractmethod
    def list_medicines(self) -> list[Medicine]:
        """Return all medicine catalog records."""

    @abstractmethod
    def list_jan_aushadhi_stores(self) -> list[JanAushadhiStore]:
        """Return all Jan Aushadhi Kendra store records."""
