"""Schemas for Backend Module 3: OCR scanning, medicine matching, and Jan Aushadhi stores."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import ProvenanceMixin

RecordType = Literal["prescription", "lab_report", "bill"]
MatchConfidence = Literal["exact", "close", "weak"]
MedicineMatchType = Literal["jan_aushadhi_code", "generic_salt", "common_brand"]

MEDICINE_CONFIRMATION_NOTICE = (
    "Confirm any medicine change with the prescribing doctor or pharmacist."
)

OCR_DISCLAIMER = (
    "OCR text extraction and catalog matching only, not medical advice, diagnosis, "
    "or a confirmed prescription. Do not start, stop, replace, or change any medicine "
    "based on this output. Confirm any medicine change with the prescribing doctor "
    "or pharmacist."
)

STORE_STOCK_NOTICE = (
    "Store listing and approximate straight-line proximity do NOT indicate live "
    "medicine stock or availability. Call the Kendra directly to confirm availability."
)


class Medicine(ProvenanceMixin):
    """Agreed medicine catalog resource fields."""

    med_id: str = Field(..., description="Unique medicine catalog identifier.")
    generic_salt: str = Field(..., description="Generic active salt and strength.")
    common_brands: list[str] = Field(
        default_factory=list, description="Commonly sold brand names."
    )
    dosage_form: str | None = Field(
        default=None, description="Dosage form (e.g., tablet, capsule, syrup)."
    )
    pack_size: str | None = Field(
        default=None, description="Standard pack size (e.g., '10 tablets')."
    )
    therapeutic_category: str | None = Field(
        default=None, description="Therapeutic category if known."
    )
    jan_aushadhi_price_inr: float | None = Field(
        default=None,
        ge=0,
        description="Reference Jan Aushadhi MRP in INR, or null when unknown.",
    )
    avg_retail_brand_price_inr: float | None = Field(
        default=None,
        ge=0,
        description="Reference average retail brand price in INR, or null when unknown.",
    )
    jan_aushadhi_code: str | None = Field(
        default=None, description="PMBJP / Jan Aushadhi product code if known."
    )


class MedicineSearchResult(Medicine):
    """Medicine search result with qualitative match assessment and nullable savings."""

    match_type: MedicineMatchType = Field(
        ..., description="Catalog field that matched the query."
    )
    match_confidence: MatchConfidence = Field(
        ...,
        description="Qualitative match confidence: exact, close, or weak.",
    )
    explanation: str = Field(
        ...,
        description=(
            "Human-readable explanation of why this record matched and what "
            "strength, formulation, or pack details require verification."
        ),
    )
    savings_inr: float | None = Field(
        default=None,
        description=(
            "avg_retail_brand_price_inr - jan_aushadhi_price_inr when both prices "
            "exist and are valid (>= 0); otherwise null."
        ),
    )
    savings_percent: float | None = Field(
        default=None,
        description=(
            "Percentage difference relative to avg_retail_brand_price_inr when both "
            "prices exist and avg_retail_brand_price_inr > 0; otherwise null."
        ),
    )
    stock_status: Literal["unknown_not_checked"] = Field(
        default="unknown_not_checked",
        description="Live store stock is not checked in this module.",
    )
    confirmation_notice: str = MEDICINE_CONFIRMATION_NOTICE


class JanAushadhiStore(ProvenanceMixin):
    """Agreed Jan Aushadhi Kendra store fields."""

    store_id: str = Field(..., description="Unique Jan Aushadhi store identifier.")
    kendra_name: str = Field(..., description="Display name of the Kendra.")
    address: str | None = Field(default=None, description="Street address if known.")
    latitude: float | None = Field(
        default=None, ge=-90, le=90, description="Latitude in decimal degrees if known."
    )
    longitude: float | None = Field(
        default=None,
        ge=-180,
        le=180,
        description="Longitude in decimal degrees if known.",
    )
    phone: str | None = Field(default=None, description="Contact phone number if known.")
    operating_hours: str | None = Field(
        default=None, description="Reported operating hours if known."
    )


class JanAushadhiStoreWithDistance(JanAushadhiStore):
    """Store record enriched with optional straight-line distance."""

    distance_km: float | None = Field(
        default=None,
        ge=0,
        description=(
            "Approximate straight-line (Haversine) distance in km. "
            "Omitted when coordinates are not supplied; not driving distance."
        ),
    )
    stock_status: Literal["unknown_not_checked"] = Field(
        default="unknown_not_checked",
        description="Store proximity does not imply live medicine availability.",
    )


class LabTestReference(ProvenanceMixin):
    """Module 1 lab test fields referenced by OCR test candidate extraction."""

    test_id: str
    lab_id: str
    test_name: str
    category: str
    lab_price_inr: float | None = None
    avg_hospital_price_inr: float | None = None
    fasting_required: bool | None = None


class ScannedMedicineCandidate(BaseModel):
    """Unconfirmed possible medicine candidate extracted from OCR text."""

    confirmed: Literal[False] = False
    review_status: Literal["unconfirmed_candidate"] = "unconfirmed_candidate"
    ocr_snippet: str = Field(
        ..., description="OCR text line/snippet that triggered this candidate match."
    )
    match_type: MedicineMatchType
    match_confidence: MatchConfidence
    explanation: str
    confirmation_notice: str = MEDICINE_CONFIRMATION_NOTICE
    medicine: MedicineSearchResult


class ScannedTestCandidate(BaseModel):
    """Unconfirmed possible diagnostic test candidate extracted from OCR text."""

    confirmed: Literal[False] = False
    review_status: Literal["unconfirmed_candidate"] = "unconfirmed_candidate"
    ocr_snippet: str = Field(
        ..., description="OCR text line/snippet that triggered this test match."
    )
    match_confidence: MatchConfidence
    explanation: str
    test_reference: LabTestReference


class ScanResponseData(BaseModel):
    """Response payload for POST /api/records/scan."""

    record_type: RecordType | None = None
    ocr_engine: str
    raw_text: str
    medicine_candidates: list[ScannedMedicineCandidate] = Field(default_factory=list)
    test_candidates: list[ScannedTestCandidate] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    disclaimer: str = OCR_DISCLAIMER
    confirmation_notice: str = MEDICINE_CONFIRMATION_NOTICE
    persisted: Literal[False] = Field(
        default=False,
        description="Uploaded document and OCR text are never persisted to disk/DB.",
    )


# ---------------------------------------------------------------------------
# Authenticated Medical Document Vault schemas
# ---------------------------------------------------------------------------


class StoredRecord(BaseModel):
    """Stored medical document metadata owned by an authenticated user's family member."""

    record_id: str
    member_id: str
    member_name: str | None = None
    record_type: RecordType
    title: str
    record_date: date | None = None
    original_filename: str | None = None
    mime_type: str | None = None
    file_size_bytes: int | None = None
    file_sha256: str | None = None
    has_file: bool = False
    summary: str | None = None
    ocr_raw_text: str | None = None
    extracted_medicines: list[dict[str, Any]] = Field(default_factory=list)
    extracted_tests: list[dict[str, Any]] = Field(default_factory=list)
    source_tag: str = "User Upload"
    notes: str | None = None
    uploaded_at: datetime


class UpdateRecordRequest(BaseModel):
    """Allowed metadata updates for PATCH /api/records/{record_id}."""

    model_config = ConfigDict(extra="forbid")

    member_id: str | None = Field(default=None, min_length=1, max_length=100)
    record_type: RecordType | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    record_date: date | None = None
    summary: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("member_id", "title")
    @classmethod
    def strip_non_empty(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank.")
        return cleaned

    @field_validator("summary", "notes")
    @classmethod
    def strip_optional_notes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class DeleteRecordData(BaseModel):
    """Response payload for DELETE /api/records/{record_id}."""

    deleted: bool = True
    record_id: str


class WipeRecordsData(BaseModel):
    """Response payload for DELETE /api/records (privacy consent wipe)."""

    deleted_count: int

