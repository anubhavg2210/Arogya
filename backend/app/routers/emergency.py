"""Emergency contact directory routes (Backend Module 5)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.exceptions import InvalidParametersError
from app.repositories.base import FacilityRepository
from app.repositories.emergency_symptoms_base import EmergencySymptomRepository
from app.repositories.emergency_symptoms_provider import get_emergency_symptom_repository
from app.repositories.provider import get_facility_repository
from app.routers.responses import envelope_json_response
from app.schemas.common import ApiResponse, ErrorResponse
from app.schemas.emergency import AmbulanceResponseItem, BloodBankResponseItem
from app.schemas.facility import HospitalWithDoctors
from app.schemas.family_plans import BloodGroup
from app.services import emergency_service

router = APIRouter(prefix="/api/emergency", tags=["Emergency Directory"])


def _check_limit(limit: int | None, settings: Settings) -> int:
    effective = settings.default_page_limit if limit is None else limit
    if effective > settings.max_page_limit:
        raise InvalidParametersError(
            code="pagination_limit_exceeded",
            message=f"'limit' cannot exceed MAX_PAGE_LIMIT ({settings.max_page_limit}).",
            details={"limit": effective, "max_page_limit": settings.max_page_limit},
        )
    return effective


@router.get(
    "/ambulances",
    response_model=ApiResponse[list[AmbulanceResponseItem]],
    response_model_exclude_unset=True,
    responses={422: {"model": ErrorResponse}},
    summary="List ambulance contact directory (no live dispatch)",
)
def list_ambulances(
    lat: float | None = Query(default=None, ge=-90, le=90),
    lng: float | None = Query(default=None, ge=-180, le=180),
    limit: int | None = Query(default=None, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    repo: EmergencySymptomRepository = Depends(get_emergency_symptom_repository),
    settings: Settings = Depends(get_settings),
) -> JSONResponse:
    return envelope_json_response(
        emergency_service.list_ambulances(
            repo, lat=lat, lng=lng, limit=_check_limit(limit, settings), offset=offset
        )
    )


@router.get(
    "/hospitals",
    response_model=ApiResponse[list[HospitalWithDoctors]],
    response_model_exclude_unset=True,
    responses={422: {"model": ErrorResponse}},
    summary="List emergency hospitals (reuses Module 1 hospital records)",
)
def list_emergency_hospitals(
    lat: float | None = Query(default=None, ge=-90, le=90),
    lng: float | None = Query(default=None, ge=-180, le=180),
    limit: int | None = Query(default=None, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    facility_repo: FacilityRepository = Depends(get_facility_repository),
    settings: Settings = Depends(get_settings),
) -> JSONResponse:
    return envelope_json_response(
        emergency_service.list_emergency_hospitals(
            facility_repo,
            lat=lat,
            lng=lng,
            limit=_check_limit(limit, settings),
            offset=offset,
        )
    )


@router.get(
    "/blood-banks",
    response_model=ApiResponse[list[BloodBankResponseItem]],
    response_model_exclude_unset=True,
    responses={422: {"model": ErrorResponse}},
    summary="List blood bank directory with non-live stock snapshots",
    description=(
        "Filters optionally by blood_group (URL-encode '+' as '%2B', e.g., 'O%2B'). "
        "Stock counts are stored snapshots, NOT live inventory."
    ),
)
def list_blood_banks(
    lat: float | None = Query(default=None, ge=-90, le=90),
    lng: float | None = Query(default=None, ge=-180, le=180),
    blood_group: BloodGroup | None = Query(default=None),
    limit: int | None = Query(default=None, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    repo: EmergencySymptomRepository = Depends(get_emergency_symptom_repository),
    settings: Settings = Depends(get_settings),
) -> JSONResponse:
    return envelope_json_response(
        emergency_service.list_blood_banks(
            repo,
            lat=lat,
            lng=lng,
            blood_group=blood_group,
            limit=_check_limit(limit, settings),
            offset=offset,
        )
    )
