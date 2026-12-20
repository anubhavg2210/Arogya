"""Abstract repository interface for Facility Discovery (Module 1).

Database teammates can implement this Protocol/ABC (e.g., Postgres/SQLAlchemy/Supabase)
and wire it in ``app.repositories.provider`` without changing any routers or services.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.schemas.facility import DiagnosticLab, Doctor, Hospital, LabTestPrice


class FacilityRepository(ABC):
    """Read-only repository contract for Module 1 facility discovery."""

    @abstractmethod
    def list_hospitals(self) -> list[Hospital]:
        """Return all hospital records."""

    @abstractmethod
    def get_hospital_by_id(self, hospital_id: str) -> Hospital | None:
        """Return a single hospital by ID, or None if not found."""

    @abstractmethod
    def get_hospitals_by_ids(self, hospital_ids: list[str]) -> list[Hospital]:
        """Return hospitals matching the supplied IDs."""

    @abstractmethod
    def list_doctors_for_hospital(self, hospital_id: str) -> list[Doctor]:
        """Return all doctors associated with a given hospital ID."""

    @abstractmethod
    def list_doctors_for_hospitals(
        self, hospital_ids: list[str]
    ) -> dict[str, list[Doctor]]:
        """Return doctors grouped by hospital_id for the supplied hospital IDs."""

    @abstractmethod
    def list_labs(self) -> list[DiagnosticLab]:
        """Return all diagnostic lab records."""

    @abstractmethod
    def list_lab_test_prices(self, lab_id: str | None = None) -> list[LabTestPrice]:
        """Return lab test price records, optionally filtered by lab_id."""
