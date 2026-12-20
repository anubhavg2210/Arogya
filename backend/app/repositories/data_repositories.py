"""CSV/JSON-backed repository implementations reading from ``data/``."""

from __future__ import annotations

import copy
import csv
import json
import threading
from pathlib import Path
from typing import Any

from app.repositories.base import FacilityRepository
from app.repositories.cost_coverage_base import CostCoverageRepository
from app.repositories.emergency_symptoms_base import EmergencySymptomRepository
from app.repositories.medicine_base import MedicineStoreRepository
from app.schemas.cost import TreatmentCostRecord
from app.schemas.coverage import InsuranceRule
from app.schemas.emergency import Ambulance, BloodBank
from app.schemas.facility import DiagnosticLab, Doctor, Hospital, LabTestPrice
from app.schemas.records import JanAushadhiStore, Medicine

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DATA_DIR = _REPO_ROOT / "data"
_DEFAULT_SYMPTOM_RULES_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "symptom_routing.json"
)


def _parse_pg_array(raw: str | None) -> list[str]:
    if not raw:
        return []
    text = raw.strip()
    if not text:
        return []
    if text.startswith("{") and text.endswith("}"):
        text = text[1:-1]
    return [item.strip().strip('"') for item in text.split(",") if item.strip().strip('"')]


def _opt_str(raw: str | None) -> str | None:
    if raw is None:
        return None
    val = raw.strip()
    return val or None


