"""Schemas for Backend Module 5: Emergency directory (ambulances & blood banks)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from app.schemas.common import ProvenanceMixin
from app.schemas.family_plans import BloodGroup

EMERGENCY_DISCLAIMER = (
    "This emergency directory is informational only and may be out of date. "
    "No live ambulance dispatch, booking, hospital bed availability, or live blood "
    "inventory is provided. For urgent danger, call the locally applicable official "
    "emergency number immediately."
)


class Ambulance(ProvenanceMixin):
    """Agreed ambulance directory record."""

    ambulance_id: str
    service_name: str
    driver_or_desk_name: str | None = None
    phone: str | None = None
    vehicle_type: str | None = None
    service_area: str | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    available_24x7: bool | None = None
    est_charge_per_km_inr: float | None = Field(default=None, ge=0)


class AmbulanceResponseItem(Ambulance):
    """Ambulance directory entry with optional straight-line distance and tel: link."""

    tel_link: str | None = Field(
        default=None,
        description="tel:-compatible link for user-initiated calling only; not dispatch.",
    )
    booking_supported: Literal[False] = False
    distance_km: float | None = Field(
        default=None,
        ge=0,
        description="Approximate straight-line (Haversine) distance; omitted without coords.",
    )


class BloodBank(ProvenanceMixin):
    """Agreed blood bank directory record."""

    blood_bank_id: str
    name: str
    address: str | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    phone: str | None = None
    is_govt: bool | None = None
    open_24x7: bool | None = None
    stock_by_blood_group: dict[BloodGroup, int | str | None] = Field(
        default_factory=dict,
        description=(
            "Stored units or status label by blood group (may be stale or synthetic; "
            "NOT live blood inventory)."
        ),
    )
    last_updated: datetime | None = Field(
        default=None,
        description="ISO timestamp when stock snapshot was recorded, or null if unknown.",
    )


class BloodBankResponseItem(BloodBank):
    """Blood bank entry with optional straight-line distance and tel: link."""

    tel_link: str | None = None
    live_inventory: Literal[False] = False
    distance_km: float | None = Field(
        default=None,
        ge=0,
        description="Approximate straight-line (Haversine) distance; omitted without coords.",
    )
