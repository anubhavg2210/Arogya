"""Focused tests for Backend Module 2: POST /api/cost/estimate."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.repositories.cost_coverage_base import CostCoverageRepository
from app.repositories.cost_coverage_provider import get_cost_coverage_repository
from app.schemas.cost import COST_DISCLAIMER, TreatmentCostRecord
from app.schemas.coverage import InsuranceRule


class _BadCostRepo(CostCoverageRepository):
    """Test double injecting corrupted source rows without silent repair."""

    def __init__(self, records: list[TreatmentCostRecord]) -> None:
        self._records = records

    def list_cost_records(self) -> list[TreatmentCostRecord]:
        return self._records

    def list_insurance_rules(self) -> list[InsuranceRule]:
        return []

    def get_insurance_rule(self, plan_id: str) -> InsuranceRule | None:
        return None


def test_exact_hospital_cost_match_with_addons(client: TestClient) -> None:
    resp = client.post(
        "/api/cost/estimate",
        json={
            "treatment_name": "Cataract Surgery (Phaco)",
            "treatment_type": "day_care",
            "hospital_id": "hosp_demo_001",
            "include_addons": True,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["error"] is None
    assert body["meta"]["source"] == "synthetic_demo"
    assert body["meta"]["data_status"] == "synthetic"
    assert body["meta"]["last_verified"] is None

    data = body["data"]
    assert data["estimate_status"] == "estimate_available"
    assert data["matched_context"]["cost_id"] == "cost_demo_001"
    assert data["matched_context"]["match_type"] == "exact_hospital"
    assert data["low_inr"] == 28500.0
    assert data["expected_inr"] == 36500.0
    assert data["high_inr"] == 48500.0
    assert data["breakdown"]["addons_included"] is True
    assert data["breakdown"]["addons_total_inr"] == 6500.0
    assert data["confidence_level"] == "medium"
    assert data["data_source"] == "synthetic_demo_treatment_costs_v1"
    assert data["disclaimer"] == COST_DISCLAIMER


def test_cost_estimate_excludes_addons_when_requested(client: TestClient) -> None:
    resp = client.post(
        "/api/cost/estimate",
        json={
            "treatment_name": "Cataract Surgery (Phaco)",
            "hospital_id": "hosp_demo_001",
            "include_addons": False,
        },
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["low_inr"] == 22000.0
    assert data["expected_inr"] == 30000.0
    assert data["high_inr"] == 42000.0
    assert data["breakdown"]["addons_included"] is False
    assert data["breakdown"]["addons_total_inr"] == 0.0
    assert data["disclaimer"] == COST_DISCLAIMER


def test_partial_benchmark_cost_match_and_unknown_addons(client: TestClient) -> None:
    resp = client.post(
        "/api/cost/estimate",
        json={
            "treatment_name": "angiography",
            "hospital_category": "trust",
            "city_tier": "tier_2",
            "include_addons": True,
        },
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["estimate_status"] == "estimate_available"
    assert data["matched_context"]["cost_id"] == "cost_demo_004"
    assert data["matched_context"]["match_type"] == "compatible_benchmark"
    assert data["breakdown"]["diagnostics_inr"] == 2500.0
    assert data["breakdown"]["medicines_inr"] is None
    assert data["breakdown"]["followup_inr"] is None
    assert data["breakdown"]["addons_total_inr"] == 2500.0
    assert "est_medicines_inr" in data["unknown_fields"]
    assert "est_followup_inr" in data["unknown_fields"]
    assert data["low_inr"] == 13500.0
    assert data["expected_inr"] == 18500.0
    assert data["high_inr"] == 26500.0


def test_no_estimate_available_when_unmatched(client: TestClient) -> None:
    resp = client.post(
        "/api/cost/estimate",
        json={"treatment_name": "Unlisted Rare Procedure XYZ"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["error"] is None
    data = body["data"]
    assert data["estimate_status"] == "no_estimate_available"
    assert data["low_inr"] is None
    assert data["expected_inr"] is None
    assert data["high_inr"] is None
    assert data["breakdown"] is None
    assert data["disclaimer"] == COST_DISCLAIMER


def test_incompatible_treatment_type_returns_no_estimate(client: TestClient) -> None:
    resp = client.post(
        "/api/cost/estimate",
        json={
            "treatment_name": "Total Knee Replacement",
            "treatment_type": "opd",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["estimate_status"] == "no_estimate_available"


def test_invalid_source_cost_range_returns_controlled_error() -> None:
    bad_record = TreatmentCostRecord(
        cost_id="cost_corrupt_range",
        hospital_id=None,
        hospital_category="multispecialty",
        city_tier="tier_2",
        specialty="Cardiology",
        treatment_name="Echo Test",
        treatment_type="diagnostic",
        room_category="opd",
        cost_min_inr=5000.0,
        cost_expected_inr=3000.0,  # Invalid: expected < min
        cost_max_inr=4000.0,  # Invalid: max < min
        est_diagnostics_inr=None,
        est_medicines_inr=None,
        est_followup_inr=None,
        confidence_level="low",
        data_source="corrupt_test_fixture",
        source="synthetic_demo",
        data_status="synthetic",
        last_verified=None,
    )
    app = create_app(settings=Settings(repository_backend="demo"))
    app.dependency_overrides[get_cost_coverage_repository] = lambda: _BadCostRepo(
        [bad_record]
    )
    local_client = TestClient(app)

    resp = local_client.post(
        "/api/cost/estimate",
        json={"treatment_name": "Echo Test"},
    )
    assert resp.status_code == 422
    body = resp.json()
    assert body["data"] is None
    assert body["meta"] is None
    assert body["error"]["code"] == "invalid_cost_record"
    assert body["error"]["details"]["cost_id"] == "cost_corrupt_range"
    assert len(body["error"]["details"]["violations"]) >= 1


def test_negative_source_cost_amount_returns_controlled_error() -> None:
    bad_record = TreatmentCostRecord(
        cost_id="cost_corrupt_negative",
        hospital_id=None,
        hospital_category="clinic",
        city_tier="tier_2",
        specialty="General Medicine",
        treatment_name="Basic Checkup",
        treatment_type="opd",
        room_category="opd",
        cost_min_inr=500.0,
        cost_expected_inr=700.0,
        cost_max_inr=900.0,
        est_diagnostics_inr=-100.0,  # Invalid negative add-on
        est_medicines_inr=0.0,
        est_followup_inr=0.0,
        confidence_level="low",
        data_source="corrupt_test_fixture",
        source="synthetic_demo",
        data_status="synthetic",
        last_verified=None,
    )
    app = create_app(settings=Settings(repository_backend="demo"))
    app.dependency_overrides[get_cost_coverage_repository] = lambda: _BadCostRepo(
        [bad_record]
    )
    local_client = TestClient(app)

    resp = local_client.post(
        "/api/cost/estimate",
        json={"treatment_name": "Basic Checkup"},
    )
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "invalid_cost_record"
    assert body["error"]["details"]["cost_id"] == "cost_corrupt_negative"
    assert any("est_diagnostics_inr" in v for v in body["error"]["details"]["violations"])


def test_cost_openapi_documented(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/cost/estimate" in paths
    assert "post" in paths["/api/cost/estimate"]
