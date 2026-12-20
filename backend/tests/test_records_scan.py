"""Focused tests for Backend Module 3: POST /api/records/scan."""

from __future__ import annotations

import importlib.util
import struct
import sys
import zlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.exceptions import ServiceUnavailableError
from app.main import create_app
from app.schemas.records import MEDICINE_CONFIRMATION_NOTICE, OCR_DISCLAIMER
from app.services.ocr_engine import OCREngine, OCRResult, get_ocr_engine

# Minimal valid magic-byte headers for format verification tests
_MINIMAL_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
_MINIMAL_JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32


class _FakeOCREngine(OCREngine):
    """Fake OCR engine that records temp file paths for cleanup assertions."""

    def __init__(self, text: str, *, fail: bool = False) -> None:
        self._text = text
        self._fail = fail
        self.seen_paths: list[Path] = []

    def is_available(self) -> bool:
        return not self._fail

    def extract_text(self, image_path: Path) -> OCRResult:
        self.seen_paths.append(image_path)
        assert image_path.exists(), "Temp file should exist during OCR processing"
        if self._fail:
            raise ServiceUnavailableError(
                code="ocr_unavailable",
                message="Simulated OCR unavailability.",
                details={},
            )
        return OCRResult(raw_text=self._text, engine_name="fake_ocr_test", warnings=[])


def _make_app_with_ocr(
    ocr_engine: OCREngine, *, max_upload_bytes: int = 5 * 1024 * 1024
) -> TestClient:
    settings = Settings(repository_backend="demo", max_upload_bytes=max_upload_bytes)
    app = create_app(settings=settings)
    app.dependency_overrides[get_ocr_engine] = lambda: ocr_engine
    return TestClient(app)


