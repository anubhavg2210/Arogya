"""Diagnostic lab and test-price discovery API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.exceptions import InvalidParametersError
from app.repositories.base import FacilityRepository
from app.repositories.provider import get_facility_repository
from app.routers.responses import envelope_json_response
from app.schemas.common import ApiResponse, ErrorResponse
from app.schemas.facility import LabWithTests
from app.services import lab_service

router = APIRouter(prefix="/api/labs", tags=["Diagnostic Labs"])


@router.get(
    "/nearby",
    response_model=ApiResponse[list[LabWithTests]],
    response_model_exclude_unset=True,
    responses={
        422: {"model": ErrorResponse, "description": "Invalid filter, coordinate, or pagination parameters."},
    },
    summary="Find diagnostic labs and matching test prices",
    description=(
        "Returns diagnostic labs and matching lab test price records. "
        "Savings (savings_inr, savings_percent) are computed ONLY when both "
        "lab_price_inr and avg_hospital_price_inr are known. "
        "Approximate straight-line (Haversine) distance_km is included ONLY when "
        "both valid lat and lng are supplied."
    ),
)
def list_nearby_labs(
    lat: float | None = Query(
        default=None,
        ge=-90,
        le=90,
        description="Latitude in decimal degrees (-90 to 90). Requires lng.",
    ),
    lng: float | None = Query(
        default=None,
        ge=-180,
        le=180,
        description="Longitude in decimal degrees (-180 to 180). Requires lat.",
    ),
    test_name: str | None = Query(
        default=None,
        min_length=1,
        max_length=100,
        description="Case-insensitive substring match against diagnostic test names.",
    ),
    category: str | None = Query(
        default=None,
        min_length=1,
        max_length=50,
        description="Exact (case-insensitive) match against test category.",
    ),
    max_distance_km: float | None = Query(
        default=None,
        gt=0,
        le=1000,
        description=(
            "Maximum approximate straight-line (Haversine) distance in km. "
            "Requires both lat and lng."
        ),
    ),
    home_collection: bool | None = Query(
        default=None,
        description="Filter by reported home_collection availability (unknown/null excluded).",
    ),
    nabl_accredited: bool | None = Query(
        default=None,
        description="Filter by stored nabl_accredited flag (unknown/null excluded).",
    ),
    limit: int | None = Query(
        default=None,
        ge=1,
        le=100,
        description="Maximum number of labs to return (bounded by MAX_PAGE_LIMIT, default 20).",
    ),
    offset: int = Query(
        default=0,
        ge=0,
        description="Number of matching labs to skip for pagination.",
    ),
    repo: FacilityRepository = Depends(get_facility_repository),
    settings: Settings = Depends(get_settings),
) -> JSONResponse:
    effective_limit = settings.default_page_limit if limit is None else limit
    if effective_limit > settings.max_page_limit:
        raise InvalidParametersError(
            code="pagination_limit_exceeded",
            message=f"'limit' cannot exceed MAX_PAGE_LIMIT ({settings.max_page_limit}).",
            details={"limit": effective_limit, "max_page_limit": settings.max_page_limit},
        )

    envelope = lab_service.list_nearby_labs(
        repo,
        lat=lat,
        lng=lng,
        test_name=test_name,
        category=category,
        max_distance_km=max_distance_km,
        home_collection=home_collection,
        nabl_accredited=nabl_accredited,
        limit=effective_limit,
        offset=offset,
    )
    return envelope_json_response(envelope)
