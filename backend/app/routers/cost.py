"""Cost estimation API routes (Backend Module 2)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.repositories.cost_coverage_base import CostCoverageRepository
from app.repositories.cost_coverage_provider import get_cost_coverage_repository
from app.routers.responses import envelope_json_response
from app.schemas.common import ApiResponse, ErrorResponse
from app.schemas.cost import CostEstimateRequest, CostEstimateResponseData
from app.services import cost_service

router = APIRouter(prefix="/api/cost", tags=["Cost Estimation"])


@router.post(
    "/estimate",
    response_model=ApiResponse[CostEstimateResponseData],
    response_model_exclude_unset=True,
    responses={
        422: {
            "model": ErrorResponse,
            "description": (
                "Invalid request payload or source cost record failed non-negativity / "
                "range (low <= expected <= high) validation."
            ),
        },
    },
    summary="Estimate indicative treatment cost range",
    description=(
        "Matches available treatment cost records conservatively (exact hospital_id "
        "preferred first, then compatible benchmark). Returns an itemized INR range "
        "and disclaimer, or 'no_estimate_available' when no compatible record exists. "
        "Never fabricates prices or derives private prices from PM-JAY/CGHS rates."
    ),
)
def estimate_cost(
    payload: CostEstimateRequest,
    repo: CostCoverageRepository = Depends(get_cost_coverage_repository),
) -> JSONResponse:
    envelope = cost_service.estimate_cost(repo, payload)
    return envelope_json_response(envelope)
