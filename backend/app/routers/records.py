"""Prescription/lab/bill OCR scan API routes (Backend Module 3)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.repositories.base import FacilityRepository
from app.repositories.medicine_base import MedicineStoreRepository
from app.repositories.medicine_provider import get_medicine_store_repository
from app.repositories.provider import get_facility_repository
from app.routers.responses import envelope_json_response
from app.schemas.common import ApiResponse, ErrorResponse
from app.schemas.records import RecordType, ScanResponseData
from app.services import record_scan_service
from app.services.ocr_engine import OCREngine, get_ocr_engine
from app.services.rate_limiter import rate_limit_ocr

router = APIRouter(prefix="/api/records", tags=["Records OCR"])


@router.post(
    "/scan",
    dependencies=[Depends(rate_limit_ocr)],
    response_model=ApiResponse[ScanResponseData],
    response_model_exclude_unset=True,
    responses={
        413: {"model": ErrorResponse, "description": "Uploaded file exceeds MAX_UPLOAD_BYTES."},
        415: {"model": ErrorResponse, "description": "Unsupported image type (only JPG, JPEG, PNG)."},
        422: {"model": ErrorResponse, "description": "Empty upload or invalid record_type."},
        503: {
            "model": ErrorResponse,
            "description": "OCR dependency/model (RapidOCR) is unavailable.",
        },
    },
    summary="Scan prescription, lab report, or bill image with OCR",
    description=(
        "Accepts JPG, JPEG, or PNG images via multipart/form-data, runs the configured "
        "OCR engine (RapidOCR if installed), cleans up temporary files immediately, and "
        "returns unconfirmed medicine and diagnostic-test candidates for user review. "
        "Never returns a diagnosis or substitution recommendation. Returns HTTP 503 if "
        "the OCR engine/model is unavailable."
    ),
)
async def scan_record(
    file: UploadFile = File(
        ...,
        description="Image upload (JPG, JPEG, or PNG only).",
    ),
    record_type: RecordType | None = Form(
        default=None,
        description="Optional record type hint: prescription, lab_report, or bill.",
    ),
    settings: Settings = Depends(get_settings),
    ocr_engine: OCREngine = Depends(get_ocr_engine),
    med_repo: MedicineStoreRepository = Depends(get_medicine_store_repository),
    facility_repo: FacilityRepository = Depends(get_facility_repository),
) -> JSONResponse:
    envelope = await record_scan_service.scan_record(
        upload=file,
        record_type=record_type,
        max_upload_bytes=settings.max_upload_bytes,
        ocr_engine=ocr_engine,
        med_repo=med_repo,
        facility_repo=facility_repo,
    )
    return envelope_json_response(envelope)
