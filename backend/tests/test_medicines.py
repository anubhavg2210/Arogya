"""Focused tests for Backend Module 3: medicine search and Jan Aushadhi stores."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.schemas.records import MEDICINE_CONFIRMATION_NOTICE


def test_medicine_exact_code_match(client: TestClient) -> None:
    resp = client.get("/api/medicines/search", params={"q": "DEMO-PMBJP-001"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["error"] is None
    assert body["meta"]["count"] == 1
    item = body["data"][0]
    assert item["med_id"] == "med_demo_001"
    assert item["match_type"] == "jan_aushadhi_code"
    assert item["match_confidence"] == "exact"
    assert item["savings_inr"] == 13.0
    assert item["savings_percent"] == 65.0
    assert item["stock_status"] == "unknown_not_checked"
    assert item["confirmation_notice"] == MEDICINE_CONFIRMATION_NOTICE


def test_medicine_exact_close_weak_matching(client: TestClient) -> None:
    # Exact salt + strength vs conflicting strength (weak)
    r_exact = client.get("/api/medicines/search", params={"q": "Paracetamol 500mg"}).json()
    by_id = {m["med_id"]: m for m in r_exact["data"]}
    assert by_id["med_demo_001"]["match_confidence"] == "exact"
    assert by_id["med_demo_002"]["match_confidence"] == "weak"

    # Base salt without strength -> close (never falsely exact)
    r_close = client.get("/api/medicines/search", params={"q": "Paracetamol"}).json()
    assert all(m["match_confidence"] == "close" for m in r_close["data"])

    # Safe word-start prefix (>= 5 chars) -> weak only
    r_prefix = client.get("/api/medicines/search", params={"q": "Paracet"}).json()
    assert len(r_prefix["data"]) == 2
    assert all(m["match_confidence"] == "weak" for m in r_prefix["data"])

    # Brand search with dosage_form filter
    r_brand = client.get(
        "/api/medicines/search",
        params={"q": "Mox Syrup", "dosage_form": "syrup"},
    ).json()
    assert len(r_brand["data"]) == 1
    assert r_brand["data"][0]["med_id"] == "med_demo_008"
    assert r_brand["data"][0]["match_type"] == "common_brand"


@pytest.mark.parametrize("unsafe_query", ["amol", "tan", "cet", "para", "met", "cin"])
def test_medicine_search_rejects_unsafe_substrings(
    client: TestClient, unsafe_query: str
) -> None:
    resp = client.get("/api/medicines/search", params={"q": unsafe_query})
    assert resp.status_code == 200
    assert resp.json()["data"] == []


def test_medicine_null_prices_yield_null_savings(client: TestClient) -> None:
    amox = client.get(
        "/api/medicines/search",
        params={"q": "Amoxicillin 500mg", "dosage_form": "capsule"},
    ).json()["data"][0]
    assert amox["avg_retail_brand_price_inr"] is None
    assert amox["savings_inr"] is None
    assert amox["savings_percent"] is None

    atorva = client.get(
        "/api/medicines/search",
        params={"q": "Atorvastatin 10mg"},
    ).json()["data"][0]
    assert atorva["jan_aushadhi_price_inr"] is None
    assert atorva["savings_inr"] is None
    assert atorva["savings_percent"] is None


def test_jan_aushadhi_stores_without_coords_omits_distance(client: TestClient) -> None:
    resp = client.get("/api/medicines/jan-aushadhi/stores")
    assert resp.status_code == 200
    body = resp.json()
    assert body["error"] is None
    assert body["meta"]["source"] == "synthetic_demo"
    assert body["meta"]["data_status"] == "synthetic"
    assert body["meta"]["count"] == 3
    assert "distance_method" not in body["meta"]
    for store in body["data"]:
        assert "distance_km" not in store
        assert store["stock_status"] == "unknown_not_checked"
        assert store["source"] == "synthetic_demo"
        assert store["data_status"] == "synthetic"
        assert store["last_verified"] is None


def test_jan_aushadhi_stores_with_coords_and_max_distance(client: TestClient) -> None:
    resp = client.get(
        "/api/medicines/jan-aushadhi/stores",
        params={"lat": 23.2319, "lng": 77.4166, "max_distance_km": 4.0},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "haversine_straight_line" in body["meta"]["distance_method"]
    distances = [s["distance_km"] for s in body["data"]]
    assert distances == sorted(distances)
    assert body["data"][0]["store_id"] == "ja_store_demo_001"
    assert body["data"][0]["distance_km"] == 0.0
    assert all(d <= 4.0 for d in distances)


def test_jan_aushadhi_partial_coords_rejected(client: TestClient) -> None:
    resp = client.get("/api/medicines/jan-aushadhi/stores", params={"lat": 23.2})
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "invalid_location_params"


def test_medicine_and_store_openapi_documented(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/medicines/search" in paths
    assert "/api/medicines/jan-aushadhi/stores" in paths
