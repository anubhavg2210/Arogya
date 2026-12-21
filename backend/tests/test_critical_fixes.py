"""Regression tests for critical security, privacy, rate-limit, and DB wiring fixes."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.repositories.user_data_demo_repository import InMemoryDemoUserDataRepository
from app.repositories.user_data_provider import get_user_data_repository
from app.routers import ai as ai_router
from app.services.auth import TokenVerifier, VerifiedGoogleIdentity, get_token_verifier
from app.services.rate_limiter import reset_rate_limiter


class _FakeVerifier(TokenVerifier):
    def verify_id_token(self, token: str, *, client_id: str) -> VerifiedGoogleIdentity:
        return VerifiedGoogleIdentity(google_sub="sub-crit-1", email="crit@example.test", name="Crit User")


def test_raw_frontend_env_never_mounted(monkeypatch) -> None:
    from pathlib import Path

    real_is_dir = Path.is_dir

    def _fake_is_dir(self: Path) -> bool:
        if self.parts[-2:] == ("frontend", "dist"):
            return False
        return real_is_dir(self)

    monkeypatch.setattr(Path, "is_dir", _fake_is_dir)
    app = create_app(settings=Settings(app_env="test", repository_backend="demo"))
    client = TestClient(app)
    resp = client.get("/.env")
    assert resp.status_code == 404


def test_rate_limiter_returns_429_envelope() -> None:
    reset_rate_limiter()
    settings = Settings(
        app_env="test",
        repository_backend="demo",
        rate_limit_enabled=True,
        rate_limit_ai_per_minute=2,
    )
    app = create_app(settings=settings)
    client = TestClient(app)
    payload = {"ocr_text": "Hemoglobin 13.0 g/dL 12.0-17.5", "lang": "en"}
    assert client.post("/api/ai/report/summarize", json=payload).status_code == 200
    assert client.post("/api/ai/report/summarize", json=payload).status_code == 200
    r3 = client.post("/api/ai/report/summarize", json=payload)
    assert r3.status_code == 429
    assert r3.json()["error"]["code"] == "rate_limited"
    reset_rate_limiter()


def test_records_analyze_rejects_oversized_spoofed_abha_and_unauth_member() -> None:
    reset_rate_limiter()
    settings = Settings(app_env="test", repository_backend="demo", max_upload_bytes=128)
    app = create_app(settings=settings)
    client = TestClient(app)

    # 1. Oversized bounded read -> 413
    big = b"\x89PNG\r\n\x1a\n" + b"0" * 200
    r_big = client.post(
        "/api/ai/records/analyze",
        files={"file": ("big.png", big, "image/png")},
    )
    assert r_big.status_code == 413
    assert r_big.json()["error"]["code"] == "payload_too_large"

    # 2. Unsupported extension -> 415
    r_ext = client.post(
        "/api/ai/records/analyze",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert r_ext.status_code == 415

    # 3. Full 14-digit ABHA number in abha_address -> 422
    tiny_png = b"\x89PNG\r\n\x1a\n"
    r_abha = client.post(
        "/api/ai/records/analyze",
        data={"abha_address": "12-3456-7890-1234"},
        files={"file": ("ok.png", tiny_png, "image/png")},
    )
    assert r_abha.status_code == 422
    assert r_abha.json()["error"]["code"] == "invalid_abha_identifier"

    # 4. member_id without Bearer token -> 401/503 (never anonymous FHIR reference)
    r_mem = client.post(
        "/api/ai/records/analyze",
        data={"member_id": "mem-spoof-1"},
        files={"file": ("ok.png", tiny_png, "image/png")},
    )
    assert r_mem.status_code in {401, 503}


def test_records_analyze_gates_cloud_llm_behind_allow_cloud_ai(monkeypatch) -> None:
    reset_rate_limiter()
    seen: list[bool] = []

    def _spy_analyze(**kwargs):
        seen.append(kwargs.get("llm_client") is not None)
        return {
            "record_type": kwargs["record_type"],
            "ocr_engine_used": "rapidocr_local",
            "privacy_mode": "local_on_device",
            "disclaimer": "Non-diagnosis test notice.",
        }

    monkeypatch.setattr(ai_router.ocr_pipeline, "analyze_document", _spy_analyze)
    settings = Settings(app_env="test", repository_backend="demo", groq_api_key="test-key")
    app = create_app(settings=settings)
    client = TestClient(app)

    tiny_png = b"\x89PNG\r\n\x1a\n"
    # Default lab_report with allow_cloud_ai=false MUST NOT build an LLM client
    r1 = client.post(
        "/api/ai/records/analyze",
        data={"record_type": "lab_report", "allow_cloud_vision": "false"},
        files={"file": ("lab.png", tiny_png, "image/png")},
    )
    assert r1.status_code == 200
    assert seen[-1] is False

    # Opt-in allow_cloud_ai=true enables LLM client
    r2 = client.post(
        "/api/ai/records/analyze",
        data={"record_type": "lab_report", "allow_cloud_ai": "true"},
        files={"file": ("lab.png", tiny_png, "image/png")},
    )
    assert r2.status_code == 200
    assert seen[-1] is True


def test_abha_consent_enforced_in_family_service() -> None:
    repo = InMemoryDemoUserDataRepository()
    settings = Settings(
        app_env="test",
        repository_backend="demo",
        google_client_id="test-client",
        firebase_project_id=None,
    )
    app = create_app(settings=settings)
    app.dependency_overrides[get_user_data_repository] = lambda: repo
    app.dependency_overrides[get_token_verifier] = lambda: _FakeVerifier()
    client = TestClient(app)

    r_blocked = client.post(
        "/api/family/members",
        headers={"Authorization": "Bearer valid"},
        json={
            "name": "Crit User",
            "relation": "Self",
            "abha_number_masked": "XX-XXXX-XXXX-1234",
            "abha_consent_enabled": False,
        },
    )
    assert r_blocked.status_code == 422
    assert r_blocked.json()["error"]["code"] == "abha_consent_required"

    r_ok = client.post(
        "/api/family/members",
        headers={"Authorization": "Bearer valid"},
        json={
            "name": "Crit User",
            "relation": "Self",
            "abha_number_masked": "XX-XXXX-XXXX-1234",
            "abha_consent_enabled": True,
        },
    )
    assert r_ok.status_code == 201


def test_data_backend_without_db_url_returns_503(monkeypatch) -> None:
    from app.repositories import user_data_provider

    monkeypatch.setattr(user_data_provider, "_build_postgres_user_data_repository", lambda: None)
    settings = Settings(
        app_env="test",
        repository_backend="data",
        google_client_id="test-client",
        firebase_project_id=None,
    )
    app = create_app(settings=settings)
    app.dependency_overrides[get_token_verifier] = lambda: _FakeVerifier()
    client = TestClient(app)
    resp = client.get("/api/family/me", headers={"Authorization": "Bearer valid"})
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "persistent_repository_required"