def _read_csv(filename: str) -> list[dict[str, str]]:
    path = _DATA_DIR / filename
    with path.open("r", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


class DataFacilityRepository(FacilityRepository):
    """FacilityRepository backed by data/hospitals.csv, diagnostic_labs.csv, and lab_test_prices.csv."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._hospitals: list[Hospital] = [
            Hospital(
                hospital_id=r["hospital_id"].strip(),
                name=r["name"].strip(),
                category=r["category"].strip().lower(),  # type: ignore[arg-type]
                address=_opt_str(r.get("address")),
                latitude=_opt_str(r.get("latitude")),  # type: ignore[arg-type]
                longitude=_opt_str(r.get("longitude")),  # type: ignore[arg-type]
                phone=_opt_str(r.get("phone")),
                specialties=_parse_pg_array(r.get("specialties")),
                facilities=_parse_pg_array(r.get("facilities")),
                room_tiers=_parse_pg_array(r.get("room_tiers")),
                emergency_available=_opt_str(r.get("emergency_available")),  # type: ignore[arg-type]
                cashless_schemes=_parse_pg_array(r.get("cashless_schemes")),
                abdm_enabled=_opt_str(r.get("abdm_enabled")),  # type: ignore[arg-type]
                rating=_opt_str(r.get("rating")),  # type: ignore[arg-type]
                operating_hours=_opt_str(r.get("operating_hours")),
                source="curated_public",
                data_status="unverified",
                last_verified=None,
            )
            for r in _read_csv("hospitals.csv")
        ]
        self._hospitals_by_id: dict[str, Hospital] = {
            h.hospital_id: h for h in self._hospitals
        }
        self._labs: list[DiagnosticLab] = [
            DiagnosticLab(
                lab_id=r["lab_id"].strip(),
                name=r["name"].strip(),
                lab_type=r["lab_type"].strip(),
                address=_opt_str(r.get("address")),
                latitude=_opt_str(r.get("latitude")),  # type: ignore[arg-type]
                longitude=_opt_str(r.get("longitude")),  # type: ignore[arg-type]
                phone=_opt_str(r.get("phone")),
                home_collection=_opt_str(r.get("home_collection")),  # type: ignore[arg-type]
                nabl_accredited=_opt_str(r.get("nabl_accredited")),  # type: ignore[arg-type]
                report_turnaround_hrs=_opt_str(r.get("report_turnaround_hrs")),  # type: ignore[arg-type]
                operating_hours=_opt_str(r.get("operating_hours")),
                source="curated_public",
                data_status="unverified",
                last_verified=None,
            )
            for r in _read_csv("diagnostic_labs.csv")
        ]
        self._test_prices: list[LabTestPrice] = [
            LabTestPrice(
                test_id=r["test_id"].strip(),
                lab_id=r["lab_id"].strip(),
                test_name=r["test_name"].strip(),
                category=r["category"].strip(),
                lab_price_inr=_opt_str(r.get("lab_price_inr")),  # type: ignore[arg-type]
                avg_hospital_price_inr=_opt_str(r.get("avg_hospital_price_inr")),  # type: ignore[arg-type]
                fasting_required=_opt_str(r.get("fasting_required")),  # type: ignore[arg-type]
                source=_opt_str(r.get("source")) or "synthetic_demo",  # type: ignore[arg-type]
                data_status=_opt_str(r.get("data_status")) or "synthetic",  # type: ignore[arg-type]
                last_verified=_opt_str(r.get("last_verified")),  # type: ignore[arg-type]
            )
            for r in _read_csv("lab_test_prices.csv")
        ]
        self._test_prices_by_lab: dict[str, list[LabTestPrice]] = {}
        for test in self._test_prices:
            self._test_prices_by_lab.setdefault(test.lab_id, []).append(test)

    def list_hospitals(self) -> list[Hospital]:
        return [h.model_copy(deep=True) for h in self._hospitals]

    def get_hospital_by_id(self, hospital_id: str) -> Hospital | None:
        hospital = self._hospitals_by_id.get(hospital_id)
        return hospital.model_copy(deep=True) if hospital is not None else None

    def get_hospitals_by_ids(self, hospital_ids: list[str]) -> list[Hospital]:
        return [
            self._hospitals_by_id[hid].model_copy(deep=True)
            for hid in hospital_ids
            if hid in self._hospitals_by_id
        ]

    def list_doctors_for_hospital(self, hospital_id: str) -> list[Doctor]:
        return []

    def list_doctors_for_hospitals(
        self, hospital_ids: list[str]
    ) -> dict[str, list[Doctor]]:
        return {hid: [] for hid in hospital_ids}

    def list_labs(self) -> list[DiagnosticLab]:
        return [lab.model_copy(deep=True) for lab in self._labs]

    def list_lab_test_prices(self, lab_id: str | None = None) -> list[LabTestPrice]:
        if lab_id is not None:
            return [
                t.model_copy(deep=True)
                for t in self._test_prices_by_lab.get(lab_id, [])
            ]
        return [t.model_copy(deep=True) for t in self._test_prices]

    def create_hospital(self, hospital: Hospital) -> Hospital | None:
        with self._lock:
            if hospital.hospital_id in self._hospitals_by_id:
                return None
            copy_item = hospital.model_copy(deep=True)
            self._hospitals.append(copy_item)
            self._hospitals_by_id[copy_item.hospital_id] = copy_item
            return copy_item.model_copy(deep=True)


class DataCostCoverageRepository(CostCoverageRepository):
    """CostCoverageRepository backed by data/treatment_costs.csv and data/insurance_rules.json."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._cost_records: list[TreatmentCostRecord] = [
            TreatmentCostRecord(
                cost_id=r["cost_id"].strip(),
                hospital_id=_opt_str(r.get("hospital_id")),
                hospital_category=_opt_str(r.get("hospital_category")),  # type: ignore[arg-type]
                city_tier=_opt_str(r.get("city_tier")),
                specialty=_opt_str(r.get("specialty")),
                treatment_name=r["treatment_name"].strip(),
                treatment_type=_opt_str(r.get("treatment_type")),
                room_category=_opt_str(r.get("room_category")),
                cost_min_inr=_opt_str(r.get("cost_min_inr")),  # type: ignore[arg-type]
                cost_expected_inr=_opt_str(r.get("cost_expected_inr")),  # type: ignore[arg-type]
                cost_max_inr=_opt_str(r.get("cost_max_inr")),  # type: ignore[arg-type]
                est_diagnostics_inr=_opt_str(r.get("est_diagnostics_inr")),  # type: ignore[arg-type]
                est_medicines_inr=_opt_str(r.get("est_medicines_inr")),  # type: ignore[arg-type]
                est_followup_inr=_opt_str(r.get("est_followup_inr")),  # type: ignore[arg-type]
                confidence_level=_opt_str(r.get("confidence_level")) or "low",  # type: ignore[arg-type]
                data_source=_opt_str(r.get("data_source")) or "synthetic_demo_treatment_costs_v1",
                source=_opt_str(r.get("source")) or "synthetic_demo",  # type: ignore[arg-type]
                data_status=_opt_str(r.get("data_status")) or "synthetic",  # type: ignore[arg-type]
                last_verified=_opt_str(r.get("last_verified")),  # type: ignore[arg-type]
            )
            for r in _read_csv("treatment_costs.csv")
        ]
        with (_DATA_DIR / "insurance_rules.json").open("r", encoding="utf-8") as fh:
            self._rules: list[InsuranceRule] = [
                InsuranceRule(**item) for item in json.load(fh)
            ]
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
                    copy_item = record.model_copy(deep=True)
                    self._cost_records[idx] = copy_item
                    return copy_item.model_copy(deep=True)
            return None


