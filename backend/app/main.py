"""FastAPI application entrypoint for ArogyaNav Backend Module 1."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings
from app.exceptions import register_exception_handlers
from app.routers import cost, coverage, health, hospitals, labs, medicines, records


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    cfg = settings or get_settings()

    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description=(
            "Backend Modules 1-3 for ArogyaNav: Facility Discovery APIs, Cost Estimation "
            "and Deterministic Coverage Rule Lookup, and OCR Scanning / Medicine Matching "
            "/ Jan Aushadhi Store Discovery.\n\n"
            "**Important notices:**\n"
            "- Currently backed by clearly labeled **synthetic demo** repositories "
            "(`source='synthetic_demo'`, `data_status='synthetic'`). No external "
            "database, live provider feed, live stock check, or live insurer API is connected.\n"
            "- Distances are approximate **straight-line Haversine** distances, "
            "not driving distances, and are included only when valid `lat` and `lng` "
            "are supplied.\n"
            "- Unknown prices and attributes remain `null` and are never guessed or "
            "derived from PM-JAY/CGHS package rates.\n"
            "- `abdm_enabled` is only a stored facility field unless externally "
            "verified; it does not prove live record-sharing integration.\n"
            "- ABHA is a health identity/record-sharing ID, NOT health insurance.\n"
            "- OCR output and medicine matches are unconfirmed candidates only, not "
            "medical advice or substitution recommendations. Confirm any medicine change "
            "with the prescribing doctor or pharmacist."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    if cfg.cors_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=list(cfg.cors_origins),
            allow_credentials=cfg.cors_allow_credentials,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["Content-Type", "Accept"],
        )

    if settings is not None:
        application.dependency_overrides[get_settings] = lambda: cfg

    register_exception_handlers(application)

    application.include_router(health.router)
    application.include_router(hospitals.router)
    application.include_router(labs.router)
    application.include_router(cost.router)
    application.include_router(coverage.router)
    application.include_router(records.router)
    application.include_router(medicines.router)

    return application


app = create_app()