@pytest.mark.parametrize(
    "filename,content_type,payload",
    [
        ("rx.jpg", "image/jpeg", _MINIMAL_JPEG),
        ("rx.jpeg", "image/jpeg", _MINIMAL_JPEG),
        ("rx.png", "image/png", _MINIMAL_PNG),
    ],
)
def test_supported_image_types_and_unconfirmed_candidates(
    filename: str, content_type: str, payload: bytes
) -> None:
    fake_ocr = _FakeOCREngine(
        "Rx:\nTab Paracetamol 500mg BD\nAdvise: Complete Blood Count (CBC)\nLipid Profile"
    )
    local_client = _make_app_with_ocr(fake_ocr)

    resp = local_client.post(
        "/api/records/scan",
        files={"file": (filename, payload, content_type)},
        data={"record_type": "prescription"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["error"] is None
    assert body["meta"]["source"] == "synthetic_demo"
    assert body["meta"]["data_status"] == "synthetic"

    data = body["data"]
    assert data["ocr_engine"] == "fake_ocr_test"
    assert data["record_type"] == "prescription"
    assert data["persisted"] is False
    assert data["disclaimer"] == OCR_DISCLAIMER
    assert data["confirmation_notice"] == MEDICINE_CONFIRMATION_NOTICE

    # Every medicine candidate is unconfirmed and carries its OCR snippet
    assert len(data["medicine_candidates"]) >= 1
    med_cands = {c["medicine"]["med_id"]: c for c in data["medicine_candidates"]}
    assert "med_demo_001" in med_cands
    p500 = med_cands["med_demo_001"]
    assert p500["confirmed"] is False
    assert p500["review_status"] == "unconfirmed_candidate"
    assert p500["ocr_snippet"] == "Tab Paracetamol 500mg BD"
    assert p500["match_confidence"] == "exact"

    # Every diagnostic test candidate is unconfirmed and carries its OCR snippet
    test_names = {c["test_reference"]["test_name"]: c for c in data["test_candidates"]}
    assert "Complete Blood Count (CBC)" in test_names
    assert test_names["Complete Blood Count (CBC)"]["confirmed"] is False
    assert test_names["Complete Blood Count (CBC)"]["review_status"] == "unconfirmed_candidate"
    assert "CBC" in test_names["Complete Blood Count (CBC)"]["ocr_snippet"]
    assert "Lipid Profile" in test_names

    # Temporary upload file cleaned up
    assert len(fake_ocr.seen_paths) == 1
    assert not fake_ocr.seen_paths[0].exists()


@pytest.mark.parametrize(
    "filename,content_type,payload",
    [
        ("report.pdf", "application/pdf", b"%PDF-1.4 fake"),
        ("notes.txt", "text/plain", b"Paracetamol 500mg"),
        ("img.webp", "image/webp", b"RIFF0000WEBP"),
        ("spoofed.png", "image/png", b"not actually a png file"),
        ("spoofed.jpg", "image/jpeg", _MINIMAL_PNG),
    ],
)
def test_unsupported_or_spoofed_file_types_rejected(
    filename: str, content_type: str, payload: bytes
) -> None:
    fake_ocr = _FakeOCREngine("should not run")
    local_client = _make_app_with_ocr(fake_ocr)

    resp = local_client.post(
        "/api/records/scan",
        files={"file": (filename, payload, content_type)},
    )
    assert resp.status_code == 415
    body = resp.json()
    assert body["data"] is None
    assert body["meta"] is None
    assert body["error"]["code"] == "unsupported_file_type"
    assert fake_ocr.seen_paths == []


def test_oversized_upload_rejected() -> None:
    fake_ocr = _FakeOCREngine("should not run")
    local_client = _make_app_with_ocr(fake_ocr, max_upload_bytes=20)

    resp = local_client.post(
        "/api/records/scan",
        files={"file": ("big.png", _MINIMAL_PNG, "image/png")},
    )
    assert resp.status_code == 413
    body = resp.json()
    assert body["error"]["code"] == "file_too_large"
    assert fake_ocr.seen_paths == []


def test_empty_upload_rejected() -> None:
    fake_ocr = _FakeOCREngine("should not run")
    local_client = _make_app_with_ocr(fake_ocr)

    resp = local_client.post(
        "/api/records/scan",
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "empty_upload"


def test_ocr_unavailable_returns_503_and_cleans_temp_file() -> None:
    fake_ocr = _FakeOCREngine("", fail=True)
    local_client = _make_app_with_ocr(fake_ocr)

    resp = local_client.post(
        "/api/records/scan",
        files={"file": ("rx.png", _MINIMAL_PNG, "image/png")},
    )
    assert resp.status_code == 503
    body = resp.json()
    assert body["data"] is None
    assert body["meta"] is None
    assert body["error"]["code"] == "ocr_unavailable"
    assert len(fake_ocr.seen_paths) == 1
    assert not fake_ocr.seen_paths[0].exists()


def _make_solid_png(width: int = 32, height: int = 32) -> bytes:
    """Create a valid uncompressed-friendly solid white RGB PNG using stdlib only."""
    raw = b"".join(b"\x00" + b"\xff\xff\xff" * width for _ in range(height))

    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw))
        + _chunk(b"IEND", b"")
    )


def test_default_rapidocr_missing_returns_503(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(sys.modules, "rapidocr_onnxruntime", None)
    resp = client.post(
        "/api/records/scan",
        files={"file": ("rx.png", _MINIMAL_PNG, "image/png")},
    )
    assert resp.status_code == 503
    body = resp.json()
    assert body["data"] is None
    assert body["meta"] is None
    assert body["error"]["code"] == "ocr_unavailable"


def test_default_rapidocr_when_installed_runs_scan(client: TestClient) -> None:
    if importlib.util.find_spec("rapidocr_onnxruntime") is None:
        pytest.skip("rapidocr-onnxruntime is not installed in this environment")
    resp = client.post(
        "/api/records/scan",
        files={"file": ("blank.png", _make_solid_png(), "image/png")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["error"] is None
    assert body["data"]["ocr_engine"] == "rapidocr"
    assert body["data"]["persisted"] is False


def test_scan_openapi_documented(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/records/scan" in paths
    assert "post" in paths["/api/records/scan"]
