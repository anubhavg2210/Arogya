"""Focused tests for CSV/JSON-backed REPOSITORY_BACKEND='data' repositories."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import create_app
from app.repositories.cost_coverage_provider import (
    _build_default_cost_coverage_repository,
    get_cost_coverage_repository,
)
from app.repositories.data_repositories import (
    DataCostCoverageRepository,
    DataEmergencySymptomRepository,
    DataFacilityRepository,
    DataMedicineStoreRepository,
    _parse_availability_days,
)
from app.repositories.emergency_symptoms_provider import (
    _build_default_emergency_symptom_repository,
    get_emergency_symptom_repository,
)
from app.repositories.medicine_provider import (
    _build_default_medicine_store_repository,
    get_medicine_store_repository,
)
from app.repositories.provider import _build_default_repository, get_facility_repository


def test_parse_availability_days_ranges_and_arrays() -> None:
    assert _parse_availability_days("Mon-Sat") == [
        "Mon",
        "Tue",
        "Wed",
        "Thu",
        "Fri",
        "Sat",
    ]
    assert _parse_availability_days("Mon-Fri") == ["Mon", "Tue", "Wed", "Thu", "Fri"]
    assert _parse_availability_days("Fri-Mon") == ["Fri", "Sat", "Sun", "Mon"]
    assert _parse_availability_days("{Mon,Wed,Fri}") == ["Mon", "Wed", "Fri"]
    assert _parse_availability_days("Tue, Thu") == ["Tue", "Thu"]
    assert _parse_availability_days(None) == []
    assert _parse_availability_days("") == []


def test_data_facility_repository_loads_hospitals_doctors_and_labs() -> None:
    repo = DataFacilityRepository()
    hospitals = repo.list_hospitals()
    assert len(hospitals) == 10
    assert repo.count_doctors() == 20

    hosp_001_docs = repo.list_doctors_for_hospital("HOSP_001")
    assert len(hosp_001_docs) == 2
    assert hosp_001_docs[0].languages == ["English", "Hindi"]
    assert hosp_001_docs[0].availability_days == [
        "Mon",
        "Tue",
        "Wed",
        "Thu",
        "Fri",
        "Sat",
    ]

    grouped = repo.list_doctors_for_hospitals(["HOSP_001", "HOSP_MISSING"])
    assert len(grouped["HOSP_001"]) == 2
    assert grouped["HOSP_MISSING"] == []

    labs = repo.list_labs()
    assert len(labs) == 11
    assert len(repo.list_lab_test_prices()) == 40


def test_data_emergency_repository_preserves_driver_and_blood_stock() -> None:
    repo = DataEmergencySymptomRepository()
    ambulances = repo.list_ambulances()
    assert len(ambulances) == 7
    assert ambulances[0].driver_or_desk_name == "Govt Dispatch Desk"
    assert all(a.driver_or_desk_name for a in ambulances)

    banks = repo.list_blood_banks()
    assert len(banks) == 7
    expected_groups = {"A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"}
    for bank in banks:
        assert set(bank.stock_by_blood_group.keys()) == expected_groups
        assert any(v is not None for v in bank.stock_by_blood_group.values())

    bb_001 = next(b for b in banks if b.blood_bank_id == "BB_001")
    assert bb_001.stock_by_blood_group["A+"] == "available"
    assert bb_001.stock_by_blood_group["B-"] == "out_of_stock"


def test_data_medicine_and_cost_coverage_repositories() -> None:
    med_repo = DataMedicineStoreRepository()
    assert len(med_repo.list_medicines()) == 14
    assert len(med_repo.list_jan_aushadhi_stores()) == 12

    cost_repo = DataCostCoverageRepository()
    assert len(cost_repo.list_cost_records()) == 29
    rules = cost_repo.list_insurance_rules()
    assert len(rules) == 5
    assert cost_repo.get_insurance_rule("pmjay_demo") is not None
    assert cost_repo.get_insurance_rule("bhel_demo") is not None


def test_data_backend_api_smoke_and_frontend_stores_route() -> None:
    settings = Settings(repository_backend="data", prewarm_ai=False)
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_facility_repository] = (
        lambda: _build_default_repository("data")
    )
    app.dependency_overrides[get_cost_coverage_repository] = (
        lambda: _build_default_cost_coverage_repository("data")
    )
    app.dependency_overrides[get_medicine_store_repository] = (
        lambda: _build_default_medicine_store_repository("data")
    )
    app.dependency_overrides[get_emergency_symptom_repository] = (
        lambda: _build_default_emergency_symptom_repository("data")
    )

    with TestClient(app) as client:
        hosp_res = client.get(
            "/api/hospitals", params={"lat": 23.2338, "lng": 77.4195, "limit": 5}
        )
        assert hosp_res.status_code == 200
        hosp_body = hosp_res.json()
        assert hosp_body["meta"]["total"] == 10
        assert any(len(h["doctors"]) > 0 for h in hosp_body["data"])

        amb_res = client.get(
            "/api/emergency/ambulances", params={"lat": 23.2338, "lng": 77.4195}
        )
        assert amb_res.status_code == 200
        amb_data = amb_res.json()["data"]
        assert len(amb_data) == 7
        assert all(a.get("driver_or_desk_name") for a in amb_data)

        bb_res = client.get(
            "/api/emergency/blood-banks",
            params={"blood_group": "O-", "lat": 23.2338, "lng": 77.4195},
        )
        assert bb_res.status_code == 200
        bb_data = bb_res.json()["data"]
        # BB_006 has O- out_of_stock in data/blood_banks.csv
        assert len(bb_data) == 6
        assert all(b["blood_bank_id"] != "BB_006" for b in bb_data)

        stores_res = client.get(
            "/api/medicines/jan-aushadhi/stores",
            params={"lat": 23.2338, "lng": 77.4195, "limit": 5},
        )
        assert stores_res.status_code == 200
        assert stores_res.json()["meta"]["total"] == 12

        cost_res = client.post(
            "/api/cost/estimate",
            json={
                "treatment_name": "Total Knee Replacement (Unilateral)",
                "hospital_id": "HOSP_001",
            },
        )
        assert cost_res.status_code == 200
        assert cost_res.json()["data"]["estimate_status"] == "estimate_available"

        cov_res = client.post(
            "/api/coverage/check",
            json={
                "plan_id": "pmjay_demo",
                "treatment_type": "opd",
                "treatment_category": "orthopedics",
            },
        )
        assert cov_res.status_code == 200
        assert cov_res.json()["data"]["coverage_status"] == "likely_not_covered"

    frontend_dir = Path(__file__).resolve().parents[2] / "frontend"
    meds_page = (frontend_dir / "src" / "components" / "MedicinesOcrPage.jsx").read_text(
        encoding="utf-8"
    )
    assert "/api/stores/nearby" not in meds_page
    assert "/api/medicines/jan-aushadhi/stores" in meds_page

    vite_cfg = (frontend_dir / "vite.config.js").read_text(encoding="utf-8")
    assert "127.0.0.1:8000" in vite_cfg
    assert "127.0.0.1:8001" not in vite_cfg


def test_create_app_data_backend_without_repo_overrides() -> None:
    settings = Settings(repository_backend="data", prewarm_ai=False)
    app = create_app(settings)

    assert get_facility_repository not in app.dependency_overrides
    assert get_cost_coverage_repository not in app.dependency_overrides
    assert get_medicine_store_repository not in app.dependency_overrides
    assert get_emergency_symptom_repository not in app.dependency_overrides

    plan_ids = [r.plan_id for r in DataCostCoverageRepository().list_insurance_rules()]
    assert len(plan_ids) == 5

    with TestClient(app) as client:
        hosp_res = client.get("/api/hospitals", params={"limit": 5})
        assert hosp_res.status_code == 200
        assert hosp_res.json()["meta"]["total"] == 10

        stores_res = client.get("/api/medicines/jan-aushadhi/stores", params={"limit": 5})
        assert stores_res.status_code == 200
        assert stores_res.json()["meta"]["total"] == 12

        matched_plans = 0
        for plan_id in plan_ids:
            cov_res = client.post(
                "/api/coverage/check",
                json={
                    "plan_id": plan_id,
                    "treatment_type": "ipd",
                    "treatment_category": "orthopedics",
                },
            )
            assert cov_res.status_code == 200, f"plan_id={plan_id} failed: {cov_res.text}"
            matched_plans += 1
        assert matched_plans == 5


def test_data_facility_repository_update_hospital() -> None:
    repo = DataFacilityRepository()
    existing = repo.get_hospital_by_id("HOSP_001")
    assert existing is not None

    candidate = existing.model_copy(update={"name": "Updated Test Hospital"})
    updated = repo.update_hospital("HOSP_001", candidate)
    assert updated is not None
    assert updated.hospital_id == "HOSP_001"
    assert updated.name == "Updated Test Hospital"

    # Returned and input models should be isolated copies.
    candidate.name = "Mutated Caller Copy"
    updated.name = "Mutated Returned Copy"
    fetched = repo.get_hospital_by_id("HOSP_001")
    assert fetched is not None
    assert fetched.name == "Updated Test Hospital"
    assert len(repo.list_hospitals()) == 10

    assert repo.update_hospital("HOSP_MISSING", candidate) is None
