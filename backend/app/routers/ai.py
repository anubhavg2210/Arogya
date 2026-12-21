"""Additive AI/ML API routes (HackXCraft AI/ML Track).

Exposes standalone ``ai/`` modules under FastAPI using the standard
``{ data, meta, error }`` response envelope without altering Modules 1-5:
- ``GET  /api/ai/health``           — ML metrics, RapidOCR readiness, LLM/Vision config status
- ``POST /api/ai/cost/predict``     — Multi-target ML itemized cost estimate (gross pre-insurance)
- ``POST /api/ai/symptoms/route``   — Fuzzy EN/HI/Hinglish symptom router (remedies + red-flag priority)
- ``POST /api/ai/records/analyze``  — Local RapidOCR (+ opt-in Gemini/OpenRouter Vision) + savings + guard
- ``POST /api/ai/report/summarize`` — Deterministic marker flagger + EN/HI 3-bullet summary
- ``POST /api/ai/guard/check``      — Health myth / unsafe-remedy & bill overcharge checker
- ``POST /api/chat``                — Multilingual EN/HI chatbot orchestrator & 5-step journey planner
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.exceptions import AppError, InvalidParametersError
from app.routers.responses import envelope_json_response
from app.schemas.common import ApiResponse, DataSource, DataStatus, ResponseMeta
from app.services.geo import validate_location_params

# Ensure repo root is importable when uvicorn starts from backend/
_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from ai import chatbot, cost_predictor, ocr_pipeline, policy_calculator, report_guard, symptom_router
from ai.llm_client import LLMClient

router = APIRouter(tags=["AI/ML Navigator"])


def _build_llm_client(settings: Settings) -> LLMClient:
    return LLMClient(
        groq_api_key=settings.groq_api_key or "",
        groq_model=settings.groq_model,
        openrouter_api_key=settings.openrouter_api_key or "",
        openrouter_model=settings.openrouter_model,
        openrouter_vision_model=settings.openrouter_vision_model,
        gemini_api_key=settings.gemini_api_key or "",
        gemini_vision_model=settings.gemini_vision_model,
        text_provider_order=list(settings.llm_provider_order),
        vision_provider_order=list(settings.vision_provider_order),
    )


_RECORDS_PROVENANCE_NOTE = (
    "Mixed provenance: curated_public (unverified) Bhopal diagnostic lab, medicine, and "
    "Jan Aushadhi store directories combined with synthetic_demo lab prices, benchmarks, "
    "and reference ranges; envelope reports lowest-trust status (synthetic_demo / synthetic)."
)
_GUARD_BILL_PROVENANCE_NOTE = (
    "Mixed provenance: bill audit blends curated_public (unverified) Jan Aushadhi medicine "
    "records with synthetic_demo lab and treatment benchmarks; envelope reports lowest-trust "
    "status (synthetic_demo / synthetic)."
)
_CHAT_EMERGENCY_PROVENANCE_NOTE = (
    "Mixed provenance: curated_public (unverified) Bhopal hospital and ambulance directories "
    "paired with symptom routing rules (synthetic); envelope reports lowest-trust status "
    "(synthetic_demo / synthetic)."
)
_CHAT_STANDARD_PROVENANCE_NOTE = (
    "Mixed provenance: curated_public (unverified) Bhopal hospital directory combined with "
    "synthetic_demo ML cost estimates, demo insurance rules, and symptom routing rules; "
    "envelope reports lowest-trust status (synthetic_demo / synthetic)."
)


def _ai_meta(
    *,
    source: DataSource = "synthetic_demo",
    data_status: DataStatus = "synthetic",
    notes: list[str] | None = None,
    distance_method: str | None = None,
) -> ResponseMeta:
    return ResponseMeta(
        source=source,
        data_status=data_status,
        last_verified=None,
        distance_method=distance_method,
        notes=notes,
    )


class MLCostPredictRequest(BaseModel):
    city_tier: str | int | None = "tier_2"
    hospital_category: str | None = "private"
    specialty: str | None = "General Medicine"
    treatment_type: str | None = "consultation"
    room_category: str | None = "opd"
    stay_days: int | None = Field(default=None, ge=0, le=60)
    num_tests: int | None = Field(default=None, ge=0, le=12)
    include_addons: bool = True


class AISymptomRouteRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    lang: Literal["en", "hi"] | None = None


class ReportSummarizeRequest(BaseModel):
    ocr_text: str = Field(..., min_length=1, max_length=15000)
    lang: Literal["en", "hi"] = "en"


class BillLineItemInput(BaseModel):
    item_name: str = Field(..., min_length=1, max_length=200)
    billed_inr: float = Field(..., gt=0, le=1000000)


class GuardCheckRequest(BaseModel):
    text: str | None = Field(default=None, max_length=10000)
    lang: Literal["en", "hi"] = "en"
    line_items: list[BillLineItemInput] | None = None


class HospitalCompareRequest(BaseModel):
    specialty: str = "General Medicine"
    treatment_type: Literal["consultation", "opd", "ipd", "surgery", "day_care", "diagnostic"] = "surgery"
    room_category: Literal["opd", "general_ward", "semi_private", "private", "deluxe", "suite"] = "semi_private"
    plan_ids: list[str] = Field(default_factory=list, max_length=10)
    hospital_ids: list[str] | None = None
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    preference: Literal["lowest_net_cost", "lowest_gross_cost", "nearest", "best_facilities"] = "lowest_net_cost"
    include_addons: bool = True
    limit: int = Field(default=8, ge=1, le=20)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    member_id: str | None = None
    lang: Literal["en", "hi"] | None = None
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    preference: Literal["balanced", "lowest_cost", "nearest", "best_facilities", "insurance_friendly"] = "balanced"
    member_policies: list[str] | None = None


@router.get("/api/ai/health", summary="Check AI/ML model, OCR, and LLM/Vision readiness")
def ai_health(settings: Settings = Depends(get_settings)) -> JSONResponse:
    llm = _build_llm_client(settings)
    model_loaded = cost_predictor.is_model_available()
    metrics = cost_predictor.get_model_metrics()
    data: dict[str, Any] = {
        "status": "ok",
        "cost_model_loaded": model_loaded,
        "cost_model_metrics": metrics,
        "ocr": ocr_pipeline.rapidocr_status(),
        "llm_and_vision": llm.provider_status(),
    }
    return envelope_json_response(ApiResponse(data=data, meta=_ai_meta(), error=None))


@router.post("/api/ai/cost/predict", summary="Predict itemized gross treatment cost using ML")
def ai_cost_predict(payload: MLCostPredictRequest) -> JSONResponse:
    result = cost_predictor.predict_cost(
        city_tier=payload.city_tier,
        hospital_category=payload.hospital_category,
        specialty=payload.specialty,
        treatment_type=payload.treatment_type,
        room_category=payload.room_category,
        stay_days=payload.stay_days,
        num_tests=payload.num_tests,
        include_addons=payload.include_addons,
    )
    return envelope_json_response(
        ApiResponse(data=result, meta=_ai_meta(notes=[result["disclaimer"]]), error=None)
    )


@router.post("/api/ai/symptoms/route", summary="Fuzzy EN/HI/Hinglish symptom routing with safe remedies")
def ai_symptom_route(payload: AISymptomRouteRequest) -> JSONResponse:
    result = symptom_router.route_symptom(query=payload.message, preferred_lang=payload.lang)
    return envelope_json_response(
        ApiResponse(data=result, meta=_ai_meta(notes=[result["disclaimer"]]), error=None)
    )


@router.post("/api/ai/records/analyze", summary="Local RapidOCR + opt-in Gemini/OpenRouter Vision + savings + guard")
async def ai_records_analyze(
    file: UploadFile = File(...),
    record_type: Literal["prescription", "lab_report", "bill"] = Form("prescription"),
    member_id: str | None = Form(None),
    abha_address: str | None = Form(None),
    lang: Literal["en", "hi"] = Form("en"),
    lat: float | None = Form(None),
    lng: float | None = Form(None),
    allow_cloud_vision: bool = Form(False),
    settings: Settings = Depends(get_settings),
) -> JSONResponse:
    content = await file.read()
    if not content:
        raise InvalidParametersError(
            code="empty_upload",
            message="Uploaded file is empty.",
        )
    if len(content) > settings.max_upload_bytes:
        raise AppError(
            status_code=413,
            code="payload_too_large",
            message="Uploaded file exceeds MAX_UPLOAD_BYTES.",
            details={"max_upload_bytes": settings.max_upload_bytes},
        )
    coords = validate_location_params(lat=lat, lng=lng, max_distance_km=None)
    if coords is not None:
        c_lat, c_lng = coords
        if not (-90.0 <= c_lat <= 90.0 and -180.0 <= c_lng <= 180.0):
            raise InvalidParametersError(
                code="invalid_location_params",
                message="Coordinates out of bounds (lat must be -90..90, lng must be -180..180).",
                details={"lat": c_lat, "lng": c_lng},
            )
    has_location = coords is not None

    llm = _build_llm_client(settings) if allow_cloud_vision or record_type == "lab_report" else None
    try:
        result = ocr_pipeline.analyze_document(
            file_bytes=content,
            filename=file.filename or "document.png",
            record_type=record_type,
            member_id=member_id,
            abha_address=abha_address,
            lang=lang,
            lat=lat if has_location else None,
            lng=lng if has_location else None,
            allow_cloud_vision=allow_cloud_vision,
            llm_client=llm,
        )
    except ocr_pipeline.DocumentDecodeError as exc:
        raise AppError(
            status_code=415,
            code="unsupported_media_type",
            message=str(exc) or "Could not decode uploaded document.",
            details={"error_type": type(exc).__name__},
        ) from exc

    dist_method = "haversine_straight_line" if has_location else None
    return envelope_json_response(
        ApiResponse(
            data=result,
            meta=_ai_meta(
                source="synthetic_demo",
                data_status="synthetic",
                notes=[result["disclaimer"], _RECORDS_PROVENANCE_NOTE],
                distance_method=dist_method,
            ),
            error=None,
        )
    )


@router.post("/api/ai/report/summarize", summary="Summarize lab report markers in EN or HI")
def ai_report_summarize(
    payload: ReportSummarizeRequest,
    settings: Settings = Depends(get_settings),
) -> JSONResponse:
    llm = _build_llm_client(settings)
    result = report_guard.summarize_lab_report(
        ocr_text=payload.ocr_text,
        lang=payload.lang,
        llm_client=llm,
    )
    return envelope_json_response(
        ApiResponse(data=result, meta=_ai_meta(notes=[result["disclaimer"]]), error=None)
    )


@router.post("/api/ai/guard/check", summary="Check text for health myths or bill items for overcharges")
def ai_guard_check(payload: GuardCheckRequest) -> JSONResponse:
    myth = report_guard.detect_health_myths(payload.text or "", lang=payload.lang) if payload.text else None
    bill = (
        report_guard.audit_bill_items(
            ocr_text=payload.text if not payload.line_items else None,
            line_items=[item.model_dump() for item in payload.line_items] if payload.line_items else None,
        )
        if (payload.line_items or payload.text)
        else None
    )
    notes = [_GUARD_BILL_PROVENANCE_NOTE] if bill is not None else None
    return envelope_json_response(
        ApiResponse(
            data={"myth_check": myth, "bill_audit": bill},
            meta=_ai_meta(source="synthetic_demo", data_status="synthetic", notes=notes),
            error=None,
        )
    )


@router.post("/api/ai/compare", summary="Compare hospitals side-by-side: features vs gross cost vs post-policy net cost")
def ai_compare_hospitals(payload: HospitalCompareRequest) -> JSONResponse:
    result = policy_calculator.compare_hospitals_with_policies(
        specialty=payload.specialty,
        treatment_type=payload.treatment_type,
        room_category=payload.room_category,
        plan_ids=payload.plan_ids,
        hospital_ids=payload.hospital_ids,
        lat=payload.lat,
        lng=payload.lng,
        preference=payload.preference,
        include_addons=payload.include_addons,
        limit=payload.limit,
    )
    dist_method = "haversine_straight_line" if (payload.lat is not None and payload.lng is not None) else None
    return envelope_json_response(
        ApiResponse(
            data=result,
            meta=_ai_meta(
                source="synthetic_demo",
                data_status="synthetic",
                notes=[result["disclaimer"]],
                distance_method=dist_method,
            ),
            error=None,
        )
    )


@router.post("/api/chat", summary="Multilingual EN/HI healthcare navigation chatbot & journey planner")
def ai_chat(
    payload: ChatRequest,
    settings: Settings = Depends(get_settings),
) -> JSONResponse:
    llm = _build_llm_client(settings)
    result = chatbot.handle_chat(
        message=payload.message,
        member_id=payload.member_id,
        lang=payload.lang,
        lat=payload.lat,
        lng=payload.lng,
        preference=payload.preference,
        member_policies=payload.member_policies,
        llm_client=llm,
    )
    dist_method = "haversine_straight_line" if (payload.lat is not None and payload.lng is not None) else None
    prov_note = (
        _CHAT_EMERGENCY_PROVENANCE_NOTE
        if result.get("is_emergency")
        else _CHAT_STANDARD_PROVENANCE_NOTE
    )
    return envelope_json_response(
        ApiResponse(
            data=result,
            meta=_ai_meta(
                source="synthetic_demo",
                data_status="synthetic",
                notes=[result["disclaimer"], prov_note],
                distance_method=dist_method,
            ),
            error=None,
        )
    )
