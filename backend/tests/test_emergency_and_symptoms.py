"""Focused tests for Backend Module 5: emergency directory and safe symptom routing."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.repositories.emergency_symptoms_base import EmergencySymptomRepository
from app.repositories.emergency_symptoms_provider import (
    get_emergency_symptom_repository,
)
from app.schemas.emergency import EMERGENCY_DISCLAIMER, Ambulance, BloodBank


class _EmptyEmergencyRepo(EmergencySymptomRepository):
    def list_ambulances(self) -> list[Ambulance]:
        return []

    def list_blood_banks(self) -> list[BloodBank]:
        return []

    def get_symptom_routing_dataset(self) -> dict[str, Any]:
        return {"metadata": {"source": "curated_public", "data_status": "unverified"}}


# ---------------------------------------------------------------------------
# Emergency directory tests
# ---------------------------------------------------------------------------


def test_ambulances_without_and_with_coords(client: TestClient) -> None:
    no_coords = client.get("/api/emergency/ambulances")
    assert no_coords.status_code == 200
    body = no_coords.json()
    assert body["error"] is None
    assert body["meta"]["count"] == 3
    assert "distance_method" not in body["meta"]
    for amb in body["data"]:
        assert "distance_km" not in amb
        assert amb["booking_supported"] is False
        assert amb["tel_link"].startswith("tel:")
    assert any(EMERGENCY_DISCLAIMER in n for n in body["meta"]["notes"])

    with_coords = client.get(
        "/api/emergency/ambulances",
        params={"lat": 22.7230, "lng": 75.8820, "limit": 2},
    )
    assert with_coords.status_code == 200
    wc_body = with_coords.json()
    assert "haversine_straight_line" in wc_body["meta"]["distance_method"]
    assert wc_body["meta"]["count"] == 2
    assert wc_body["data"][0]["ambulance_id"] == "amb_demo_001"
    assert wc_body["data"][0]["distance_km"] == 0.0


def test_emergency_hospitals_reuses_module_1(client: TestClient) -> None:
    resp = client.get("/api/emergency/hospitals", params={"lat": 22.7244, "lng": 75.8839})
    assert resp.status_code == 200
    body = resp.json()
    assert body["meta"]["count"] == 3
    assert all(h["emergency_available"] is True for h in body["data"])
    assert any(EMERGENCY_DISCLAIMER in n for n in body["meta"]["notes"])


@pytest.mark.parametrize(
    "blood_group", ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
)
def test_blood_banks_supports_all_blood_groups_and_non_live_labels(
    client: TestClient, blood_group: str
) -> None:
    resp = client.get("/api/emergency/blood-banks", params={"blood_group": blood_group})
    assert resp.status_code == 200
    body = resp.json()
    assert body["error"] is None
    assert any("not live inventory" in n.lower() for n in body["meta"]["notes"])
    for bank in body["data"]:
        assert bank["live_inventory"] is False
        assert bank["last_updated"] is not None
        assert bank["data_status"] == "synthetic"
        assert bank["source"] == "synthetic_demo"
        assert bank["tel_link"].startswith("tel:")


def test_blood_banks_filters_unavailable_and_unknown_stock(client: TestClient) -> None:
    # B- has 0 at bb_demo_001 and 1 at bb_demo_002
    b_neg = client.get("/api/emergency/blood-banks", params={"blood_group": "B-"}).json()
    assert [b["blood_bank_id"] for b in b_neg["data"]] == ["bb_demo_002"]

    # AB+ has 5 at bb_demo_001 and null (unknown) at bb_demo_002
    ab_pos = client.get("/api/emergency/blood-banks", params={"blood_group": "AB+"}).json()
    assert [b["blood_bank_id"] for b in ab_pos["data"]] == ["bb_demo_001"]

    # Invalid blood group rejected
    assert client.get(
        "/api/emergency/blood-banks", params={"blood_group": "Z+"}
    ).status_code == 422


def test_emergency_empty_repository_returns_empty_list_not_fabricated() -> None:
    app = create_app(settings=Settings(repository_backend="demo"))
    app.dependency_overrides[get_emergency_symptom_repository] = lambda: _EmptyEmergencyRepo()
    local_client = TestClient(app)

    amb = local_client.get("/api/emergency/ambulances")
    assert amb.status_code == 200
    assert amb.json()["data"] == []
    assert any("no ambulance" in n.lower() for n in amb.json()["meta"]["notes"])

    bb = local_client.get("/api/emergency/blood-banks")
    assert bb.status_code == 200
    assert bb.json()["data"] == []
    assert any("no matching blood bank" in n.lower() for n in bb.json()["meta"]["notes"])


# ---------------------------------------------------------------------------
# Symptom routing tests
# ---------------------------------------------------------------------------


def test_symptom_red_flag_takes_priority_in_en_and_hi(client: TestClient) -> None:
    # Contains both fever (routine) and chest pain (red flag) -> red flag MUST win
    en = client.post(
        "/api/symptoms/route",
        json={"message": "I have fever and chest pain right now", "lang": "en"},
    )
    assert en.status_code == 200
    en_data = en.json()["data"]
    assert en_data["routing_status"] == "matched"
    assert en_data["is_emergency_red_flag"] is True
    assert en_data["recommended_specialty"] == "Emergency Medicine"
    assert en_data["general_guidance"] is None
    assert "do not wait" in en_data["red_flag_message"].lower()
    assert "does not diagnose" in en_data["disclaimer"].lower()

    hi = client.post(
        "/api/symptoms/route",
        json={"message": "मुझे सीने में दर्द हो रहा है", "lang": "hi"},
    )
    assert hi.status_code == 200
    hi_data = hi.json()["data"]
    assert hi_data["is_emergency_red_flag"] is True
    assert hi_data["lang"] == "hi"
    assert "आपातकालीन" in hi_data["red_flag_message"]


def test_symptom_specialty_match_and_unmatched_fallback(client: TestClient) -> None:
    matched = client.post(
        "/api/symptoms/route",
        json={"message": "I have itchy skin rash on my arm", "lang": "en"},
    )
    assert matched.status_code == 200
    m_data = matched.json()["data"]
    assert m_data["routing_status"] == "matched"
    assert m_data["is_emergency_red_flag"] is False
    assert m_data["recommended_specialty"] == "Dermatology"
    assert m_data["red_flag_message"] is None
    assert "home remedy" not in (m_data["general_guidance"] or "").lower()

    unmatched = client.post(
        "/api/symptoms/route",
        json={"message": "general question about schedule", "lang": "en"},
    )
    assert unmatched.status_code == 200
    u_data = unmatched.json()["data"]
    assert u_data["routing_status"] == "cannot_determine"
    assert u_data["matched_category"] is None
    assert u_data["recommended_specialty"] is None
    assert u_data["is_emergency_red_flag"] is False
    assert "qualified healthcare professional" in u_data["general_guidance"].lower()


def test_symptom_bounded_input_validation(client: TestClient) -> None:
    too_long = client.post(
        "/api/symptoms/route",
        json={"message": "x" * 501, "lang": "en"},
    )
    assert too_long.status_code == 422
    assert too_long.json()["error"]["code"] == "validation_error"

    blank = client.post(
        "/api/symptoms/route",
        json={"message": "   ", "lang": "en"},
    )
    assert blank.status_code == 422


def test_module_5_public_openapi_documented(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/emergency/ambulances" in paths
    assert "/api/emergency/hospitals" in paths
    assert "/api/emergency/blood-banks" in paths
    assert "/api/symptoms/route" in paths and "post" in paths["/api/symptoms/route"]
