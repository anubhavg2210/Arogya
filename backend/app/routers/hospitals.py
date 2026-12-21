"""Hospital discovery and comparison API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.exceptions import InvalidParametersError
from app.repositories.base import FacilityRepository
from app.repositories.provider import get_facility_repository
from app.routers.responses import envelope_json_response
from app.schemas.common import ApiResponse, ErrorResponse
from app.schemas.compare import CompareRequest, CompareResponseData
from app.schemas.facility import HospitalCategory, HospitalWithDoctors
from app.services import hospital_service

router = APIRouter(prefix="/api/hospitals", tags=["Hospitals"])


@router.get(
    "",
    response_model=ApiResponse[list[HospitalWithDoctors]],
    response_model_exclude_unset=True,
    responses={
        422: {"model": ErrorResponse, "description": "Invalid filter, coordinate, or pagination parameters."},
    },
    summary="List hospitals with nested doctors",
    description=(
        "Returns hospitals matching optional filters along with nested matching doctors. "
        "Approximate straight-line (Haversine) distance_km is included ONLY when both "
        "valid lat and lng are supplied; missing location never defaults to a city."
    ),
)
def list_hospitals(
    specialty: str | None = Query(
        default=None,
        min_length=1,
        max_length=100,
        description="Filter by medical specialty (matches hospital or doctor specialties).",
    ),
    category: HospitalCategory | None = Query(
        default=None,
        description="Filter by hospital ownership category: govt, trust, private, or corporate.",
    ),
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
    max_distance_km: float | None = Query(
        default=None,
        gt=0,
        le=1000,
        description=(
            "Maximum approximate straight-line (Haversine) distance in km. "
            "Requires both lat and lng."
        ),
    ),
    emergency: bool | None = Query(
        default=None,
        description="Filter by reported emergency_available flag (unknown/null records excluded).",
    ),
    abdm_enabled: bool | None = Query(
        default=None,
        description=(
            "Filter by stored abdm_enabled facility flag. Does not prove live "
            "record-sharing integration unless verified."
        ),
    ),
    max_fee_inr: float | None = Query(
        default=None,
        ge=0,
        le=50000,
        description="Optional max doctor consultation fee in INR (matches hospitals with at least one doctor <= fee).",
    ),
    facility: str | None = Query(
        default=None,
        min_length=1,
        max_length=80,
        description="Optional facility/service keyword (e.g., ICU, MRI, Dialysis, Blood Bank).",
    ),
    cashless_scheme: str | None = Query(
        default=None,
        min_length=1,
        max_length=80,
        description="Optional cashless scheme filter (e.g., PM-JAY, CGHS, BHEL, LIC).",
    ),
    available_day: str | None = Query(
        default=None,
        min_length=2,
        max_length=20,
        description="Optional doctor availability day filter (e.g., Mon, Tue, Sat, Sun).",
    ),
    limit: int | None = Query(
        default=None,
        ge=1,
        le=100,
        description="Maximum number of results to return (bounded by MAX_PAGE_LIMIT, default 20).",
    ),
    offset: int = Query(
        default=0,
        ge=0,
        description="Number of matching records to skip for pagination.",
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

    envelope = hospital_service.list_hospitals(
        repo,
        specialty=specialty,
        category=category,
        lat=lat,
        lng=lng,
        max_distance_km=max_distance_km,
        emergency=emergency,
        abdm_enabled=abdm_enabled,
        max_fee_inr=max_fee_inr,
        facility=facility,
        cashless_scheme=cashless_scheme,
        available_day=available_day,
        limit=effective_limit,
        offset=offset,
    )
    return envelope_json_response(envelope)


@router.post(
    "/compare",
    response_model=ApiResponse[CompareResponseData],
    response_model_exclude_unset=True,
    responses={
        404: {"model": ErrorResponse, "description": "One or more requested hospital IDs were not found."},
        422: {"model": ErrorResponse, "description": "Invalid hospital ID list or preference payload."},
    },
    summary="Compare 2 to 4 hospitals side by side",
    description=(
        "Compares 2 to 4 unique hospitals against optional preferences and returns "
        "side-by-side comparable fields plus a transparent explanation identifying the "
        "'best match for selected preferences' (never 'best hospital'). "
        "Unknown fields remain null and are never guessed."
    ),
)
def compare_hospitals(
    payload: CompareRequest,
    repo: FacilityRepository = Depends(get_facility_repository),
) -> JSONResponse:
    envelope = hospital_service.compare_hospitals(repo, payload)
    return envelope_json_response(envelope)


@router.get(
    "/doctors",
    summary="List doctors across facilities",
    description="Standalone doctor discovery with optional specialty, hospital, max fee, and availability-day filters.",
)
def list_doctors(
    specialty: str | None = Query(default=None, min_length=1, max_length=100),
    hospital_id: str | None = Query(default=None, min_length=1, max_length=100),
    max_fee_inr: float | None = Query(default=None, ge=0, le=50000),
    available_day: str | None = Query(default=None, min_length=2, max_length=20),
    repo: FacilityRepository = Depends(get_facility_repository),
) -> JSONResponse:
    return envelope_json_response(
        hospital_service.list_doctors(
            repo,
            specialty=specialty,
            hospital_id=hospital_id,
            max_fee_inr=max_fee_inr,
            available_day=available_day,
        )
    )


@router.get(
    "/{hospital_id}",
    response_model=ApiResponse[HospitalWithDoctors],
    response_model_exclude_unset=True,
    responses={
        404: {"model": ErrorResponse, "description": "Hospital not found."},
    },
    summary="Get hospital details and doctors",
    description="Returns detailed facility fields and associated doctors for a single hospital ID.",
)
def get_hospital(
    hospital_id: str,
    repo: FacilityRepository = Depends(get_facility_repository),
) -> JSONResponse:
    envelope = hospital_service.get_hospital_detail(repo, hospital_id)
    return envelope_json_response(envelope)
