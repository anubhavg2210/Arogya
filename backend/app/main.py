"""FastAPI application entrypoint for ArogyaNav Backend Module 1."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import Settings, get_settings
from app.exceptions import register_exception_handlers
from app.routers import (
    admin,
    ai,
    cost,
    coverage,
    emergency,
    family,
    health,
    hospitals,
    labs,
    medicines,
    plans,
    records,
    reminders,
    symptoms,
)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    cfg = settings or get_settings()

    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description=(
            "Backend Modules 1-4 for ArogyaNav: Facility Discovery, Cost Estimation "
            "& Coverage Rules, OCR Scanning / Medicine Matching / Jan Aushadhi Stores, "
            "and Google-authenticated Family Profiles, Healthcare Plans, and Reminders.\n\n"
            "**Important notices:**\n"
            "- Currently backed by clearly labeled **synthetic demo** / local in-memory "
            "repositories (`source='synthetic_demo'`, `data_status='synthetic'`). No external "
            "database, live provider feed, live stock check, ABDM API, or insurer API is connected.\n"
            "- Distances are approximate **straight-line Haversine** distances, "
            "not driving distances, and are included only when valid `lat` and `lng` "
            "are supplied.\n"
            "- Unknown prices and attributes remain `null` and are never guessed or "
            "derived from PM-JAY/CGHS package rates.\n"
            "- `abdm_enabled` is only a stored facility field unless externally "
            "verified; it does not prove live record-sharing integration.\n"
            "- ABHA is a health identity/record-sharing ID, NOT health insurance.\n"
            "- OCR output and medicine matches are unconfirmed candidates only. Confirm "
            "any medicine change with the prescribing doctor or pharmacist.\n"
            "- Module 4 endpoints require `Authorization: Bearer <Google ID token>` and "
            "return HTTP 503 if `GOOGLE_CLIENT_ID` is not configured. In-memory user data "
            "is local demo-only and blocked when `APP_ENV=production`."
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
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Content-Type", "Accept", "Authorization"],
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
    application.include_router(family.router)
    application.include_router(plans.router)
    application.include_router(reminders.router)
    application.include_router(admin.router)
    application.include_router(emergency.router)
    application.include_router(symptoms.router)
    application.include_router(ai.router)

    repo_root = Path(__file__).resolve().parents[2]
    data_dir = repo_root / "data"
    frontend_dir = repo_root / "frontend"
    if data_dir.is_dir():
        application.mount("/data", StaticFiles(directory=str(data_dir)), name="data")
    if frontend_dir.is_dir():
        application.mount(
            "/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend"
        )

    return application


app = create_app()
