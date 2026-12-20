"""Tests for validation, error envelopes, health, CORS, metadata, and OpenAPI."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.schemas.common import ProvenanceMixin
from app.services.metadata import build_response_meta


def test_health_endpoint(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["error"] is None
    assert body["data"]["status"] == "ok"
    assert body["data"]["module"] == "module_1_facility_discovery"
    assert body["meta"]["source"] == "synthetic_demo"
    assert body["meta"]["data_status"] == "synthetic"


@pytest.mark.parametrize(
    "endpoint,params",
    [
        ("/api/hospitals", {"lat": 22.7}),
        ("/api/hospitals", {"lng": 75.8}),
        ("/api/hospitals", {"max_distance_km": 5}),
        ("/api/labs/nearby", {"lat": 22.7}),
        ("/api/labs/nearby", {"lng": 75.8}),
        ("/api/labs/nearby", {"max_distance_km": 5}),
    ],
)
def test_partial_location_params_rejected(
    client: TestClient, endpoint: str, params: dict[str, object]
) -> None:
    resp = client.get(endpoint, params=params)
    assert resp.status_code == 422
    body = resp.json()
    assert body["data"] is None
    assert body["meta"] is None
    assert body["error"]["code"] == "invalid_location_params"


@pytest.mark.parametrize(
    "params",
    [
        {"lat": 91, "lng": 75},
        {"lat": -91, "lng": 75},
        {"lat": 22, "lng": 181},
        {"lat": 22, "lng": -181},
        {"lat": 22, "lng": 75, "max_distance_km": 0},
        {"lat": 22, "lng": 75, "max_distance_km": -2},
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
    ],
)
def test_range_and_pagination_validation(
    client: TestClient, params: dict[str, object]
) -> None:
    for endpoint in ("/api/hospitals", "/api/labs/nearby"):
        resp = client.get(endpoint, params=params)
        assert resp.status_code == 422
        body = resp.json()
        assert body["data"] is None
        assert body["meta"] is None
        assert body["error"]["code"] == "validation_error"


def test_compare_validation_and_missing_ids(client: TestClient) -> None:
    # Too few
    resp_one = client.post("/api/hospitals/compare", json={"hospital_ids": ["hosp_demo_001"]})
    assert resp_one.status_code == 422
    assert resp_one.json()["error"]["code"] == "validation_error"

    # Too many
    resp_five = client.post(
        "/api/hospitals/compare",
        json={"hospital_ids": ["a", "b", "c", "d", "e"]},
    )
    assert resp_five.status_code == 422
    assert resp_five.json()["error"]["code"] == "validation_error"

    # Duplicates
    resp_dup = client.post(
        "/api/hospitals/compare",
        json={"hospital_ids": ["hosp_demo_001", "hosp_demo_001"]},
    )
    assert resp_dup.status_code == 422
    assert resp_dup.json()["error"]["code"] == "validation_error"

    # Missing ID
    resp_missing = client.post(
        "/api/hospitals/compare",
        json={"hospital_ids": ["hosp_demo_001", "hosp_does_not_exist"]},
    )
    assert resp_missing.status_code == 404
    body = resp_missing.json()
    assert body["error"]["code"] == "hospital_not_found"
    assert body["error"]["details"]["missing_hospital_ids"] == ["hosp_does_not_exist"]


def test_cors_blocks_wildcard_with_credentials() -> None:
    with pytest.raises(ValueError, match="wildcard origin"):
        Settings(cors_origins=("*",), cors_allow_credentials=True)


def test_metadata_aggregation_is_conservative() -> None:
    verified = ProvenanceMixin(
        source="provider_supplied",
        data_status="verified",
        last_verified=date(2026, 10, 1),
    )
    unverified = ProvenanceMixin(
        source="curated_public",
        data_status="unverified",
        last_verified=None,
    )
    mixed_meta = build_response_meta([verified, unverified])
    assert mixed_meta.source == "curated_public"
    assert mixed_meta.data_status == "unverified"
    assert mixed_meta.last_verified is None

    verified_older = ProvenanceMixin(
        source="provider_supplied",
        data_status="verified",
        last_verified=date(2026, 8, 15),
    )
    all_verified_meta = build_response_meta([verified, verified_older])
    assert all_verified_meta.source == "provider_supplied"
    assert all_verified_meta.data_status == "verified"
    assert all_verified_meta.last_verified == date(2026, 8, 15)


def test_openapi_documents_all_module_1_endpoints(client: TestClient) -> None:
    resp = client.get("/openapi.json")
    assert resp.status_code == 200
    paths = resp.json()["paths"]
    assert "/health" in paths
    assert "/api/hospitals" in paths
    assert "/api/hospitals/{hospital_id}" in paths
    assert "/api/hospitals/compare" in paths
    assert "/api/labs/nearby" in paths
