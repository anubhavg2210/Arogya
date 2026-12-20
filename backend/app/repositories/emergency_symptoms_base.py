"""Abstract repository interface for Module 5 emergency directory & symptom rules."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.schemas.emergency import Ambulance, BloodBank


class EmergencySymptomRepository(ABC):
    """Read-only repository contract for ambulances, blood banks, and symptom rules."""

    @abstractmethod
    def list_ambulances(self) -> list[Ambulance]:
        """Return all ambulance directory records."""

    @abstractmethod
    def list_blood_banks(self) -> list[BloodBank]:
        """Return all blood bank directory records."""

    @abstractmethod
    def get_symptom_routing_dataset(self) -> dict[str, Any]:
        """Return the curated symptom_routing JSON dataset."""
