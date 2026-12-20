"""Schemas for deterministic coverage rule lookup (POST /api/coverage/check)."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import DataSource, DataStatus, ProvenanceMixin

CoverageStatus = Literal["likely_covered", "likely_not_covered", "cannot_determine"]

COVERAGE_DISCLAIMER = (
    "Demo rule lookup only, not an eligibility decision, pre-authorization, or claim "
    "guarantee. Actual coverage depends on active policy terms, waiting periods, "
    "empanelment, and insurer/scheme verification. No live insurer API is called."
)

ABHA_NOT_INSURANCE_EXPLANATION = (
    "ABHA (Ayushman Bharat Health Account) is a digital health identity and "
    "record-sharing ID, NOT health insurance. It does not pay for or cover medical "
    "treatments, OPD visits, or hospitalization expenses."
)


class InsuranceRule(ProvenanceMixin):
    """Equivalent of an insurance_rules.json record."""

    plan_id: str = Field(..., description="Unique plan or health ID scheme identifier.")
    provider_type: str = Field(
        ...,
        description=(
            "Provider/program type (e.g., government_scheme, private_insurance, "
            "employer_group, health_identity)."
        ),
    )
    plan_name: str = Field(..., description="Display name of the plan or scheme.")
    is_insurance: bool = Field(
        ...,
        description="False for non-insurance identifiers like ABHA.",
    )
    annual_limit_inr: float | None = Field(
        default=None, ge=0, description="Annual coverage limit in INR, or null if N/A/unknown."
    )
    covers_opd: bool | None = Field(
        default=None,
        description="Whether OPD is covered under this rule; null if unknown/conditional.",
    )
    covers_hospitalization: bool | None = Field(
        default=None,
        description="Whether inpatient hospitalization is covered; null if unknown.",
    )
    pre_existing_waiting_days: int | None = Field(
        default=None,
        ge=0,
        description="Pre-existing condition waiting period in days, or null if N/A/unknown.",
    )
    copay_percent: float | None = Field(
        default=None,
        ge=0,
        le=100,
        description="Indicative co-pay percentage, or null if N/A/unknown.",
    )
    room_rent_limit: str | None = Field(
        default=None,
        description="Room rent limit rule text if known, else null.",
    )
    covered_categories: list[str] = Field(
        default_factory=list,
        description="Listed covered treatment categories.",
    )
    excluded_items: list[str] = Field(
        default_factory=list,
        description="Listed exclusions or non-covered items.",
    )
    notes: str | None = Field(
        default=None, description="Additional rule notes or conditions."
    )
    scheme_aliases: list[str] = Field(
        default_factory=list,
        description="Aliases matched against hospital cashless_schemes (e.g., PM-JAY, CGHS).",
    )


class CoverageCheckRequest(BaseModel):
    """Input payload for POST /api/coverage/check."""

    plan_id: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Plan or scheme ID (e.g., pmjay_demo, cghs_demo, abha_id, private_basic_demo).",
        examples=["pmjay_demo"],
    )
    treatment_type: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Treatment type (e.g., opd, ipd, hospitalization, day_care, diagnostic).",
        examples=["ipd"],
    )
    treatment_category: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
        description="Optional treatment category (e.g., cardiology, ophthalmology, cosmetic).",
    )
    treatment_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=150,
        description="Optional treatment name used for exclusion/category checks.",
    )
    hospital_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
        description="Optional hospital ID to check stored cashless_schemes if available.",
    )
    hospital_cashless_schemes: list[str] | None = Field(
        default=None,
        description=(
            "Optional list of cashless schemes accepted at the hospital, if known. "
            "Omit or pass null when unknown."
        ),
    )
    requested_room_category: str | None = Field(
        default=None,
        min_length=1,
        max_length=50,
        description="Optional requested room category (e.g., general_ward, semi_private, private, deluxe).",
    )

    @field_validator(
        "plan_id",
        "treatment_type",
        "treatment_category",
        "treatment_name",
        "hospital_id",
        "requested_room_category",
    )
    @classmethod
    def strip_value(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("hospital_cashless_schemes")
    @classmethod
    def clean_schemes(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        return [v.strip() for v in values if v and v.strip()]

    @model_validator(mode="after")
    def require_category_or_name(self) -> CoverageCheckRequest:
        if not self.treatment_category and not self.treatment_name:
            raise ValueError(
                "At least one of 'treatment_category' or 'treatment_name' is required."
            )
        return self


class MatchedRuleSummary(BaseModel):
    """Snapshot of the matched insurance/scheme rule."""

    plan_id: str
    provider_type: str
    plan_name: str
    is_insurance: bool
    annual_limit_inr: float | None = None
    covers_opd: bool | None = None
    covers_hospitalization: bool | None = None
    pre_existing_waiting_days: int | None = None
    copay_percent: float | None = None
    room_rent_limit: str | None = None
    covered_categories: list[str] = Field(default_factory=list)
    excluded_items: list[str] = Field(default_factory=list)
    notes: str | None = None


class CoverageCheckResponseData(BaseModel):
    """Response data for POST /api/coverage/check."""

    coverage_status: CoverageStatus
    reason: str
    matched_rule: MatchedRuleSummary
    exclusions_or_conditions: list[str] = Field(default_factory=list)
    source: DataSource
    data_status: DataStatus
    last_verified: date | None = None
    disclaimer: str = COVERAGE_DISCLAIMER
