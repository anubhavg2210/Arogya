"""Deterministic symptom routing API route (Backend Module 5)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.repositories.emergency_symptoms_base import EmergencySymptomRepository
from app.repositories.emergency_symptoms_provider import get_emergency_symptom_repository
from app.routers.responses import envelope_json_response
from app.schemas.common import ApiResponse, ErrorResponse
from app.schemas.symptoms import SymptomRouteRequest, SymptomRouteResponseData
from app.services import symptom_service

router = APIRouter(prefix="/api/symptoms", tags=["Symptom Routing"])


@router.post(
    "/route",
    response_model=ApiResponse[SymptomRouteResponseData],
    response_model_exclude_unset=True,
    responses={422: {"model": ErrorResponse}},
    summary="Route symptoms deterministically to specialty or red-flag notice",
    description=(
        "Uses deterministic keyword matching against curated symptom_routing.json. "
        "Does NOT diagnose, infer diseases, generate home remedies, or call an LLM."
    ),
)
def route_symptoms(
    payload: SymptomRouteRequest,
    repo: EmergencySymptomRepository = Depends(get_emergency_symptom_repository),
) -> JSONResponse:
    return envelope_json_response(symptom_service.route_symptoms(repo, payload))
