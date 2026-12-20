"""Deterministic coverage rule lookup API routes (Backend Module 2)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.repositories.base import FacilityRepository
from app.repositories.cost_coverage_base import CostCoverageRepository
from app.repositories.cost_coverage_provider import get_cost_coverage_repository
from app.repositories.provider import get_facility_repository
from app.routers.responses import envelope_json_response
from app.schemas.common import ApiResponse, ErrorResponse
from app.schemas.coverage import CoverageCheckRequest, CoverageCheckResponseData
from app.services import coverage_service

router = APIRouter(prefix="/api/coverage", tags=["Coverage Rules"])


@router.post(
    "/check",
    response_model=ApiResponse[CoverageCheckResponseData],
    response_model_exclude_unset=True,
    responses={
        404: {"model": ErrorResponse, "description": "Plan or scheme rule not found."},
        422: {"model": ErrorResponse, "description": "Invalid coverage check payload."},
    },
    summary="Check deterministic coverage rule",
    description=(
        "Performs a deterministic demo rule lookup against insurance_rules records. "
        "Not an eligibility decision or claim guarantee. ABHA always returns "
        "'likely_not_covered' because it is a health identity ID, not insurance. "
        "PM-JAY does not cover OPD. Missing empanelment returns 'cannot_determine'."
    ),
)
def check_coverage(
    payload: CoverageCheckRequest,
    cost_coverage_repo: CostCoverageRepository = Depends(get_cost_coverage_repository),
    facility_repo: FacilityRepository = Depends(get_facility_repository),
) -> JSONResponse:
    envelope = coverage_service.check_coverage(
        cost_coverage_repo, facility_repo, payload
    )
    return envelope_json_response(envelope)
