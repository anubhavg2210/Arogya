"""Injectable OCR engine abstraction for Backend Module 3."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import Depends

from app.config import Settings, get_settings
from app.exceptions import ServiceUnavailableError


@dataclass(frozen=True)
class OCRResult:
    """Output returned by an OCR engine implementation."""

    raw_text: str
    engine_name: str
    warnings: list[str] = field(default_factory=list)


class OCREngine(ABC):
    """Abstract OCR interface so engines can be swapped or mocked in tests."""

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if the underlying OCR dependency/model is ready."""

    @abstractmethod
    def extract_text(self, image_path: Path) -> OCRResult:
        """Extract text from a temporary image file path."""


class RapidOCREngine(OCREngine):
    """Local RapidOCR adapter loaded lazily.

    Never fabricates text when RapidOCR or its ONNX model is unavailable; raises
    ``ServiceUnavailableError`` (HTTP 503) instead.
    """

    def __init__(self) -> None:
        self._engine: Any = None
        self._load_error: str | None = None
        self._attempted_load = False

    def _ensure_loaded(self) -> Any:
        if self._attempted_load:
            return self._engine
        self._attempted_load = True
        try:
            from rapidocr_onnxruntime import RapidOCR  # type: ignore[import-not-found]

            self._engine = RapidOCR()
        except Exception as exc:
            self._engine = None
            self._load_error = f"{type(exc).__name__}: {exc}"
        return self._engine

    def is_available(self) -> bool:
        return self._ensure_loaded() is not None

    def extract_text(self, image_path: Path) -> OCRResult:
        engine = self._ensure_loaded()
        if engine is None:
            raise ServiceUnavailableError(
                code="ocr_unavailable",
                message=(
                    "OCR engine (RapidOCR) is not installed or its model failed to load. "
                    "No OCR extraction was performed."
                ),
                details={
                    "ocr_backend": "rapidocr",
                    "reason": self._load_error or "dependency_not_installed",
                    "install_hint": "Install optional dependency: rapidocr-onnxruntime",
                },
            )

        try:
            result, _elapsed = engine(str(image_path))
        except Exception as exc:
            raise ServiceUnavailableError(
                code="ocr_execution_failed",
                message="OCR extraction failed on the uploaded image.",
                details={"ocr_backend": "rapidocr", "error_type": type(exc).__name__},
            ) from exc

        lines: list[str] = []
        if result:
            for item in result:
                # RapidOCR returns tuples of (bbox, text, score)
                if isinstance(item, (list, tuple)) and len(item) >= 2 and item[1]:
                    lines.append(str(item[1]).strip())

        warnings: list[str] = []
        if not lines:
            warnings.append("OCR completed but no readable text was detected in the image.")

        return OCRResult(
            raw_text="\n".join(lines),
            engine_name="rapidocr",
            warnings=warnings,
        )


def get_ocr_engine(settings: Settings = Depends(get_settings)) -> OCREngine:
    """FastAPI dependency returning the configured OCR engine adapter."""
    if settings.ocr_backend == "rapidocr":
        return RapidOCREngine()
    raise ServiceUnavailableError(
        code="ocr_unavailable",
        message=f"Unsupported OCR_BACKEND '{settings.ocr_backend}'.",
        details={"ocr_backend": settings.ocr_backend},
    )
