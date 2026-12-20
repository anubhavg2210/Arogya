"""Clearly labeled SYNTHETIC DEMO emergency contacts (ambulances & blood banks).

WARNING:
- Placeholder contacts only (+91-0000-...); NOT real or live emergency services.
- Do NOT claim live dispatch, booking, or live blood inventory.
"""

from __future__ import annotations

from datetime import datetime, timezone

from app.schemas.emergency import Ambulance, BloodBank

DEMO_AMBULANCES: tuple[Ambulance, ...] = (
    Ambulance(
        ambulance_id="amb_demo_001",
        service_name="Demo City BLS Ambulance Service (Synthetic)",
        phone="+91-0000-300001",
        vehicle_type="BLS",
        service_area="Demo Central Sector A",
        latitude=22.7230,
        longitude=75.8820,
        available_24x7=True,
        est_charge_per_km_inr=18.0,
        source="synthetic_demo",
        data_status="synthetic",
        last_verified=None,
    ),
    Ambulance(
        ambulance_id="amb_demo_002",
        service_name="Demo ICU Cardiac Ambulance (Synthetic)",
        phone="+91-0000-300002",
        vehicle_type="ALS_ICU",
        service_area="Demo Heritage Sector B",
        latitude=22.7070,
        longitude=75.8490,
        available_24x7=True,
        est_charge_per_km_inr=35.0,
        source="synthetic_demo",
        data_status="synthetic",
        last_verified=None,
    ),
    Ambulance(
        ambulance_id="amb_demo_003",
        service_name="Demo North Zone Transport Van (Synthetic)",
        phone="+91-0000-300003",
        vehicle_type="Patient Transport",
        service_area="Demo North Sector C",
        latitude=22.7520,
        longitude=75.8920,
        available_24x7=False,
        est_charge_per_km_inr=None,  # Unknown on purpose
        source="synthetic_demo",
        data_status="synthetic",
        last_verified=None,
    ),
)

DEMO_BLOOD_BANKS: tuple[BloodBank, ...] = (
    BloodBank(
        blood_bank_id="bb_demo_001",
        name="Demo District Blood Center (Synthetic)",
        address="15 Demo Civic Plaza, Sector A (Synthetic Address)",
        latitude=22.7218,
        longitude=75.8795,
        phone="+91-0000-400001",
        is_govt=True,
        open_24x7=True,
        stock_by_blood_group={
            "A+": 12,
            "A-": 2,
            "B+": 18,
            "B-": 0,
            "AB+": 5,
            "AB-": 1,
            "O+": 22,
            "O-": 3,
        },
        last_updated=datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc),
        source="synthetic_demo",
        data_status="synthetic",
        last_verified=None,
    ),
    BloodBank(
        blood_bank_id="bb_demo_002",
        name="Demo Charitable Blood Bank (Synthetic)",
        address="48 Demo Hospital Road, Sector B (Synthetic Address)",
        latitude=22.7065,
        longitude=75.8475,
        phone="+91-0000-400002",
        is_govt=False,
        open_24x7=True,
        stock_by_blood_group={
            "A+": 6,
            "A-": 0,
            "B+": 9,
            "B-": 1,
            "AB+": None,  # Unknown on purpose
            "AB-": 0,
            "O+": 10,
            "O-": 0,
        },
        last_updated=datetime(2026, 11, 20, 14, 30, tzinfo=timezone.utc),
        source="synthetic_demo",
        data_status="synthetic",
        last_verified=None,
    ),
)
