"""Focused tests for Backend Module 2: POST /api/coverage/check."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.schemas.coverage import COVERAGE_DISCLAIMER


def test_abha_is_always_not_insurance(client: TestClient) -> None:
    for tx_type in ("opd", "ipd", "emergency"):
        resp = client.post(
            "/api/coverage/check",
            json={
                "plan_id": "abha_id",
                "treatment_type": tx_type,
                "treatment_category": "cardiology",
                "hospital_cashless_schemes": ["ABHA", "PM-JAY"],
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["error"] is None
        data = body["data"]
        assert data["coverage_status"] == "likely_not_covered"
        assert data["matched_rule"]["is_insurance"] is False
        assert "not health insurance" in data["reason"].lower()
        assert "identity" in data["reason"].lower()
        assert data["disclaimer"] == COVERAGE_DISCLAIMER


def test_pmjay_does_not_cover_opd(client: TestClient) -> None:
    resp = client.post(
        "/api/coverage/check",
        json={
            "plan_id": "pmjay_demo",
            "treatment_type": "opd",
            "treatment_category": "cardiology",
            "hospital_cashless_schemes": ["PM-JAY"],
        },
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["coverage_status"] == "likely_not_covered"
    assert "opd" in data["reason"].lower()
    assert data["matched_rule"]["covers_opd"] is False


def test_pmjay_unknown_empanelment_returns_cannot_determine(client: TestClient) -> None:
    resp = client.post(
        "/api/coverage/check",
        json={
            "plan_id": "pmjay_demo",
            "treatment_type": "ipd",
            "treatment_category": "cardiology",
        },
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["coverage_status"] == "cannot_determine"
    assert "empanelment" in data["reason"].lower()
    assert data["disclaimer"] == COVERAGE_DISCLAIMER


def test_pmjay_with_confirmed_scheme_list_and_room_limit_condition(
    client: TestClient,
) -> None:
    resp = client.post(
        "/api/coverage/check",
        json={
            "plan_id": "pmjay_demo",
            "treatment_type": "ipd",
            "treatment_category": "cardiology",
            "hospital_cashless_schemes": ["PM-JAY"],
            "requested_room_category": "private",
        },
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["coverage_status"] == "likely_covered"
    assert any("exceeds listed room limit" in c.lower() for c in data["exclusions_or_conditions"])


def test_pmjay_hospital_not_empaneled_returns_likely_not_covered(
    client: TestClient,
) -> None:
    resp = client.post(
        "/api/coverage/check",
        json={
            "plan_id": "pmjay_demo",
            "treatment_type": "ipd",
            "treatment_category": "orthopedics",
            "hospital_cashless_schemes": ["Other Scheme"],
        },
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["coverage_status"] == "likely_not_covered"


def test_excluded_item_returns_likely_not_covered(client: TestClient) -> None:
    resp = client.post(
        "/api/coverage/check",
        json={
            "plan_id": "private_basic_demo",
            "treatment_type": "ipd",
            "treatment_name": "Cosmetic Surgery (Rhinoplasty)",
        },
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["coverage_status"] == "likely_not_covered"
    assert "cosmetic surgery" in data["reason"].lower()


def test_generic_surgery_word_does_not_falsely_trigger_cosmetic_exclusion(
    client: TestClient,
) -> None:
    resp = client.post(
        "/api/coverage/check",
        json={
            "plan_id": "private_basic_demo",
            "treatment_type": "surgery",
            "treatment_category": "general surgery",
            "treatment_name": "Laparoscopic Appendectomy",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["coverage_status"] == "likely_covered"


def test_unknown_plan_id_returns_404_envelope(client: TestClient) -> None:
    resp = client.post(
        "/api/coverage/check",
        json={
            "plan_id": "nonexistent_plan",
            "treatment_type": "ipd",
            "treatment_category": "cardiology",
        },
    )
    assert resp.status_code == 404
    body = resp.json()
    assert body["data"] is None
    assert body["meta"] is None
    assert body["error"]["code"] == "plan_not_found"


def test_coverage_validation_requires_category_or_name(client: TestClient) -> None:
    resp = client.post(
        "/api/coverage/check",
        json={
            "plan_id": "pmjay_demo",
            "treatment_type": "ipd",
        },
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"


def test_coverage_openapi_documented(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/coverage/check" in paths
    assert "post" in paths["/api/coverage/check"]
