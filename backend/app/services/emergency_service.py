"""Emergency directory service (ambulances, emergency hospitals, blood banks)."""

from __future__ import annotations

import re

from app.repositories.base import FacilityRepository
from app.repositories.emergency_symptoms_base import EmergencySymptomRepository
from app.schemas.common import ApiResponse
from app.schemas.emergency import (
    EMERGENCY_DISCLAIMER,
    Ambulance,
    AmbulanceResponseItem,
    BloodBank,
    BloodBankResponseItem,
)
from app.schemas.facility import HospitalWithDoctors
from app.schemas.family_plans import BloodGroup
from app.services import hospital_service
from app.services.geo import haversine_distance_km, validate_location_params
from app.services.metadata import build_response_meta


def _to_tel_link(phone: str | None) -> str | None:
    if not phone:
        return None
    sanitized = re.sub(r"[^+0-9]", "", phone)
    if not sanitized:
        return None
    return f"tel:{sanitized}"


def _blood_group_available(stock_value: int | str | None) -> bool:
    if stock_value is None:
        return False
    if isinstance(stock_value, int):
        return stock_value > 0
    norm = stock_value.strip().lower()
    return norm not in {"", "0", "out_of_stock", "unavailable", "none", "unknown"}


def list_ambulances(
    repo: EmergencySymptomRepository,
    *,
    lat: float | None = None,
    lng: float | None = None,
    limit: int = 20,
    offset: int = 0,
) -> ApiResponse[list[AmbulanceResponseItem]]:
    coords = validate_location_params(lat=lat, lng=lng, max_distance_km=None)
    ambulances = repo.list_ambulances()

    entries: list[tuple[Ambulance, float | None]] = []
    for amb in ambulances:
        if coords is not None and amb.latitude is not None and amb.longitude is not None:
            dist: float | None = haversine_distance_km(
                coords[0], coords[1], amb.latitude, amb.longitude
            )
        else:
            dist = None
        entries.append((amb, dist))

    if coords is not None:
        entries.sort(
            key=lambda e: (e[1] is None, e[1] if e[1] is not None else float("inf"), e[0].ambulance_id)
        )
    else:
        entries.sort(key=lambda e: e[0].ambulance_id)

    total = len(entries)
    page = entries[offset : offset + limit]

    items: list[AmbulanceResponseItem] = []
    for amb, dist in page:
        data = amb.model_dump()
        data["tel_link"] = _to_tel_link(amb.phone)
        data["booking_supported"] = False
        if dist is not None:
            data["distance_km"] = dist
        items.append(AmbulanceResponseItem(**data))

    extra_notes = [
        EMERGENCY_DISCLAIMER,
        "No live ambulance dispatch or booking is performed; phone/tel: links are for user-initiated calls only.",
    ]
    if not items:
        extra_notes.append("No ambulance contact records are available in the directory.")

    meta = build_response_meta(
        [a for a, _ in page],
        count=len(items),
        total=total,
        limit=limit,
        offset=offset,
        include_distance_note=coords is not None,
        extra_notes=extra_notes,
    )
    return ApiResponse(data=items, meta=meta, error=None)


def list_emergency_hospitals(
    facility_repo: FacilityRepository,
    *,
    lat: float | None = None,
    lng: float | None = None,
    limit: int = 20,
    offset: int = 0,
) -> ApiResponse[list[HospitalWithDoctors]]:
    envelope = hospital_service.list_hospitals(
        facility_repo,
        emergency=True,
        lat=lat,
        lng=lng,
        limit=limit,
        offset=offset,
    )
    notes = list(envelope.meta.notes or [])
    notes.append(EMERGENCY_DISCLAIMER)
    if not envelope.data:
        notes.append("No emergency hospital records are available for this query.")
    envelope.meta.notes = notes
    return envelope


def list_blood_banks(
    repo: EmergencySymptomRepository,
    *,
    lat: float | None = None,
    lng: float | None = None,
    blood_group: BloodGroup | None = None,
    limit: int = 20,
    offset: int = 0,
) -> ApiResponse[list[BloodBankResponseItem]]:
    coords = validate_location_params(lat=lat, lng=lng, max_distance_km=None)
    banks = repo.list_blood_banks()

    entries: list[tuple[BloodBank, float | None]] = []
    for bank in banks:
        if blood_group is not None:
            if not _blood_group_available(bank.stock_by_blood_group.get(blood_group)):
                continue
        if coords is not None and bank.latitude is not None and bank.longitude is not None:
            dist: float | None = haversine_distance_km(
                coords[0], coords[1], bank.latitude, bank.longitude
            )
        else:
            dist = None
        entries.append((bank, dist))

    if coords is not None:
        entries.sort(
            key=lambda e: (e[1] is None, e[1] if e[1] is not None else float("inf"), e[0].blood_bank_id)
        )
    else:
        entries.sort(key=lambda e: e[0].blood_bank_id)

    total = len(entries)
    page = entries[offset : offset + limit]

    items: list[BloodBankResponseItem] = []
    for bank, dist in page:
        data = bank.model_dump()
        data["tel_link"] = _to_tel_link(bank.phone)
        data["live_inventory"] = False
        if dist is not None:
            data["distance_km"] = dist
        items.append(BloodBankResponseItem(**data))

    extra_notes = [
        EMERGENCY_DISCLAIMER,
        "Blood stock counts are stored snapshots (synthetic/possibly stale), NOT live inventory. Confirm availability directly by calling the blood bank.",
    ]
    if not items:
        extra_notes.append(
            "No matching blood bank records are available for the requested filter."
        )

    meta = build_response_meta(
        [b for b, _ in page],
        count=len(items),
        total=total,
        limit=limit,
        offset=offset,
        include_distance_note=coords is not None,
        extra_notes=extra_notes,
    )
    return ApiResponse(data=items, meta=meta, error=None)
