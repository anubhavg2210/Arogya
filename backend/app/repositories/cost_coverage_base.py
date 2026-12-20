"""Abstract repository interface for Module 2 (Cost Estimation & Coverage Rules).

Database teammates can implement this ABC (e.g., backed by Postgres tables or
loaded treatment_costs.csv / insurance_rules.json files) and wire it in
``app.repositories.cost_coverage_provider`` without changing routers or services.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.schemas.cost import TreatmentCostRecord
from app.schemas.coverage import InsuranceRule


class CostCoverageRepository(ABC):
    """Read-only repository contract for treatment costs and coverage rules."""

    @abstractmethod
    def list_cost_records(self) -> list[TreatmentCostRecord]:
        """Return all available treatment cost records."""

    @abstractmethod
    def list_insurance_rules(self) -> list[InsuranceRule]:
        """Return all available insurance/scheme rule records."""

    @abstractmethod
    def get_insurance_rule(self, plan_id: str) -> InsuranceRule | None:
        """Return a single insurance/scheme rule by plan_id (case-insensitive), or None."""

    def get_cost_record(self, cost_id: str) -> TreatmentCostRecord | None:
        """Return a single treatment cost record by cost_id, or None."""
        for record in self.list_cost_records():
            if record.cost_id == cost_id:
                return record
        return None

    def update_cost_record(
        self, cost_id: str, record: TreatmentCostRecord
    ) -> TreatmentCostRecord | None:
        """Replace an existing treatment cost record; return None if missing.

        Optional mutation hook for Module 5 admin endpoints; read-only adapters
        may leave this unimplemented.
        """
        raise NotImplementedError("This CostCoverageRepository adapter is read-only.")
