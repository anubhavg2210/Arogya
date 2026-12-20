"""Schemas for cost estimation (POST /api/cost/estimate) and treatment cost records."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import DataSource, DataStatus, ProvenanceMixin
from app.schemas.facility import HospitalCategory

COST_DISCLAIMER = (
    "Indicative estimate based on available public, provider-supplied, or synthetic "
    "data. Actual costs may vary. This is not medical advice."
)

ConfidenceLevel = Literal["low", "medium", "high"]
TreatmentType = Literal["opd", "ipd", "day_care", "diagnostic", "surgery", "consultation"]


class TreatmentCostRecord(ProvenanceMixin):
    """Equivalent of a treatment_costs.csv record.

    Numeric fields intentionally avoid silent repair so corrupted source rows can
    be detected and reported with a controlled data validation error naming cost_id.
    """

    cost_id: str = Field(..., description="Unique cost record identifier.")
    hospital_id: str | None = Field(
        default=None,
        description="Specific hospital_id if hospital-level, else null for benchmark/group record.",
    )
    hospital_category: HospitalCategory | None = Field(
        default=None,
        description="Hospital ownership category: govt, trust, private, or corporate.",
    )
    city_tier: str | None = Field(
        default=None, description="City tier (e.g., tier_1, tier_2, tier_3)."
    )
    specialty: str | None = Field(default=None, description="Medical specialty.")
    treatment_name: str = Field(..., description="Treatment or procedure name.")
    treatment_type: str | None = Field(
        default=None,
        description="Treatment type (e.g., opd, ipd, day_care, surgery, diagnostic).",
    )
    room_category: str | None = Field(
        default=None,
        description="Room category (e.g., general_ward, semi_private, private, deluxe, opd).",
    )
    cost_min_inr: float | None = Field(
        default=None, description="Lower bound base treatment cost in INR."
    )
    cost_expected_inr: float | None = Field(
        default=None, description="Expected base treatment cost in INR."
    )
    cost_max_inr: float | None = Field(
        default=None, description="Upper bound base treatment cost in INR."
    )
    est_diagnostics_inr: float | None = Field(
        default=None, description="Estimated diagnostics add-on cost in INR, or null if unknown."
    )
    est_medicines_inr: float | None = Field(
        default=None, description="Estimated medicines add-on cost in INR, or null if unknown."
    )
    est_followup_inr: float | None = Field(
        default=None, description="Estimated follow-up add-on cost in INR, or null if unknown."
    )
    confidence_level: ConfidenceLevel = Field(
        ...,
        description="Supplied qualitative confidence level (never fabricated precision).",
    )
    data_source: str = Field(
        ...,
        description="Specific dataset/reference label (e.g., synthetic_demo_treatment_costs_v1).",
    )


class CostEstimateRequest(BaseModel):
    """Input payload for POST /api/cost/estimate."""

    treatment_name: str = Field(
        ...,
        min_length=1,
        max_length=150,
        description="Required treatment or procedure name.",
        examples=["Cataract Surgery (Phaco)"],
    )
    treatment_type: str | None = Field(
        default=None,
        min_length=1,
        max_length=50,
        description="Optional treatment type (e.g., ipd, opd, day_care, surgery).",
    )
    specialty: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
        description="Optional medical specialty.",
    )
    hospital_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
        description="Optional hospital ID for exact hospital-level matching first.",
    )
    hospital_category: HospitalCategory | None = Field(
        default=None,
        description="Optional hospital ownership category: govt, trust, private, or corporate.",
    )
    city_tier: str | None = Field(
        default=None,
        min_length=1,
        max_length=30,
        description="Optional city tier (e.g., tier_1, tier_2, tier_3).",
    )
    room_category: str | None = Field(
        default=None,
        min_length=1,
        max_length=50,
        description="Optional room category (e.g., general_ward, semi_private, private).",
    )
    include_addons: bool = Field(
        default=True,
        description=(
            "When true, include known diagnostics, medicines, and follow-up estimates "
            "in the itemized breakdown and total INR range."
        ),
    )

    @field_validator(
        "treatment_name",
        "treatment_type",
        "specialty",
        "hospital_id",
        "hospital_category",
        "city_tier",
        "room_category",
    )
    @classmethod
    def strip_strings(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("treatment_name")
    @classmethod
    def require_non_blank_treatment(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("treatment_name must not be empty.")
        return value.strip()


class MatchedCostContext(BaseModel):
    """Context of the matched treatment cost record."""

    cost_id: str
    match_type: Literal["exact_hospital", "compatible_benchmark"]
    hospital_id: str | None = None
    hospital_category: HospitalCategory | None = None
    city_tier: str | None = None
    specialty: str | None = None
    treatment_name: str
    treatment_type: str | None = None
    room_category: str | None = None
    matched_fields: list[str] = Field(default_factory=list)
    unmatched_requested_fields: list[str] = Field(default_factory=list)


class CostItemizedBreakdown(BaseModel):
    """Itemized INR cost breakdown."""

    base_treatment_min_inr: float | None = None
    base_treatment_expected_inr: float | None = None
    base_treatment_max_inr: float | None = None
    addons_included: bool
    diagnostics_inr: float | None = None
    medicines_inr: float | None = None
    followup_inr: float | None = None
    addons_total_inr: float | None = Field(
        default=None,
        description=(
            "Sum of known add-ons when include_addons=true and at least one add-on "
            "is known; 0.0 when include_addons=false; null if no add-ons are known."
        ),
    )


class CostEstimateResponseData(BaseModel):
    """Response data for POST /api/cost/estimate."""

    estimate_status: Literal["estimate_available", "no_estimate_available"]
    matched_context: MatchedCostContext | None = None
    low_inr: float | None = None
    expected_inr: float | None = None
    high_inr: float | None = None
    breakdown: CostItemizedBreakdown | None = None
    confidence_level: ConfidenceLevel | None = None
    confidence_basis: str | None = None
    data_source: str | None = None
    source: DataSource
    data_status: DataStatus
    last_verified: date | None = None
    assumptions: list[str] = Field(default_factory=list)
    unknown_fields: list[str] = Field(default_factory=list)
    message: str | None = None
    disclaimer: str = COST_DISCLAIMER
