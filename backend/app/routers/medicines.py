"""Medicine search and Jan Aushadhi store discovery routes (Backend Module 3)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.exceptions import InvalidParametersError
from app.repositories.medicine_base import MedicineStoreRepository
from app.repositories.medicine_provider import get_medicine_store_repository
from app.routers.responses import envelope_json_response
from app.schemas.common import ApiResponse, ErrorResponse
from app.schemas.records import JanAushadhiStoreWithDistance, MedicineSearchResult
from app.services import medicine_service

router = APIRouter(prefix="/api/medicines", tags=["Medicines & Jan Aushadhi"])


@router.get(
    "/search",
    response_model=ApiResponse[list[MedicineSearchResult]],
    response_model_exclude_unset=True,
    responses={
        422: {"model": ErrorResponse, "description": "Invalid query or pagination parameters."},
    },
    summary="Search medicines by generic salt, brand, or Jan Aushadhi code",
    description=(
        "Performs safe catalog matching across generic_salt, common_brands, and "
        "jan_aushadhi_code with qualitative match confidence (exact, close, weak). "
        "Avoids unsafe unrelated/mid-word substring matches. Savings are computed ONLY "
        "when both prices exist. Does NOT check live stock or recommend substitution."
    ),
)
def search_medicines(
    q: str = Query(
        ...,
        min_length=1,
        max_length=150,
        description="Search query (generic salt, common brand name, or Jan Aushadhi code).",
        examples=["Paracetamol 500mg"],
    ),
    dosage_form: str | None = Query(
        default=None,
        min_length=1,
        max_length=50,
        description="Optional dosage form filter (e.g., tablet, capsule, syrup).",
    ),
    limit: int | None = Query(
        default=None,
        ge=1,
        le=100,
        description="Maximum number of matches to return (bounded by MAX_PAGE_LIMIT, default 20).",
    ),
    repo: MedicineStoreRepository = Depends(get_medicine_store_repository),
    settings: Settings = Depends(get_settings),
) -> JSONResponse:
    if not q.strip():
        raise InvalidParametersError(
            code="validation_error",
            message="Query parameter 'q' must not be empty.",
            details={"field": "q"},
        )
    effective_limit = settings.default_page_limit if limit is None else limit
    if effective_limit > settings.max_page_limit:
        raise InvalidParametersError(
            code="pagination_limit_exceeded",
            message=f"'limit' cannot exceed MAX_PAGE_LIMIT ({settings.max_page_limit}).",
            details={"limit": effective_limit, "max_page_limit": settings.max_page_limit},
        )
    envelope = medicine_service.search_medicines(
        repo,
        q=q,
        dosage_form=dosage_form,
        limit=effective_limit,
    )
    return envelope_json_response(envelope)


@router.get(
    "/jan-aushadhi/stores",
    response_model=ApiResponse[list[JanAushadhiStoreWithDistance]],
    response_model_exclude_unset=True,
    responses={
        422: {"model": ErrorResponse, "description": "Invalid coordinate or pagination parameters."},
    },
    summary="List Jan Aushadhi Kendra stores",
    description=(
        "Returns Jan Aushadhi store listings with approximate straight-line (Haversine) "
        "distance_km ONLY when both valid lat and lng are supplied. Does not inject a "
        "default city location and does NOT claim live medicine stock or availability."
    ),
)
def list_jan_aushadhi_stores(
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
        description="Maximum approximate straight-line distance in km. Requires lat and lng.",
    ),
    limit: int | None = Query(
        default=None,
        ge=1,
        le=100,
        description="Maximum number of stores to return (bounded by MAX_PAGE_LIMIT, default 20).",
    ),
    offset: int = Query(
        default=0,
        ge=0,
        description="Number of matching stores to skip for pagination.",
    ),
    repo: MedicineStoreRepository = Depends(get_medicine_store_repository),
    settings: Settings = Depends(get_settings),
) -> JSONResponse:
    effective_limit = settings.default_page_limit if limit is None else limit
    if effective_limit > settings.max_page_limit:
        raise InvalidParametersError(
            code="pagination_limit_exceeded",
            message=f"'limit' cannot exceed MAX_PAGE_LIMIT ({settings.max_page_limit}).",
            details={"limit": effective_limit, "max_page_limit": settings.max_page_limit},
        )
    envelope = medicine_service.list_jan_aushadhi_stores(
        repo,
        lat=lat,
        lng=lng,
        max_distance_km=max_distance_km,
        limit=effective_limit,
        offset=offset,
    )
    return envelope_json_response(envelope)
