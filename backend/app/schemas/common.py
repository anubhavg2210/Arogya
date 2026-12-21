"""Common API envelope, provenance, and error schemas."""

from __future__ import annotations

from datetime import date
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, Field

DataSource = Literal["synthetic_demo", "curated_public", "provider_supplied"]
DataStatus = Literal["synthetic", "unverified", "verified"]

T = TypeVar("T")

DISTANCE_METHOD_NOTE = (
    "haversine_straight_line: approximate straight-line distance in kilometers, "
    "not driving or road distance"
)

ABDM_STATUS_NOTE = (
    "abdm_enabled is only a stored facility field; unless data_status is 'verified', "
    "it does not prove live ABDM record-sharing integration."
)


class ProvenanceMixin(BaseModel):
    """Record-level provenance metadata carried by every facility and price record."""

    source: DataSource = Field(
        ...,
        description=(
            "Origin of this record: synthetic_demo, curated_public, or provider_supplied."
        ),
    )
    data_status: DataStatus = Field(
        ...,
        description=(
            "Verification level: synthetic (demo placeholder), unverified, or verified."
        ),
    )
    last_verified: date | None = Field(
        default=None,
        description="ISO date (YYYY-MM-DD) when this record was last verified, or null.",
    )


class ResponseMeta(BaseModel):
    """Metadata block returned in every successful API response envelope."""

    source: DataSource = Field(
        ...,
        description=(
            "Primary data source for this response. If multiple sources are mixed, "
            "the lowest-trust source is reported."
        ),
    )
    data_status: DataStatus = Field(
        ...,
        description=(
            "Conservative verification status across returned records "
            "(synthetic < unverified < verified)."
        ),
    )
    last_verified: date | None = Field(
        default=None,
        description=(
            "Oldest ISO verification date among returned records when all are verified; "
            "null when unverified or synthetic."
        ),
    )
    count: int | None = Field(
        default=None,
        ge=0,
        description="Number of items returned in this response where applicable.",
    )
    total: int | None = Field(
        default=None,
        ge=0,
        description="Total matching items before pagination where applicable.",
    )
    limit: int | None = Field(
        default=None,
        ge=1,
        description="Applied pagination limit where applicable.",
    )
    offset: int | None = Field(
        default=None,
        ge=0,
        description="Applied pagination offset where applicable.",
    )
    distance_method: str | None = Field(
        default=None,
        description=(
            "Present only when coordinates are supplied; clarifies distance is "
            "approximate straight-line Haversine distance, not driving distance."
        ),
    )
    notes: list[str] | None = Field(
        default=None,
        description="Contextual notices such as ABDM or synthetic-data disclaimers.",
    )


class ErrorDetail(BaseModel):
    """Structured machine-readable error payload."""

    code: str = Field(
        ...,
        description="Stable machine-readable error code.",
        examples=["hospital_not_found", "validation_error"],
    )
    message: str = Field(
        ...,
        description="Clear human-readable error message.",
    )
    details: dict[str, Any] = Field(
        default_factory=dict,
        description="Optional structured context for debugging or UI handling.",
    )


class ApiResponse(BaseModel, Generic[T]):
    """Standard success response envelope for all Module 1 endpoints."""

    data: T
    meta: ResponseMeta
    error: None = None


class ErrorResponse(BaseModel):
    """Standard error response envelope for all Module 1 error responses."""

    data: None = None
    meta: None = None
    error: ErrorDetail


class HealthData(BaseModel):
    """Health check payload."""

    status: Literal["ok"] = "ok"
    service: str
    version: str
    module: str = "module_1_facility_discovery"
    repository_backend: str
    db_connected: bool | None = None
