"""Cost estimation service for Backend Module 2 (POST /api/cost/estimate)."""

from __future__ import annotations

import re

from app.exceptions import InvalidParametersError
from app.repositories.cost_coverage_base import CostCoverageRepository
from app.schemas.common import ApiResponse
from app.schemas.cost import (
    COST_DISCLAIMER,
    CostEstimateRequest,
    CostEstimateResponseData,
    CostItemizedBreakdown,
    MatchedCostContext,
    TreatmentCostRecord,
)
from app.services.metadata import build_response_meta


def _normalize(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", text.strip().lower())


_TREATMENT_TYPE_ALIASES: dict[str, set[str]] = {
    "opd": {"opd", "consultation", "outpatient"},
    "consultation": {"opd", "consultation", "outpatient"},
    "outpatient": {"opd", "consultation", "outpatient"},
    "surgery": {"surgery", "ipd", "inpatient", "hospitalization"},
    "ipd": {"ipd", "surgery", "inpatient", "hospitalization"},
    "inpatient": {"ipd", "surgery", "inpatient", "hospitalization"},
    "hospitalization": {"ipd", "surgery", "inpatient", "hospitalization"},
}


def _treatment_types_compatible(req_type_norm: str, rec_type_norm: str) -> bool:
    if req_type_norm == rec_type_norm:
        return True
    return rec_type_norm in _TREATMENT_TYPE_ALIASES.get(req_type_norm, set())


def _validate_cost_record(record: TreatmentCostRecord) -> None:
    """Validate non-negativity and low <= expected <= high without silent repair."""
    violations: list[str] = []

    amount_fields = (
        ("cost_min_inr", record.cost_min_inr),
        ("cost_expected_inr", record.cost_expected_inr),
        ("cost_max_inr", record.cost_max_inr),
        ("est_diagnostics_inr", record.est_diagnostics_inr),
        ("est_medicines_inr", record.est_medicines_inr),
        ("est_followup_inr", record.est_followup_inr),
    )

    for field_name, value in amount_fields:
        if value is not None and value < 0:
            violations.append(f"{field_name} ({value}) must be non-negative.")

    low = record.cost_min_inr
    expected = record.cost_expected_inr
    high = record.cost_max_inr

    if low is not None and expected is not None and low > expected:
        violations.append(
            f"cost_min_inr ({low}) must be <= cost_expected_inr ({expected})."
        )
    if expected is not None and high is not None and expected > high:
        violations.append(
            f"cost_expected_inr ({expected}) must be <= cost_max_inr ({high})."
        )
    if low is not None and high is not None and low > high:
        violations.append(
            f"cost_min_inr ({low}) must be <= cost_max_inr ({high})."
        )

    if violations:
        raise InvalidParametersError(
            code="invalid_cost_record",
            message=(
                f"Source cost record '{record.cost_id}' failed integrity validation "
                "and was not silently repaired."
            ),
            details={"cost_id": record.cost_id, "violations": violations},
        )


def _treatment_match_score(query_norm: str, record_norm: str) -> int:
    if not query_norm or not record_norm:
        return 0
    if query_norm == record_norm:
        return 2
    if len(query_norm) >= 3 and query_norm in record_norm:
        return 1
    return 0


def _score_candidate(
    record: TreatmentCostRecord,
    request: CostEstimateRequest,
    treatment_score: int,
) -> tuple[int, list[str], list[str], bool]:
    """Return (match_rank, matched_fields, unmatched_requested_fields, exact_hospital)."""
    rank = treatment_score * 10
    matched: list[str] = ["treatment_name"]
    unmatched: list[str] = []
    exact_hospital = False

    if request.hospital_id is not None:
        if record.hospital_id is not None and _normalize(record.hospital_id) == _normalize(request.hospital_id):
            rank += 100
            matched.append("hospital_id")
            exact_hospital = True
        else:
            unmatched.append("hospital_id")

    field_checks = (
        ("treatment_type", request.treatment_type, record.treatment_type, 20),
        ("specialty", request.specialty, record.specialty, 12),
        ("hospital_category", request.hospital_category, record.hospital_category, 10),
        ("city_tier", request.city_tier, record.city_tier, 8),
        ("room_category", request.room_category, record.room_category, 6),
    )

    for field_name, req_val, rec_val, points in field_checks:
        if req_val is None:
            continue
        req_norm = _normalize(req_val)
        rec_norm = _normalize(rec_val) if rec_val is not None else ""
        if rec_val is not None and req_norm == rec_norm:
            rank += points
            matched.append(field_name)
        elif (
            field_name == "treatment_type"
            and rec_val is not None
            and _treatment_types_compatible(req_norm, rec_norm)
        ):
            rank += max(points - 5, 1)
            matched.append(field_name)
        else:
            unmatched.append(field_name)

    # Slightly prefer benchmark records with null hospital_id when no hospital_id was requested
    if request.hospital_id is None and record.hospital_id is None:
        rank += 2

    return rank, matched, unmatched, exact_hospital


def estimate_cost(
    repo: CostCoverageRepository,
    request: CostEstimateRequest,
) -> ApiResponse[CostEstimateResponseData]:
    """Match available cost records conservatively and compute itemized INR estimate."""
    all_records = repo.list_cost_records()
    query_norm = _normalize(request.treatment_name)
    req_type_norm = _normalize(request.treatment_type)

    candidates: list[tuple[int, str, TreatmentCostRecord, list[str], list[str], bool]] = []

    for record in all_records:
        t_score = _treatment_match_score(query_norm, _normalize(record.treatment_name))
        if t_score == 0:
            continue

        # Do not substitute an incompatible treatment_type (e.g., IPD for OPD request),
        # while allowing documented aliases (opd <-> consultation, surgery <-> ipd).
        if req_type_norm and record.treatment_type is not None:
            if not _treatment_types_compatible(
                req_type_norm, _normalize(record.treatment_type)
            ):
                continue

        # Validate matched source rows strictly (never silently repair bad rows).
        _validate_cost_record(record)

        rank, matched_fields, unmatched_fields, exact_hospital = _score_candidate(
            record, request, t_score
        )
        candidates.append(
            (rank, record.cost_id, record, matched_fields, unmatched_fields, exact_hospital)
        )

    if not candidates:
        data = CostEstimateResponseData(
            estimate_status="no_estimate_available",
            matched_context=None,
            low_inr=None,
            expected_inr=None,
            high_inr=None,
            breakdown=None,
            confidence_level=None,
            confidence_basis=None,
            data_source=None,
            source="synthetic_demo",
            data_status="synthetic",
            last_verified=None,
            assumptions=[
                "No compatible treatment cost record was found; no price was fabricated "
                "or derived from PM-JAY/CGHS package rates."
            ],
            unknown_fields=[],
            message=(
                f"No matching cost estimate is available for treatment "
                f"'{request.treatment_name}'"
                + (
                    f" with treatment_type='{request.treatment_type}'."
                    if request.treatment_type
                    else "."
                )
            ),
            disclaimer=COST_DISCLAIMER,
        )
        meta = build_response_meta(
            [],
            extra_notes=[COST_DISCLAIMER],
        )
        return ApiResponse(data=data, meta=meta, error=None)

    # Sort deterministically: highest match rank, then lowest cost_id.
    candidates.sort(key=lambda item: (-item[0], item[1]))
    _, _, best, matched_fields, unmatched_fields, exact_hospital = candidates[0]

    # Ensure core base range values are present.
    if (
        best.cost_min_inr is None
        or best.cost_expected_inr is None
        or best.cost_max_inr is None
    ):
        raise InvalidParametersError(
            code="invalid_cost_record",
            message=(
                f"Source cost record '{best.cost_id}' is missing required base cost "
                "range values (cost_min_inr, cost_expected_inr, cost_max_inr)."
            ),
            details={"cost_id": best.cost_id},
        )

    unknown_fields: list[str] = []
    for field_name in (
        "hospital_id",
        "hospital_category",
        "city_tier",
        "specialty",
        "treatment_type",
        "room_category",
        "est_diagnostics_inr",
        "est_medicines_inr",
        "est_followup_inr",
    ):
        if getattr(best, field_name) is None:
            unknown_fields.append(field_name)

    known_addons = [
        v
        for v in (
            best.est_diagnostics_inr,
            best.est_medicines_inr,
            best.est_followup_inr,
        )
        if v is not None
    ]

    if request.include_addons:
        addons_total: float | None = (
            round(sum(known_addons), 2) if known_addons else None
        )
        addon_delta = addons_total if addons_total is not None else 0.0
    else:
        addons_total = 0.0
        addon_delta = 0.0

    low_total = round(best.cost_min_inr + addon_delta, 2)
    expected_total = round(best.cost_expected_inr + addon_delta, 2)
    high_total = round(best.cost_max_inr + addon_delta, 2)

    assumptions: list[str] = [
        "Values come directly from the matched stored record; no private/corporate "
        "prices were derived by multiplying PM-JAY/CGHS package rates."
    ]
    if exact_hospital:
        assumptions.append(
            f"Matched exact hospital-level record for hospital_id='{best.hospital_id}'."
        )
    else:
        assumptions.append(
            "Matched a compatible benchmark record (not a specific hospital quote)."
        )
    if unmatched_fields:
        assumptions.append(
            "Requested context field(s) did not have an exact match in the selected "
            f"record: {', '.join(unmatched_fields)}."
        )
    if request.include_addons:
        missing_addons = [
            name
            for name, val in (
                ("diagnostics", best.est_diagnostics_inr),
                ("medicines", best.est_medicines_inr),
                ("follow-up", best.est_followup_inr),
            )
            if val is None
        ]
        if missing_addons:
            assumptions.append(
                "Add-on cost(s) unknown and excluded from totals (not guessed): "
                f"{', '.join(missing_addons)}."
            )
    else:
        assumptions.append(
            "Diagnostics, medicines, and follow-up add-ons were excluded from total "
            "INR values because include_addons=false."
        )
    if best.data_status == "synthetic":
        assumptions.append(
            "This record is synthetic demo data and must not be treated as a real "
            "hospital quote or expected cash bill."
        )

    verified_text = (
        best.last_verified.isoformat() if best.last_verified is not None else "never"
    )
    confidence_basis = (
        f"Supplied confidence_level='{best.confidence_level}' based on "
        f"data_source='{best.data_source}', source='{best.source}', "
        f"data_status='{best.data_status}', last_verified={verified_text}. "
        "Qualitative label only; no numeric precision score is fabricated."
    )

    data = CostEstimateResponseData(
        estimate_status="estimate_available",
        matched_context=MatchedCostContext(
            cost_id=best.cost_id,
            match_type="exact_hospital" if exact_hospital else "compatible_benchmark",
            hospital_id=best.hospital_id,
            hospital_category=best.hospital_category,
            city_tier=best.city_tier,
            specialty=best.specialty,
            treatment_name=best.treatment_name,
            treatment_type=best.treatment_type,
            room_category=best.room_category,
            matched_fields=matched_fields,
            unmatched_requested_fields=unmatched_fields,
        ),
        low_inr=low_total,
        expected_inr=expected_total,
        high_inr=high_total,
        breakdown=CostItemizedBreakdown(
            base_treatment_min_inr=best.cost_min_inr,
            base_treatment_expected_inr=best.cost_expected_inr,
            base_treatment_max_inr=best.cost_max_inr,
            addons_included=request.include_addons,
            diagnostics_inr=best.est_diagnostics_inr,
            medicines_inr=best.est_medicines_inr,
            followup_inr=best.est_followup_inr,
            addons_total_inr=addons_total,
        ),
        confidence_level=best.confidence_level,
        confidence_basis=confidence_basis,
        data_source=best.data_source,
        source=best.source,
        data_status=best.data_status,
        last_verified=best.last_verified,
        assumptions=assumptions,
        unknown_fields=unknown_fields,
        message=None,
        disclaimer=COST_DISCLAIMER,
    )

    meta = build_response_meta(
        [best],
        extra_notes=[COST_DISCLAIMER],
    )
    return ApiResponse(data=data, meta=meta, error=None)
