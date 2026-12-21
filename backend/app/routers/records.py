"""Prescription/lab/bill OCR scan & Authenticated Medical Document Vault routes."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.repositories.base import FacilityRepository
from app.repositories.medicine_base import MedicineStoreRepository
from app.repositories.medicine_provider import get_medicine_store_repository
from app.repositories.provider import get_facility_repository
from app.repositories.records_base import HealthRecordRepository
from app.repositories.records_provider import get_health_record_repository
from app.repositories.user_data_base import UserDataRepository
from app.repositories.user_data_provider import get_user_data_repository
from app.routers.responses import envelope_json_response
from app.schemas.common import ApiResponse, ErrorResponse
from app.schemas.family_plans import UserProfile
from app.schemas.records import (
    DeleteRecordData,
    RecordType,
    ScanResponseData,
    StoredRecord,
    UpdateRecordRequest,
    WipeRecordsData,
)
from app.services import record_scan_service, record_vault_service
from app.services.auth import get_current_user
from app.services.ocr_engine import OCREngine, get_ocr_engine
from app.services.rate_limiter import rate_limit_ocr

router = APIRouter(prefix="/api/records", tags=["Records OCR & Document Vault"])

_AUTH_RESPONSES = {
    401: {"model": ErrorResponse, "description": "Missing, invalid, or expired Bearer token."},
    503: {"model": ErrorResponse, "description": "Auth or persistent record repository unavailable."},
}

_PRIVATE_DOC_HEADERS = {
    "Cache-Control": "no-store, no-cache, must-revalidate, private",
    "Pragma": "no-cache",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex, nofollow",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
}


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


@router.post(
    "",
    dependencies=[Depends(rate_limit_ocr)],
    response_model=ApiResponse[StoredRecord],
    response_model_exclude_unset=True,
    status_code=201,
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ErrorResponse, "description": "Owned family member not found."},
        413: {"model": ErrorResponse, "description": "Uploaded file exceeds MAX_UPLOAD_BYTES."},
        415: {"model": ErrorResponse, "description": "Unsupported or spoofed document format."},
        422: {"model": ErrorResponse, "description": "Validation or consent error."},
    },
    summary="Save a validated medical document to the authenticated family vault",
    description=(
        "Validates file signature, MIME type, structure, and size limit, verifies member "
        "ownership and privacy consent, and persists the record and document binary in "
        "PostgreSQL for authorized retrieval only."
    ),
)
async def create_stored_record(
    member_id: str = Form(..., min_length=1, max_length=100),
    record_type: RecordType = Form("prescription"),
    title: str | None = Form(default=None, max_length=200),
    record_date: date | None = Form(default=None),
    summary: str | None = Form(default=None, max_length=2000),
    ocr_raw_text: str | None = Form(default=None, max_length=12000),
    extracted_medicines_json: str | None = Form(default=None),
    extracted_tests_json: str | None = Form(default=None),
    source_tag: str | None = Form(default="User Upload", max_length=120),
    notes: str | None = Form(default=None, max_length=2000),
    file: UploadFile | None = File(default=None),
    user: UserProfile = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    user_repo: UserDataRepository = Depends(get_user_data_repository),
    record_repo: HealthRecordRepository = Depends(get_health_record_repository),
) -> JSONResponse:
    envelope = await record_vault_service.create_record(
        record_repo=record_repo,
        user_repo=user_repo,
        user=user,
        member_id=member_id,
        record_type=record_type,
        title=title,
        record_date=record_date,
        summary=summary,
        ocr_raw_text=ocr_raw_text,
        extracted_medicines_json=extracted_medicines_json,
        extracted_tests_json=extracted_tests_json,
        source_tag=source_tag,
        notes=notes,
        upload=file,
        max_upload_bytes=settings.max_upload_bytes,
    )
    return envelope_json_response(envelope, status_code=201)


@router.get(
    "",
    response_model=ApiResponse[list[StoredRecord]],
    response_model_exclude_unset=True,
    responses={**_AUTH_RESPONSES, 422: {"model": ErrorResponse}},
    summary="List, search, and filter stored medical records for owned family members",
)
def list_stored_records(
    member_id: str | None = Query(default=None, min_length=1, max_length=100),
    record_type: RecordType | None = Query(default=None),
    q: str | None = Query(default=None, max_length=150),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: UserProfile = Depends(get_current_user),
    user_repo: UserDataRepository = Depends(get_user_data_repository),
    record_repo: HealthRecordRepository = Depends(get_health_record_repository),
) -> JSONResponse:
    return envelope_json_response(
        record_vault_service.list_records(
            record_repo=record_repo,
            user_repo=user_repo,
            user=user,
            member_id=member_id,
            record_type=record_type,
            query=q,
            date_from=date_from,
            date_to=date_to,
            limit=limit,
            offset=offset,
        )
    )


@router.get(
    "/{record_id}",
    response_model=ApiResponse[StoredRecord],
    response_model_exclude_unset=True,
    responses={**_AUTH_RESPONSES, 404: {"model": ErrorResponse}},
    summary="Get metadata for a single stored medical record",
)
def get_stored_record(
    record_id: str,
    user: UserProfile = Depends(get_current_user),
    record_repo: HealthRecordRepository = Depends(get_health_record_repository),
) -> JSONResponse:
    return envelope_json_response(
        record_vault_service.get_record(
            record_repo=record_repo, user=user, record_id=record_id
        )
    )


@router.get(
    "/{record_id}/file",
    responses={**_AUTH_RESPONSES, 404: {"model": ErrorResponse}},
    summary="Download or preview an authorized medical document binary",
)
def get_stored_record_file(
    record_id: str,
    download: bool = Query(default=False),
    user: UserProfile = Depends(get_current_user),
    record_repo: HealthRecordRepository = Depends(get_health_record_repository),
) -> Response:
    file_bytes, mime_type, filename = record_vault_service.get_record_file(
        record_repo=record_repo, user=user, record_id=record_id
    )
    disp = "attachment" if download else "inline"
    headers = {
        **_PRIVATE_DOC_HEADERS,
        "Content-Disposition": f'{disp}; filename="{filename}"',
        "Content-Length": str(len(file_bytes)),
    }
    return Response(content=file_bytes, media_type=mime_type, headers=headers)


@router.patch(
    "/{record_id}",
    response_model=ApiResponse[StoredRecord],
    response_model_exclude_unset=True,
    responses={**_AUTH_RESPONSES, 404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Update record title, category, date, notes, or assigned family member",
)
def update_stored_record(
    record_id: str,
    payload: UpdateRecordRequest,
    user: UserProfile = Depends(get_current_user),
    user_repo: UserDataRepository = Depends(get_user_data_repository),
    record_repo: HealthRecordRepository = Depends(get_health_record_repository),
) -> JSONResponse:
    return envelope_json_response(
        record_vault_service.update_record(
            record_repo=record_repo,
            user_repo=user_repo,
            user=user,
            record_id=record_id,
            payload=payload,
        )
    )


@router.delete(
    "/{record_id}",
    response_model=ApiResponse[DeleteRecordData],
    response_model_exclude_unset=True,
    responses={**_AUTH_RESPONSES, 404: {"model": ErrorResponse}},
    summary="Delete a stored medical record and its binary file",
)
def delete_stored_record(
    record_id: str,
    user: UserProfile = Depends(get_current_user),
    record_repo: HealthRecordRepository = Depends(get_health_record_repository),
) -> JSONResponse:
    return envelope_json_response(
        record_vault_service.delete_record(
            record_repo=record_repo, user=user, record_id=record_id
        )
    )


@router.delete(
    "",
    response_model=ApiResponse[WipeRecordsData],
    response_model_exclude_unset=True,
    responses={**_AUTH_RESPONSES},
    summary="Wipe all stored medical records for the authenticated user",
)
def wipe_stored_records(
    user: UserProfile = Depends(get_current_user),
    record_repo: HealthRecordRepository = Depends(get_health_record_repository),
) -> JSONResponse:
    return envelope_json_response(
        record_vault_service.wipe_all_records(record_repo=record_repo, user=user)
    )