class DataMedicineStoreRepository(MedicineStoreRepository):
    """MedicineStoreRepository backed by data/medicines_jan_aushadhi.csv and jan_aushadhi_stores.csv."""

    def __init__(self) -> None:
        self._medicines: list[Medicine] = [
            Medicine(
                med_id=r["med_id"].strip(),
                generic_salt=r["generic_salt"].strip(),
                common_brands=_parse_pg_array(r.get("common_brands")),
                dosage_form=_opt_str(r.get("dosage_form")),
                pack_size=_opt_str(r.get("pack_size")),
                therapeutic_category=_opt_str(r.get("therapeutic_category")),
                jan_aushadhi_price_inr=_opt_str(r.get("jan_aushadhi_price_inr")),  # type: ignore[arg-type]
                avg_retail_brand_price_inr=_opt_str(r.get("avg_retail_brand_price_inr")),  # type: ignore[arg-type]
                jan_aushadhi_code=_opt_str(r.get("jan_aushadhi_code")),
                source="curated_public",
                data_status="unverified",
                last_verified=None,
            )
            for r in _read_csv("medicines_jan_aushadhi.csv")
        ]
        self._stores: list[JanAushadhiStore] = [
            JanAushadhiStore(
                store_id=r["store_id"].strip(),
                kendra_name=r["kendra_name"].strip(),
                address=_opt_str(r.get("address")),
                latitude=_opt_str(r.get("latitude")),  # type: ignore[arg-type]
                longitude=_opt_str(r.get("longitude")),  # type: ignore[arg-type]
                phone=_opt_str(r.get("phone")),
                operating_hours=_opt_str(r.get("operating_hours")),
                source="curated_public",
                data_status="unverified",
                last_verified=None,
            )
            for r in _read_csv("jan_aushadhi_stores.csv")
        ]

    def list_medicines(self) -> list[Medicine]:
        return [m.model_copy(deep=True) for m in self._medicines]

    def list_jan_aushadhi_stores(self) -> list[JanAushadhiStore]:
        return [s.model_copy(deep=True) for s in self._stores]


class DataEmergencySymptomRepository(EmergencySymptomRepository):
    """EmergencySymptomRepository backed by data/ambulances.csv, blood_banks.csv, and symptom_routing.json."""

    def __init__(self, symptom_rules_path: Path | None = None) -> None:
        self._ambulances: list[Ambulance] = [
            Ambulance(
                ambulance_id=r["ambulance_id"].strip(),
                service_name=r["service_name"].strip(),
                driver_or_desk_name=_opt_str(r.get("driver_or_desk_name")),
                phone=_opt_str(r.get("phone")),
                vehicle_type=_opt_str(r.get("vehicle_type")),
                service_area=_opt_str(r.get("service_area")),
                latitude=_opt_str(r.get("latitude")),  # type: ignore[arg-type]
                longitude=_opt_str(r.get("longitude")),  # type: ignore[arg-type]
                available_24x7=_opt_str(r.get("available_24x7")),  # type: ignore[arg-type]
                est_charge_per_km_inr=_opt_str(r.get("est_charge_per_km_inr")),  # type: ignore[arg-type]
                source="curated_public",
                data_status="unverified",
                last_verified=None,
            )
            for r in _read_csv("ambulances.csv")
        ]
        self._blood_banks: list[BloodBank] = [
            BloodBank(
                blood_bank_id=r["blood_bank_id"].strip(),
                name=r["name"].strip(),
                address=_opt_str(r.get("address")),
                latitude=_opt_str(r.get("latitude")),  # type: ignore[arg-type]
                longitude=_opt_str(r.get("longitude")),  # type: ignore[arg-type]
                phone=_opt_str(r.get("phone")),
                is_govt=_opt_str(r.get("is_govt")),  # type: ignore[arg-type]
                open_24x7=_opt_str(r.get("open_24x7")),  # type: ignore[arg-type]
                stock_a_pos=_opt_str(r.get("stock_a_pos")),  # type: ignore[arg-type]
                stock_a_neg=_opt_str(r.get("stock_a_neg")),  # type: ignore[arg-type]
                stock_b_pos=_opt_str(r.get("stock_b_pos")),  # type: ignore[arg-type]
                stock_b_neg=_opt_str(r.get("stock_b_neg")),  # type: ignore[arg-type]
                stock_ab_pos=_opt_str(r.get("stock_ab_pos")),  # type: ignore[arg-type]
                stock_ab_neg=_opt_str(r.get("stock_ab_neg")),  # type: ignore[arg-type]
                stock_o_pos=_opt_str(r.get("stock_o_pos")),  # type: ignore[arg-type]
                stock_o_neg=_opt_str(r.get("stock_o_neg")),  # type: ignore[arg-type]
                source="curated_public",
                data_status="unverified",
                last_verified=None,
            )
            for r in _read_csv("blood_banks.csv")
        ]
        rules_path = symptom_rules_path or _DEFAULT_SYMPTOM_RULES_PATH
        with rules_path.open("r", encoding="utf-8") as fh:
            self._symptom_dataset: dict[str, Any] = json.load(fh)

    def list_ambulances(self) -> list[Ambulance]:
        return [a.model_copy(deep=True) for a in self._ambulances]

    def list_blood_banks(self) -> list[BloodBank]:
        return [b.model_copy(deep=True) for b in self._blood_banks]

    def get_symptom_routing_dataset(self) -> dict[str, Any]:
        return copy.deepcopy(self._symptom_dataset)
