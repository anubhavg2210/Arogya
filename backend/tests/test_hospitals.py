"""Tests for hospital discovery, detail, and comparison endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_list_hospitals_without_location_omits_distance(client: TestClient) -> None:
    response = client.get("/api/hospitals")
    assert response.status_code == 200
    body = response.json()

    assert body["error"] is None
    assert body["meta"]["source"] == "synthetic_demo"
    assert body["meta"]["data_status"] == "synthetic"
    assert body["meta"]["last_verified"] is None
    assert body["meta"]["count"] == 4
    assert body["meta"]["total"] == 4
    assert "distance_method" not in body["meta"]

    hospitals = body["data"]
    assert len(hospitals) == 4
    for hospital in hospitals:
        assert "distance_km" not in hospital
        assert hospital["source"] == "synthetic_demo"
        assert hospital["data_status"] == "synthetic"
        assert hospital["last_verified"] is None
        for doc in hospital["doctors"]:
            assert doc["source"] == "synthetic_demo"
            assert doc["data_status"] == "synthetic"
            assert doc["last_verified"] is None


def test_list_hospitals_with_location_computes_haversine_distance(
    client: TestClient,
) -> None:
    response = client.get("/api/hospitals", params={"lat": 23.2338, "lng": 77.4195})
    assert response.status_code == 200
    body = response.json()

    assert "haversine_straight_line" in body["meta"]["distance_method"]
    distances = [h["distance_km"] for h in body["data"]]
    assert distances == sorted(distances)
    assert body["data"][0]["hospital_id"] == "hosp_demo_001"
    assert body["data"][0]["distance_km"] == 0.0


def test_list_hospitals_filters_and_pagination(client: TestClient) -> None:
    # Category enum filter accepts agreed values only (govt, trust, private, corporate)
    by_cat = client.get("/api/hospitals", params={"category": "govt"})
    assert by_cat.status_code == 200
    assert [h["hospital_id"] for h in by_cat.json()["data"]] == ["hosp_demo_004"]

    bad_cat = client.get("/api/hospitals", params={"category": "multispecialty"})
    assert bad_cat.status_code == 422
    assert bad_cat.json()["error"]["code"] == "validation_error"

    resp = client.get("/api/hospitals", params={"specialty": "Cardiology"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["meta"]["count"] == 2
    assert {h["hospital_id"] for h in body["data"]} == {"hosp_demo_001", "hosp_demo_002"}
    for hospital in body["data"]:
        assert all("cardiology" in d["specialty"].lower() for d in hospital["doctors"])

    # Strict boolean filtering excludes unknown (null) records
    abdm_true = client.get("/api/hospitals", params={"abdm_enabled": "true"}).json()
    assert {h["hospital_id"] for h in abdm_true["data"]} == {"hosp_demo_001", "hosp_demo_004"}
    abdm_false = client.get("/api/hospitals", params={"abdm_enabled": "false"}).json()
    assert {h["hospital_id"] for h in abdm_false["data"]} == {"hosp_demo_002"}

    # Pagination
    page = client.get("/api/hospitals", params={"limit": 2, "offset": 1}).json()
    assert page["meta"]["count"] == 2
    assert page["meta"]["total"] == 4
    assert page["meta"]["limit"] == 2
    assert page["meta"]["offset"] == 1
    assert [h["hospital_id"] for h in page["data"]] == ["hosp_demo_002", "hosp_demo_003"]


def test_list_hospitals_max_distance_filter(client: TestClient) -> None:
    resp = client.get(
        "/api/hospitals",
        params={"lat": 23.2338, "lng": 77.4195, "max_distance_km": 4.0},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert all(h["distance_km"] <= 4.0 for h in body["data"])
    ids = {h["hospital_id"] for h in body["data"]}
    assert "hosp_demo_001" in ids
    assert "hosp_demo_004" not in ids


def test_get_hospital_detail_and_unknown_fields_preserved(client: TestClient) -> None:
    resp = client.get("/api/hospitals/hosp_demo_003")
    assert resp.status_code == 200
    body = resp.json()
    assert body["error"] is None
    hospital = body["data"]
    assert hospital["hospital_id"] == "hosp_demo_003"
    assert hospital["rating"] is None
    assert hospital["abdm_enabled"] is None
    assert hospital["operating_hours"] is None
    assert "distance_km" not in hospital
    assert len(hospital["doctors"]) == 1
    assert hospital["doctors"][0]["consultation_fee_inr"] is None
    assert hospital["doctors"][0]["timing_slot"] is None


def test_get_hospital_not_found_envelope(client: TestClient) -> None:
    resp = client.get("/api/hospitals/nonexistent_id")
    assert resp.status_code == 404
    body = resp.json()
    assert body["data"] is None
    assert body["meta"] is None
    assert body["error"]["code"] == "hospital_not_found"
    assert body["error"]["details"]["hospital_id"] == "nonexistent_id"


def test_compare_hospitals_transparent_explanation(client: TestClient) -> None:
    payload = {
        "hospital_ids": ["hosp_demo_001", "hosp_demo_002", "hosp_demo_003"],
        "preferences": {
            "specialty": "Cardiology",
            "lat": 23.2338,
            "lng": 77.4195,
            "max_distance_km": 10,
            "required_facilities": ["ICU", "Pharmacy"],
            "budget_priority": "high",
            "distance_priority": "low",
        },
    }
    resp = client.post("/api/hospitals/compare", json=payload)
    assert resp.status_code == 200
    body = resp.json()
    assert body["error"] is None
    assert "haversine_straight_line" in body["meta"]["distance_method"]

    rec = body["data"]["recommendation"]
    assert rec["label"] == "best match for selected preferences"
    assert "best hospital" not in rec["explanation"].lower()
    assert "best hospital" not in rec["disclaimer"].lower()
    assert "abdm" in rec["disclaimer"].lower()
    assert rec["hospital_id"] == "hosp_demo_002"

    # Unknown fields on hosp_demo_003 remain null and are not guessed
    items_by_id = {h["hospital_id"]: h for h in body["data"]["hospitals"]}
    h3 = items_by_id["hosp_demo_003"]
    assert h3["rating"] is None
    assert h3["abdm_enabled"] is None
    assert h3["min_consultation_fee_inr"] is None
    assert "consultation_fee_inr" in h3["unknown_fields"]
    assert "rating" in h3["unknown_fields"]
    assert "abdm_enabled" in h3["unknown_fields"]

    # Budget factor skipped for hosp_demo_003 (not guessed)
    b3 = next(b for b in rec["score_breakdown"] if b["hospital_id"] == "hosp_demo_003")
    budget_factor = next(f for f in b3["factors"] if f["factor"] == "budget")
    assert budget_factor["status"] == "skipped_unknown"
    assert budget_factor["points"] == 0.0


def test_compare_hospitals_without_location_omits_distance(client: TestClient) -> None:
    payload = {
        "hospital_ids": ["hosp_demo_001", "hosp_demo_003"],
        "preferences": {"budget_priority": "high"},
    }
    resp = client.post("/api/hospitals/compare", json=payload)
    assert resp.status_code == 200
    body = resp.json()
    assert "distance_method" not in body["meta"]
    for item in body["data"]["hospitals"]:
        assert "distance_km" not in item
    # Missing fee on hosp_demo_003 must not beat known fee on hosp_demo_001
    assert body["data"]["recommendation"]["hospital_id"] == "hosp_demo_001"
