"""Schemas for Backend Module 5: deterministic safe symptom routing."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import DataSource, DataStatus
from app.schemas.family_plans import LanguageCode

SYMPTOM_DISCLAIMER = (
    "This deterministic keyword routing tool is informational only and does NOT "
    "diagnose medical conditions, infer diseases, recommend home remedies, or "
    "replace advice from a qualified healthcare professional."
)

SYMPTOM_DISCLAIMER_HI = (
    "यह कीवर्ड-आधारित रूटिंग केवल जानकारी के लिए है। यह बीमारी का निदान नहीं करता, "
    "घरेलू उपाय नहीं सुझाता और योग्य चिकित्सक की सलाह का विकल्प नहीं है।"
)


class SymptomRouteRequest(BaseModel):
    """Request payload for POST /api/symptoms/route."""

    model_config = ConfigDict(extra="forbid")

    message: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="User-entered symptom text (bounded to 500 chars).",
        examples=["I have had fever and cough for two days"],
    )
    lang: LanguageCode = Field(
        default="en",
        description="Response language: 'en' or 'hi'.",
    )

    @field_validator("message")
    @classmethod
    def strip_non_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("message must not be empty.")
        return cleaned


class SymptomRouteResponseData(BaseModel):
    """Response payload for POST /api/symptoms/route."""

    routing_status: Literal["matched", "cannot_determine"]
    matched_category: str | None = None
    matched_keywords: list[str] = Field(default_factory=list)
    recommended_specialty: str | None = None
    general_guidance: str | None = None
    is_emergency_red_flag: bool = False
    red_flag_message: str | None = None
    lang: LanguageCode
    source: DataSource
    data_status: DataStatus
    last_verified: date | None = None
    disclaimer: str
