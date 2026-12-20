"""In-memory synthetic demo emergency repository & JSON symptom dataset loader."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from app.repositories.emergency_symptoms_base import EmergencySymptomRepository
from app.repositories.emergency_symptoms_demo_data import (
    DEMO_AMBULANCES,
    DEMO_BLOOD_BANKS,
)
from app.schemas.emergency import Ambulance, BloodBank

_DEFAULT_SYMPTOM_RULES_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "symptom_routing.json"
)


class DemoEmergencySymptomRepository(EmergencySymptomRepository):
    """Read-only repository backed by demo contacts and curated symptom_routing.json."""

    def __init__(self, symptom_rules_path: Path | None = None) -> None:
        self._ambulances: list[Ambulance] = list(DEMO_AMBULANCES)
        self._blood_banks: list[BloodBank] = list(DEMO_BLOOD_BANKS)
        rules_path = symptom_rules_path or _DEFAULT_SYMPTOM_RULES_PATH
        with rules_path.open("r", encoding="utf-8") as fh:
            self._symptom_dataset: dict[str, Any] = json.load(fh)

    def list_ambulances(self) -> list[Ambulance]:
        return [a.model_copy(deep=True) for a in self._ambulances]

    def list_blood_banks(self) -> list[BloodBank]:
        return [b.model_copy(deep=True) for b in self._blood_banks]

    def get_symptom_routing_dataset(self) -> dict[str, Any]:
        return copy.deepcopy(self._symptom_dataset)
