"""Tests for GET /api/labs/nearby and savings calculation."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_labs_nearby_without_location_omits_distance(client: TestClient) -> None:
    resp = client.get("/api/labs/nearby")
    assert resp.status_code == 200
    body = resp.json()
    assert body["error"] is None
    assert body["meta"]["source"] == "synthetic_demo"
    assert body["meta"]["data_status"] == "synthetic"
    assert body["meta"]["count"] == 3
    assert "distance_method" not in body["meta"]

    for lab in body["data"]:
        assert "distance_km" not in lab
        assert lab["source"] == "synthetic_demo"
        assert lab["data_status"] == "synthetic"
        assert lab["last_verified"] is None


def test_labs_savings_only_when_both_prices_exist(client: TestClient) -> None:
    resp = client.get("/api/labs/nearby")
    assert resp.status_code == 200
    all_tests = [t for lab in resp.json()["data"] for t in lab["tests"]]
    tests_by_id = {t["test_id"]: t for t in all_tests}

    # Both prices known -> exact savings computed
    cbc = tests_by_id["test_demo_001"]
    assert cbc["lab_price_inr"] == 300.0
    assert cbc["avg_hospital_price_inr"] == 550.0
    assert cbc["savings_inr"] == 250.0
    assert cbc["savings_percent"] == 45.45

    # avg_hospital_price_inr is null -> savings MUST be null
    hba1c = tests_by_id["test_demo_003"]
    assert hba1c["lab_price_inr"] == 420.0
    assert hba1c["avg_hospital_price_inr"] is None
    assert hba1c["savings_inr"] is None
    assert hba1c["savings_percent"] is None

    # lab_price_inr is null -> savings MUST be null
    lipid_unknown = tests_by_id["test_demo_006"]
    assert lipid_unknown["lab_price_inr"] is None
    assert lipid_unknown["avg_hospital_price_inr"] == 900.0
    assert lipid_unknown["savings_inr"] is None
    assert lipid_unknown["savings_percent"] is None


def test_labs_nearby_filters_and_distance_sorting(client: TestClient) -> None:
    resp = client.get(
        "/api/labs/nearby",
        params={
            "lat": 23.2306,
            "lng": 77.4118,
            "test_name": "cbc",
            "home_collection": "true",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "haversine_straight_line" in body["meta"]["distance_method"]
    assert body["meta"]["count"] == 2
    assert body["data"][0]["lab_id"] == "lab_demo_001"
    assert body["data"][0]["distance_km"] == 0.0
    assert body["data"][1]["lab_id"] == "lab_demo_002"
    assert body["data"][1]["distance_km"] > 0
    for lab in body["data"]:
        assert len(lab["tests"]) == 1
        assert "cbc" in lab["tests"][0]["test_name"].lower()


def test_labs_nearby_category_and_nabl_filters(client: TestClient) -> None:
    resp = client.get(
        "/api/labs/nearby",
        params={"category": "imaging", "nabl_accredited": "true"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["meta"]["count"] == 1
    assert body["data"][0]["lab_id"] == "lab_demo_003"
    assert body["data"][0]["operating_hours"] is None
    assert all(t["category"] == "imaging" for t in body["data"][0]["tests"])
