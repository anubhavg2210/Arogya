"""Business logic for hospital discovery, details, and transparent comparison."""

from __future__ import annotations

from app.exceptions import NotFoundError
from app.repositories.base import FacilityRepository
from app.schemas.common import ABDM_STATUS_NOTE, ApiResponse
from app.schemas.compare import (
    CompareRequest,
    CompareResponseData,
    ComparisonRow,
    FactorScore,
    HospitalComparisonItem,
    HospitalScoreBreakdown,
    PriorityLevel,
    RecommendationResult,
)
from app.schemas.facility import Doctor, Hospital, HospitalWithDoctors
from app.services.geo import haversine_distance_km, validate_location_params
from app.services.metadata import build_response_meta

_PRIORITY_WEIGHTS: dict[PriorityLevel, float] = {
    "low": 1.0,
    "medium": 2.0,
    "high": 3.0,
}

_SPECIALTY_WEIGHT = 2.0
_FACILITIES_WEIGHT = 2.0


def _matches_specialty(text: str, query_lower: str) -> bool:
    return query_lower in text.strip().lower()


def _hospital_matches_specialty(
    hospital: Hospital,
    doctors: list[Doctor],
    specialty_lower: str,
) -> tuple[bool, list[Doctor]]:
    matching_doctors = [
        d for d in doctors if _matches_specialty(d.specialty, specialty_lower)
    ]
    listed_in_hospital = any(
        _matches_specialty(s, specialty_lower) for s in hospital.specialties
    )
    return (listed_in_hospital or bool(matching_doctors)), matching_doctors


def _build_hospital_response_item(
    hospital: Hospital,
    doctors: list[Doctor],
    distance_km: float | None,
) -> HospitalWithDoctors:
    data = hospital.model_dump()
    data["doctors"] = doctors
    if distance_km is not None:
        data["distance_km"] = distance_km
    return HospitalWithDoctors(**data)


def _compute_distance(
    coords: tuple[float, float] | None,
    latitude: float | None,
    longitude: float | None,
) -> float | None:
    if coords is None or latitude is None or longitude is None:
        return None
    return haversine_distance_km(coords[0], coords[1], latitude, longitude)


