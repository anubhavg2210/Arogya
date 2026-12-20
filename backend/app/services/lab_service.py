"""Business logic for nearby diagnostic labs and test-price discovery."""

from __future__ import annotations

from app.repositories.base import FacilityRepository
from app.schemas.common import ApiResponse
from app.schemas.facility import (
    DiagnosticLab,
    LabTestPrice,
    LabTestPriceWithSavings,
    LabWithTests,
)
from app.services.geo import haversine_distance_km, validate_location_params
from app.services.metadata import build_response_meta


def _enrich_test_with_savings(test: LabTestPrice) -> LabTestPriceWithSavings:
    """Compute savings only when BOTH lab_price_inr and avg_hospital_price_inr exist."""
    if test.lab_price_inr is not None and test.avg_hospital_price_inr is not None:
        savings_inr: float | None = round(
            test.avg_hospital_price_inr - test.lab_price_inr, 2
        )
        if test.avg_hospital_price_inr > 0:
            savings_percent: float | None = round(
                (savings_inr / test.avg_hospital_price_inr) * 100.0, 2
            )
        else:
            savings_percent = None
    else:
        savings_inr = None
        savings_percent = None

    return LabTestPriceWithSavings(
        **test.model_dump(),
        savings_inr=savings_inr,
        savings_percent=savings_percent,
    )


def _compute_distance(
    coords: tuple[float, float] | None,
    latitude: float | None,
    longitude: float | None,
) -> float | None:
    if coords is None or latitude is None or longitude is None:
        return None
    return haversine_distance_km(coords[0], coords[1], latitude, longitude)


def list_nearby_labs(
    repo: FacilityRepository,
    *,
    lat: float | None = None,
    lng: float | None = None,
    test_name: str | None = None,
    category: str | None = None,
    max_distance_km: float | None = None,
    home_collection: bool | None = None,
    nabl_accredited: bool | None = None,
    limit: int = 20,
    offset: int = 0,
) -> ApiResponse[list[LabWithTests]]:
    """Return diagnostic labs and matching test-price records with optional distance."""
    coords = validate_location_params(
        lat=lat, lng=lng, max_distance_km=max_distance_km
    )

    labs = repo.list_labs()
    all_tests = repo.list_lab_test_prices()

    tests_by_lab: dict[str, list[LabTestPrice]] = {}
    for test in all_tests:
        tests_by_lab.setdefault(test.lab_id, []).append(test)

    test_name_lower = (
        test_name.strip().lower() if test_name and test_name.strip() else None
    )
    category_lower = category.strip().lower() if category and category.strip() else None
    filtering_tests = test_name_lower is not None or category_lower is not None

    matched_entries: list[tuple[DiagnosticLab, list[LabTestPriceWithSavings], float | None]] = []

    for lab in labs:
        if home_collection is not None and lab.home_collection is not home_collection:
            continue
        if nabl_accredited is not None and lab.nabl_accredited is not nabl_accredited:
            continue

        distance_km = _compute_distance(coords, lab.latitude, lab.longitude)
        if max_distance_km is not None:
            if distance_km is None or distance_km > max_distance_km:
                continue

        lab_tests = tests_by_lab.get(lab.lab_id, [])
        filtered_tests: list[LabTestPrice] = []
        for test in lab_tests:
            if test_name_lower is not None and test_name_lower not in test.test_name.lower():
                continue
            if category_lower is not None and test.category.strip().lower() != category_lower:
                continue
            filtered_tests.append(test)

        if filtering_tests and not filtered_tests:
            continue

        enriched_tests = [_enrich_test_with_savings(t) for t in filtered_tests]
        matched_entries.append((lab, enriched_tests, distance_km))

    if coords is not None:
        matched_entries.sort(
            key=lambda entry: (
                entry[2] is None,
                entry[2] if entry[2] is not None else float("inf"),
                entry[0].lab_id,
            )
        )
    else:
        matched_entries.sort(key=lambda entry: entry[0].lab_id)

    total = len(matched_entries)
    page = matched_entries[offset : offset + limit]

    items: list[LabWithTests] = []
    provenance_records: list[DiagnosticLab | LabTestPriceWithSavings] = []
    for lab, tests, distance_km in page:
        data = lab.model_dump()
        data["tests"] = tests
        if distance_km is not None:
            data["distance_km"] = distance_km
        items.append(LabWithTests(**data))
        provenance_records.append(lab)
        provenance_records.extend(tests)

    meta = build_response_meta(
        provenance_records,
        count=len(items),
        total=total,
        limit=limit,
        offset=offset,
        include_distance_note=coords is not None,
    )
    return ApiResponse(data=items, meta=meta, error=None)
