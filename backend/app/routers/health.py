"""Health check endpoint for Module 1."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.routers.responses import envelope_json_response
from app.schemas.common import ApiResponse, HealthData, ResponseMeta

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=ApiResponse[HealthData],
    summary="Service health check",
    description="Returns basic liveness status and active repository backend metadata.",
)
def health_check(settings: Settings = Depends(get_settings)) -> JSONResponse:
    data = HealthData(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        module="module_1_facility_discovery",
        repository_backend=settings.repository_backend,
    )
    meta = ResponseMeta(
        source="synthetic_demo" if settings.repository_backend == "demo" else "provider_supplied",
        data_status="synthetic" if settings.repository_backend == "demo" else "unverified",
        last_verified=None,
        notes=(
            ["Running with synthetic demo repository; no external database is connected."]
            if settings.repository_backend == "demo"
            else None
        ),
    )
    return envelope_json_response(ApiResponse(data=data, meta=meta, error=None))