def list_hospitals(
    repo: FacilityRepository,
    *,
    specialty: str | None = None,
    category: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    max_distance_km: float | None = None,
    emergency: bool | None = None,
    abdm_enabled: bool | None = None,
    max_fee_inr: float | None = None,
    facility: str | None = None,
    cashless_scheme: str | None = None,
    available_day: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> ApiResponse[list[HospitalWithDoctors]]:
    """List hospitals matching optional filters, with nested doctors."""
    coords = validate_location_params(
        lat=lat, lng=lng, max_distance_km=max_distance_km
    )

    hospitals = repo.list_hospitals()
    doctors_map = repo.list_doctors_for_hospitals([h.hospital_id for h in hospitals])

    specialty_lower = specialty.strip().lower() if specialty and specialty.strip() else None
    category_lower = category.strip().lower() if category and category.strip() else None
    facility_lower = facility.strip().lower() if facility and facility.strip() else None
    scheme_lower = cashless_scheme.strip().lower() if cashless_scheme and cashless_scheme.strip() else None
    day_prefix = available_day.strip().lower()[:3] if available_day and available_day.strip() else None

    matched_entries: list[tuple[Hospital, list[Doctor], float | None]] = []

    for hospital in hospitals:
        if category_lower is not None and hospital.category.strip().lower() != category_lower:
            continue
        if emergency is not None and hospital.emergency_available is not emergency:
            continue
        if abdm_enabled is not None and hospital.abdm_enabled is not abdm_enabled:
            continue
        if facility_lower is not None and not any(
            facility_lower in f.lower() for f in hospital.facilities
        ):
            continue
        if scheme_lower is not None and not any(
            scheme_lower in s.lower() for s in hospital.cashless_schemes
        ):
            continue

        all_doctors = doctors_map.get(hospital.hospital_id, [])
        if specialty_lower is not None:
            is_match, nested_doctors = _hospital_matches_specialty(
                hospital, all_doctors, specialty_lower
            )
            if not is_match:
                continue
        else:
            nested_doctors = all_doctors

        if max_fee_inr is not None:
            nested_doctors = [
                d for d in nested_doctors
                if d.consultation_fee_inr is not None and d.consultation_fee_inr <= max_fee_inr
            ]
            if not nested_doctors:
                continue

        if day_prefix is not None:
            nested_doctors = [
                d for d in nested_doctors
                if any(str(day).strip().lower().startswith(day_prefix) for day in d.availability_days)
            ]
            if not nested_doctors:
                continue

        distance_km = _compute_distance(coords, hospital.latitude, hospital.longitude)
        if max_distance_km is not None:
            if distance_km is None or distance_km > max_distance_km:
                continue

        matched_entries.append((hospital, nested_doctors, distance_km))

    if coords is not None:
        matched_entries.sort(
            key=lambda entry: (
                entry[2] is None,
                entry[2] if entry[2] is not None else float("inf"),
                entry[0].hospital_id,
            )
        )
    else:
        matched_entries.sort(key=lambda entry: entry[0].hospital_id)

    total = len(matched_entries)
    page = matched_entries[offset : offset + limit]

    items = [
        _build_hospital_response_item(hospital, nested_doctors, distance_km)
        for hospital, nested_doctors, distance_km in page
    ]

    provenance_records = [h for h, _, _ in page] + [
        d for _, docs, _ in page for d in docs
    ]
    meta = build_response_meta(
        provenance_records,
        count=len(items),
        total=total,
        limit=limit,
        offset=offset,
        include_distance_note=coords is not None,
        include_abdm_note=True,
    )
    return ApiResponse(data=items, meta=meta, error=None)


def list_doctors(
    repo: FacilityRepository,
    *,
    specialty: str | None = None,
    hospital_id: str | None = None,
    max_fee_inr: float | None = None,
    available_day: str | None = None,
) -> ApiResponse[list[dict]]:
    hospitals = repo.list_hospitals()
    hosp_by_id = {h.hospital_id: h for h in hospitals}
    if hospital_id:
        h_ids = [hospital_id] if hospital_id in hosp_by_id else []
    else:
        h_ids = list(hosp_by_id.keys())
    doctors_map = repo.list_doctors_for_hospitals(h_ids)
    spec_low = specialty.strip().lower() if specialty and specialty.strip() else None
    day_prefix = available_day.strip().lower()[:3] if available_day and available_day.strip() else None

    out: list[dict] = []
    prov: list = []
    for hid in h_ids:
        h = hosp_by_id[hid]
        for d in doctors_map.get(hid, []):
            if spec_low and spec_low not in d.specialty.lower():
                continue
            if max_fee_inr is not None and (d.consultation_fee_inr is None or d.consultation_fee_inr > max_fee_inr):
                continue
            if day_prefix and not any(str(day).strip().lower().startswith(day_prefix) for day in d.availability_days):
                continue
            row = d.model_dump()
            row["hospital_name"] = h.name
            row["hospital_category"] = h.category
            out.append(row)
            prov.append(d)
    meta = build_response_meta(prov, count=len(out), total=len(out))
    return ApiResponse(data=out, meta=meta, error=None)


def get_hospital_detail(
    repo: FacilityRepository,
    hospital_id: str,
) -> ApiResponse[HospitalWithDoctors]:
    """Return details and associated doctors for a single hospital."""
    hospital = repo.get_hospital_by_id(hospital_id)
    if hospital is None:
        raise NotFoundError(
            code="hospital_not_found",
            message=f"Hospital '{hospital_id}' was not found.",
            details={"hospital_id": hospital_id},
        )

    doctors = repo.list_doctors_for_hospital(hospital_id)
    item = _build_hospital_response_item(hospital, doctors, distance_km=None)

    meta = build_response_meta(
        [hospital, *doctors],
        count=1,
        include_abdm_note=True,
    )
    return ApiResponse(data=item, meta=meta, error=None)


def _detect_unknown_fields(
    hospital: Hospital,
    *,
    coords_provided: bool,
    distance_km: float | None,
    min_fee: float | None,
) -> list[str]:
    unknown: list[str] = []
    for field_name in (
        "address",
        "phone",
        "emergency_available",
        "abdm_enabled",
        "rating",
        "operating_hours",
    ):
        if getattr(hospital, field_name) is None:
            unknown.append(field_name)
    if coords_provided and distance_km is None:
        unknown.append("distance_km")
    if min_fee is None:
        unknown.append("consultation_fee_inr")
    return unknown


def _build_comparison_matrix(
    items: list[HospitalComparisonItem],
    *,
    coords_provided: bool,
    specialty_requested: bool,
    facilities_requested: bool,
) -> list[ComparisonRow]:
    rows: list[tuple[str, str]] = [
        ("category", "Category"),
        ("specialties", "Specialties"),
        ("facilities", "Facilities"),
        ("room_tiers", "Room Tiers"),
        ("emergency_available", "Emergency Available"),
        ("cashless_schemes", "Cashless Schemes"),
        ("abdm_enabled", "ABDM Flag (stored field)"),
        ("rating", "Rating (0-5)"),
        ("operating_hours", "Operating Hours"),
        ("doctor_count", "Doctor Count"),
        ("min_consultation_fee_inr", "Min Known Consultation Fee (INR)"),
        ("avg_consultation_fee_inr", "Avg Known Consultation Fee (INR)"),
    ]
    if coords_provided:
        rows.append(("distance_km", "Approx. Straight-Line Distance (km)"))
    if specialty_requested:
        rows.append(("specialty_match", "Matches Requested Specialty"))
    if facilities_requested:
        rows.append(("matched_facilities", "Matched Required Facilities"))
        rows.append(("missing_facilities", "Missing Required Facilities"))

    matrix: list[ComparisonRow] = []
    for field_name, label in rows:
        values = {
            item.hospital_id: getattr(item, field_name)
            for item in items
        }
        matrix.append(ComparisonRow(field=field_name, label=label, values=values))
    return matrix


def compare_hospitals(
    repo: FacilityRepository,
    request: CompareRequest,
) -> ApiResponse[CompareResponseData]:
    """Compare 2 to 4 hospitals side by side with a transparent explanation."""
    hospitals = repo.get_hospitals_by_ids(request.hospital_ids)
    found_map = {h.hospital_id: h for h in hospitals}
    missing_ids = [hid for hid in request.hospital_ids if hid not in found_map]
    if missing_ids:
        raise NotFoundError(
            code="hospital_not_found",
            message="One or more requested hospital IDs were not found.",
            details={"missing_hospital_ids": missing_ids},
        )

    ordered_hospitals = [found_map[hid] for hid in request.hospital_ids]
    doctors_map = repo.list_doctors_for_hospitals(request.hospital_ids)
    prefs = request.preferences

    coords = (
        (prefs.lat, prefs.lng)
        if prefs.lat is not None and prefs.lng is not None
        else None
    )
    specialty_lower = prefs.specialty.lower() if prefs.specialty else None
    required_facilities = prefs.required_facilities
    required_facilities_lower = [f.lower() for f in required_facilities]

    comparison_items: list[HospitalComparisonItem] = []
    provenance_records: list[Hospital | Doctor] = []

    for hospital in ordered_hospitals:
        doctors = doctors_map.get(hospital.hospital_id, [])
        provenance_records.append(hospital)
        provenance_records.extend(doctors)

        if specialty_lower is not None:
            specialty_match, matching_doctors = _hospital_matches_specialty(
                hospital, doctors, specialty_lower
            )
            fee_source_doctors = matching_doctors if specialty_match else []
        else:
            specialty_match = None
            fee_source_doctors = doctors

        known_fees = [
            d.consultation_fee_inr
            for d in fee_source_doctors
            if d.consultation_fee_inr is not None
        ]
        min_fee = min(known_fees) if known_fees else None
        avg_fee = round(sum(known_fees) / len(known_fees), 2) if known_fees else None

        distance_km = _compute_distance(coords, hospital.latitude, hospital.longitude)
        within_max: bool | None = None
        if prefs.max_distance_km is not None:
            within_max = (
                distance_km <= prefs.max_distance_km if distance_km is not None else None
            )

        hospital_facilities_lower = {f.strip().lower() for f in hospital.facilities}
        matched_facilities = [
            req
            for req, req_low in zip(required_facilities, required_facilities_lower)
            if req_low in hospital_facilities_lower
        ]
        missing_facilities = [
            req
            for req, req_low in zip(required_facilities, required_facilities_lower)
            if req_low not in hospital_facilities_lower
        ]

        unknown_fields = _detect_unknown_fields(
            hospital,
            coords_provided=coords is not None,
            distance_km=distance_km,
            min_fee=min_fee,
        )

        item_kwargs: dict[str, object] = {
            **hospital.model_dump(),
            "abdm_note": ABDM_STATUS_NOTE,
            "doctor_count": len(doctors),
            "min_consultation_fee_inr": min_fee,
            "avg_consultation_fee_inr": avg_fee,
            "within_max_distance": within_max,
            "specialty_match": specialty_match,
            "matched_facilities": matched_facilities,
            "missing_facilities": missing_facilities,
            "unknown_fields": unknown_fields,
        }
        if distance_km is not None:
            item_kwargs["distance_km"] = distance_km

        comparison_items.append(HospitalComparisonItem(**item_kwargs))

    # Determine ranges from KNOWN values only (never impute missing values)
    known_fees_all = [
        item.min_consultation_fee_inr
        for item in comparison_items
        if item.min_consultation_fee_inr is not None
    ]
    min_fee_global = min(known_fees_all) if known_fees_all else None
    max_fee_global = max(known_fees_all) if known_fees_all else None

    known_distances_all = [
        item.distance_km
        for item in comparison_items
        if item.distance_km is not None
        and (prefs.max_distance_km is None or item.distance_km <= prefs.max_distance_km)
    ]
    min_dist_global = min(known_distances_all) if known_distances_all else None
    max_dist_global = max(known_distances_all) if known_distances_all else None

    budget_weight = _PRIORITY_WEIGHTS[prefs.budget_priority]
    distance_weight = _PRIORITY_WEIGHTS[prefs.distance_priority]

    breakdowns: list[HospitalScoreBreakdown] = []

    # Shared denominator across all requested preference factors prevents missing data
    # from inflating a hospital's normalized score.
    requested_possible_points = 0.0
    if specialty_lower is not None:
        requested_possible_points += _SPECIALTY_WEIGHT
    if required_facilities:
        requested_possible_points += _FACILITIES_WEIGHT
    if known_fees_all:
        requested_possible_points += budget_weight
    if coords is not None and known_distances_all:
        requested_possible_points += distance_weight

    for item in comparison_items:
        factors: list[FactorScore] = []
        raw_points = 0.0

        # 1. Specialty match
        if specialty_lower is not None:
            if item.specialty_match:
                pts = _SPECIALTY_WEIGHT
                raw_points += pts
                reason = f"Lists requested specialty '{prefs.specialty}'."
            else:
                pts = 0.0
                reason = f"Does not list requested specialty '{prefs.specialty}'."
            factors.append(
                FactorScore(
                    factor="specialty_match",
                    status="scored",
                    points=round(pts, 2),
                    max_points=_SPECIALTY_WEIGHT,
                    weight=_SPECIALTY_WEIGHT,
                    reason=reason,
                )
            )
        else:
            factors.append(
                FactorScore(
                    factor="specialty_match",
                    status="not_requested",
                    points=0.0,
                    max_points=0.0,
                    weight=_SPECIALTY_WEIGHT,
                    reason="No specialty preference supplied.",
                )
            )

        # 2. Required facilities
        if required_facilities:
            ratio = len(item.matched_facilities) / len(required_facilities)
            pts = round(_FACILITIES_WEIGHT * ratio, 2)
            raw_points += pts
            if item.missing_facilities:
                missing_str = ", ".join(item.missing_facilities)
                reason = (
                    f"Matches {len(item.matched_facilities)}/{len(required_facilities)} "
                    f"required facilities (missing: {missing_str})."
                )
            else:
                reason = (
                    f"Matches all {len(required_facilities)} required facilities."
                )
            factors.append(
                FactorScore(
                    factor="required_facilities",
                    status="scored",
                    points=pts,
                    max_points=_FACILITIES_WEIGHT,
                    weight=_FACILITIES_WEIGHT,
                    reason=reason,
                )
            )
        else:
            factors.append(
                FactorScore(
                    factor="required_facilities",
                    status="not_requested",
                    points=0.0,
                    max_points=0.0,
                    weight=_FACILITIES_WEIGHT,
                    reason="No required facilities supplied.",
                )
            )

        # 3. Budget (known consultation fees only)
        if item.min_consultation_fee_inr is None:
            factors.append(
                FactorScore(
                    factor="budget",
                    status="skipped_unknown",
                    points=0.0,
                    max_points=budget_weight if known_fees_all else 0.0,
                    weight=budget_weight,
                    reason=(
                        "Consultation fee is unknown (null); not guessed or imputed, "
                        "so 0 points were assigned for this factor."
                    ),
                )
            )
        else:
            assert min_fee_global is not None and max_fee_global is not None
            if max_fee_global == min_fee_global:
                fee_norm = 1.0
            else:
                fee_norm = 1.0 - (item.min_consultation_fee_inr - min_fee_global) / (
                    max_fee_global - min_fee_global
                )
            pts = round(budget_weight * fee_norm, 2)
            raw_points += pts
            factors.append(
                FactorScore(
                    factor="budget",
                    status="scored",
                    points=pts,
                    max_points=budget_weight,
                    weight=budget_weight,
                    reason=(
                        f"Lowest known consultation fee is INR "
                        f"{item.min_consultation_fee_inr:.0f} "
                        f"(budget priority: {prefs.budget_priority})."
                    ),
                )
            )

        # 4. Distance (approximate straight-line Haversine distance)
        if coords is None:
            factors.append(
                FactorScore(
                    factor="distance",
                    status="not_requested",
                    points=0.0,
                    max_points=0.0,
                    weight=distance_weight,
                    reason="No user coordinates supplied; distance was not scored.",
                )
            )
        elif item.distance_km is None:
            factors.append(
                FactorScore(
                    factor="distance",
                    status="skipped_unknown",
                    points=0.0,
                    max_points=distance_weight if known_distances_all else 0.0,
                    weight=distance_weight,
                    reason=(
                        "Hospital coordinates are unknown; approximate distance could not "
                        "be calculated and was not guessed."
                    ),
                )
            )
        elif prefs.max_distance_km is not None and item.distance_km > prefs.max_distance_km:
            factors.append(
                FactorScore(
                    factor="distance",
                    status="scored",
                    points=0.0,
                    max_points=distance_weight,
                    weight=distance_weight,
                    reason=(
                        f"Approx. straight-line distance is {item.distance_km:.2f} km, "
                        f"which exceeds preferred max_distance_km "
                        f"({prefs.max_distance_km:.2f} km)."
                    ),
                )
            )
        else:
            assert min_dist_global is not None and max_dist_global is not None
            if max_dist_global == min_dist_global:
                dist_norm = 1.0
            else:
                dist_norm = 1.0 - (item.distance_km - min_dist_global) / (
                    max_dist_global - min_dist_global
                )
            pts = round(distance_weight * dist_norm, 2)
            raw_points += pts
            factors.append(
                FactorScore(
                    factor="distance",
                    status="scored",
                    points=pts,
                    max_points=distance_weight,
                    weight=distance_weight,
                    reason=(
                        f"Approx. straight-line Haversine distance is "
                        f"{item.distance_km:.2f} km "
                        f"(distance priority: {prefs.distance_priority})."
                    ),
                )
            )

        total_score = (
            round((raw_points / requested_possible_points) * 100.0, 1)
            if requested_possible_points > 0
            else 0.0
        )
        breakdowns.append(
            HospitalScoreBreakdown(
                hospital_id=item.hospital_id,
                name=item.name,
                total_score=total_score,
                raw_points=round(raw_points, 2),
                possible_points=round(requested_possible_points, 2),
                within_max_distance=item.within_max_distance,
                factors=factors,
            )
        )

    # Determine top match (never label it "best hospital")
    if requested_possible_points <= 0:
        top_hospital_id: str | None = None
        top_hospital_name: str | None = None
        tied_ids: list[str] = []
        explanation = (
            "No scorable preference data was available across the selected hospitals, "
            "so no best match for selected preferences could be computed. "
            "Unknown fields were kept unknown and not guessed."
        )
    else:
        max_score = max(b.total_score for b in breakdowns)
        top_candidates = [b for b in breakdowns if b.total_score == max_score]
        winner = top_candidates[0]
        top_hospital_id = winner.hospital_id
        top_hospital_name = winner.name
        tied_ids = [b.hospital_id for b in top_candidates] if len(top_candidates) > 1 else []

        key_reasons = [
            f"{f.factor}: {f.reason}"
            for f in winner.factors
            if f.status == "scored"
        ]
        unknown_summary_parts = [
            f"{item.hospital_id} ({', '.join(item.unknown_fields)})"
            for item in comparison_items
            if item.unknown_fields
        ]

        if tied_ids:
            explanation = (
                f"Tie for best match for selected preferences (score {max_score:.1f}/100): "
                f"{', '.join(tied_ids)}. "
                f"First listed option '{winner.name}' details — "
                + " ".join(key_reasons)
            )
        else:
            explanation = (
                f"'{winner.name}' ({winner.hospital_id}) is the best match for selected "
                f"preferences with a normalized score of {winner.total_score:.1f}/100 "
                f"({winner.raw_points:.2f}/{winner.possible_points:.2f} weighted points). "
                + " ".join(key_reasons)
            )

        if unknown_summary_parts:
            explanation += (
                " Unknown fields kept as null and not guessed: "
                + "; ".join(unknown_summary_parts)
                + "."
            )
        if coords is not None:
            explanation += (
                " Distances are approximate straight-line (Haversine) distances, "
                "not driving distances."
            )

    disclaimer = (
        "This result identifies the best match for selected preferences based solely on "
        "available stored fields and transparent weights. It is not medical advice or a "
        "clinical quality ranking. Unknown fields remain null and are never guessed. "
        "ABDM flags are stored facility fields unless externally verified and do not "
        "prove live record-sharing integration."
    )

    matrix = _build_comparison_matrix(
        comparison_items,
        coords_provided=coords is not None,
        specialty_requested=specialty_lower is not None,
        facilities_requested=bool(required_facilities),
    )

    data = CompareResponseData(
        hospitals=comparison_items,
        comparison_matrix=matrix,
        preferences_applied=prefs,
        recommendation=RecommendationResult(
            label="best match for selected preferences",
            hospital_id=top_hospital_id,
            hospital_name=top_hospital_name,
            tied_hospital_ids=tied_ids,
            explanation=explanation,
            disclaimer=disclaimer,
            score_breakdown=breakdowns,
        ),
    )

    meta = build_response_meta(
        provenance_records,
        count=len(comparison_items),
        include_distance_note=coords is not None,
        include_abdm_note=True,
    )
    return ApiResponse(data=data, meta=meta, error=None)
