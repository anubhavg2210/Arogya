"""Request and response schemas for POST /api/hospitals/compare."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import ProvenanceMixin
from app.schemas.facility import HospitalCategory

PriorityLevel = Literal["low", "medium", "high"]


class ComparePreferences(BaseModel):
    """Optional user preferences used to score and explain hospital comparison."""

    specialty: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
        description="Desired medical specialty to check against hospital/doctor listings.",
    )
    lat: float | None = Field(
        default=None,
        ge=-90,
        le=90,
        description="User latitude (-90 to 90). Must be provided together with lng.",
    )
    lng: float | None = Field(
        default=None,
        ge=-180,
        le=180,
        description="User longitude (-180 to 180). Must be provided together with lat.",
    )
    max_distance_km: float | None = Field(
        default=None,
        gt=0,
        le=1000,
        description=(
            "Preferred maximum approximate straight-line distance in km. "
            "Requires both lat and lng."
        ),
    )
    required_facilities: list[str] = Field(
        default_factory=list,
        max_length=20,
        description="List of facilities the user requires (case-insensitive matching).",
    )
    budget_priority: PriorityLevel = Field(
        default="medium",
        description="Relative weight given to lower known consultation fees.",
    )
    distance_priority: PriorityLevel = Field(
        default="medium",
        description="Relative weight given to shorter straight-line distance.",
    )

    @field_validator("specialty")
    @classmethod
    def strip_specialty(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("required_facilities")
    @classmethod
    def clean_facilities(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for item in values:
            stripped = item.strip()
            if not stripped:
                continue
            key = stripped.lower()
            if key not in seen:
                seen.add(key)
                cleaned.append(stripped)
        return cleaned

    @model_validator(mode="after")
    def validate_location_pair(self) -> ComparePreferences:
        has_lat = self.lat is not None
        has_lng = self.lng is not None
        if has_lat != has_lng:
            raise ValueError("Both lat and lng must be provided together.")
        if self.max_distance_km is not None and not (has_lat and has_lng):
            raise ValueError(
                "Both lat and lng are required when max_distance_km is provided."
            )
        return self


class CompareRequest(BaseModel):
    """Input payload for comparing 2 to 4 hospitals side by side."""

    hospital_ids: list[str] = Field(
        ...,
        min_length=2,
        max_length=4,
        description="2 to 4 unique hospital IDs to compare.",
        examples=[["hosp_demo_001", "hosp_demo_002"]],
    )
    preferences: ComparePreferences = Field(
        default_factory=ComparePreferences,
        description="Optional preferences for transparent comparison scoring.",
    )

    @field_validator("hospital_ids")
    @classmethod
    def validate_unique_ids(cls, values: list[str]) -> list[str]:
        cleaned = [v.strip() for v in values]
        if any(not v for v in cleaned):
            raise ValueError("hospital_ids must not contain empty strings.")
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("hospital_ids must be unique (no duplicates allowed).")
        return cleaned


class HospitalComparisonItem(ProvenanceMixin):
    """Comparable snapshot for one hospital in a side-by-side comparison."""

    hospital_id: str
    name: str
    category: HospitalCategory
    address: str | None = None
    phone: str | None = None
    specialties: list[str] = Field(default_factory=list)
    facilities: list[str] = Field(default_factory=list)
    room_tiers: list[str] = Field(default_factory=list)
    emergency_available: bool | None = None
    cashless_schemes: list[str] = Field(default_factory=list)
    abdm_enabled: bool | None = None
    abdm_note: str
    rating: float | None = None
    operating_hours: str | None = None
    doctor_count: int = 0
    min_consultation_fee_inr: float | None = Field(
        default=None,
        description=(
            "Lowest known doctor consultation fee in INR (filtered by specialty if given). "
            "Null when no fee is known; never guessed."
        ),
    )
    avg_consultation_fee_inr: float | None = Field(
        default=None,
        description=(
            "Mean of known doctor consultation fees in INR (filtered by specialty if given). "
            "Null when no fee is known; never guessed."
        ),
    )
    distance_km: float | None = Field(
        default=None,
        description=(
            "Approximate straight-line (Haversine) distance in km. "
            "Omitted when coordinates are not supplied."
        ),
    )
    within_max_distance: bool | None = Field(
        default=None,
        description="Whether distance_km <= max_distance_km; null if not applicable.",
    )
    specialty_match: bool | None = Field(
        default=None,
        description="Whether the hospital/doctors list the requested specialty.",
    )
    matched_facilities: list[str] = Field(default_factory=list)
    missing_facilities: list[str] = Field(default_factory=list)
    unknown_fields: list[str] = Field(
        default_factory=list,
        description="Fields whose values are unknown (null) and were not guessed or imputed.",
    )


class FactorScore(BaseModel):
    """Transparent contribution of a single criterion to a hospital's match score."""

    factor: str
    status: Literal["scored", "skipped_unknown", "not_requested"]
    points: float = 0.0
    max_points: float = 0.0
    weight: float = 1.0
    reason: str


class HospitalScoreBreakdown(BaseModel):
    """Complete scoring breakdown for one hospital."""

    hospital_id: str
    name: str
    total_score: float = Field(
        ..., description="Normalized preference-match score (0 to 100) across known scored factors."
    )
    raw_points: float
    possible_points: float
    within_max_distance: bool | None = None
    factors: list[FactorScore]


class ComparisonRow(BaseModel):
    """Field-by-field row for easy side-by-side table rendering."""

    field: str
    label: str
    values: dict[str, Any] = Field(
        ..., description="Mapping from hospital_id to value (null when unknown)."
    )


class RecommendationResult(BaseModel):
    """Transparent preference-match explanation."""

    label: Literal["best match for selected preferences"] = (
        "best match for selected preferences"
    )
    hospital_id: str | None = Field(
        default=None,
        description=(
            "Hospital ID that best matches the selected preferences, or null if no "
            "scorable preference data was available."
        ),
    )
    hospital_name: str | None = None
    tied_hospital_ids: list[str] = Field(
        default_factory=list,
        description="Hospital IDs tied for the top preference-match score, if any.",
    )
    explanation: str
    disclaimer: str
    score_breakdown: list[HospitalScoreBreakdown]


class CompareResponseData(BaseModel):
    """Payload returned in data for POST /api/hospitals/compare."""

    hospitals: list[HospitalComparisonItem]
    comparison_matrix: list[ComparisonRow]
    preferences_applied: ComparePreferences
    recommendation: RecommendationResult
