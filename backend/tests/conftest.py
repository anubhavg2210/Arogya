"""Pytest configuration and shared TestClient fixture."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture()
def client() -> TestClient:
    settings = Settings(
        cors_origins=("http://localhost:3000",),
        cors_allow_credentials=False,
        default_page_limit=20,
        max_page_limit=100,
        repository_backend="demo",
    )
    app = create_app(settings=settings)
    return TestClient(app)
