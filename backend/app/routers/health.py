"""Health check endpoint for Module 1."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.routers.responses import envelope_json_response
from app.schemas.common import ApiResponse, HealthData, ResponseMeta

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=ApiResponse[HealthData],
    summary="Service health check",
    description="Returns basic liveness status, active repository backend, and DB status.",
)
def health_check(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> JSONResponse:
    db_connected = getattr(request.app.state, "db_connected", None)
    data = HealthData(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        module="module_1_facility_discovery",
        repository_backend=settings.repository_backend,
        db_connected=db_connected,
    )
    notes: list[str] | None = None
    if settings.repository_backend == "demo":
        notes = ["Running with synthetic demo repository; no external database is connected."]
    elif db_connected is True:
        notes = ["PostgreSQL database connection verified on startup for Module 4 user data."]
    elif db_connected is False:
        notes = ["PostgreSQL database not connected on startup; check DATABASE_URL if using persistent Module 4 routes."]
    meta = ResponseMeta(
        source="synthetic_demo" if settings.repository_backend == "demo" else "provider_supplied",
        data_status="synthetic" if settings.repository_backend == "demo" else "unverified",
        last_verified=None,
        notes=notes,
    )
    return envelope_json_response(ApiResponse(data=data, meta=meta, error=None))
