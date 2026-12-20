"""In-memory synthetic demo implementation of CostCoverageRepository."""

from __future__ import annotations

import threading

from app.repositories.cost_coverage_base import CostCoverageRepository
from app.repositories.cost_coverage_demo_data import (
    DEMO_INSURANCE_RULES,
    DEMO_TREATMENT_COSTS,
)
from app.schemas.cost import TreatmentCostRecord
from app.schemas.coverage import InsuranceRule


class DemoCostCoverageRepository(CostCoverageRepository):
    """Read-only adapter backed by clearly labeled synthetic demo cost/rule records."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._cost_records: list[TreatmentCostRecord] = list(DEMO_TREATMENT_COSTS)
        self._rules: list[InsuranceRule] = list(DEMO_INSURANCE_RULES)
        self._rules_by_id: dict[str, InsuranceRule] = {
            r.plan_id.strip().lower(): r for r in self._rules
        }

    def list_cost_records(self) -> list[TreatmentCostRecord]:
        return [r.model_copy(deep=True) for r in self._cost_records]

    def list_insurance_rules(self) -> list[InsuranceRule]:
        return [r.model_copy(deep=True) for r in self._rules]

    def get_insurance_rule(self, plan_id: str) -> InsuranceRule | None:
        rule = self._rules_by_id.get(plan_id.strip().lower())
        return rule.model_copy(deep=True) if rule is not None else None

    def get_cost_record(self, cost_id: str) -> TreatmentCostRecord | None:
        with self._lock:
            for record in self._cost_records:
                if record.cost_id == cost_id:
                    return record.model_copy(deep=True)
            return None

    def update_cost_record(
        self, cost_id: str, record: TreatmentCostRecord
    ) -> TreatmentCostRecord | None:
        with self._lock:
            for idx, existing in enumerate(self._cost_records):
                if existing.cost_id == cost_id:
                    copy = record.model_copy(deep=True)
                    self._cost_records[idx] = copy
                    return copy.model_copy(deep=True)
            return None
