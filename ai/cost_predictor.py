"""ML-backed itemized medical cost predictor wrapping ai/models/cost_model.joblib.

Predicts **gross pre-insurance hospital bill** decomposed into 4 exact
learned components:
    base_treatment_cost_inr + diagnostics_cost_inr + medicines_cost_inr + followup_cost_inr == expected_inr

Handles schema enum aliases across ``backend/app/schemas/cost.py``,
``hospitals.csv``, and ``symptom_routing.json`` without silent crashes.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = PROJECT_ROOT / "ai" / "models"
MODEL_PATH = MODELS_DIR / "cost_model.joblib"
METRICS_PATH = MODELS_DIR / "cost_model_metrics.json"

COST_DISCLAIMER = (
    "Indicative estimate based on synthetic training data anchored loosely to public "
    "Indian healthcare patterns (PM-JAY/CGHS style). Actual costs may vary. "
    "Gross pre-insurance estimate only; not medical advice."
)

CITY_TIER_ALIASES = {
    "1": "tier_1",
    "tier 1": "tier_1",
    "tier_1": "tier_1",
    "metro": "tier_1",
    "2": "tier_2",
    "tier 2": "tier_2",
    "tier_2": "tier_2",
    "bhopal": "tier_2",
    "indore": "tier_2",
    "3": "tier_3",
    "tier 3": "tier_3",
    "tier_3": "tier_3",
}

HOSP_CAT_ALIASES = {
    "govt": "govt",
    "government": "govt",
    "public": "govt",
    "trust": "trust",
    "charitable": "trust",
    "private": "private",
    "multispecialty": "private",
    "corporate": "corporate",
}

TREATMENT_TYPE_ALIASES = {
    "consultation": "consultation",
    "opd": "consultation",
    "outpatient": "consultation",
    "diagnostic": "diagnostic",
    "diagnostics": "diagnostic",
    "test": "diagnostic",
    "day_care": "day_care",
    "day care": "day_care",
    "procedure": "day_care",
    "ipd": "ipd",
    "inpatient": "ipd",
    "hospitalization": "ipd",
    "surgery": "surgery",
    "operation": "surgery",
}

ROOM_ALIASES = {
    "opd": "opd",
    "outpatient": "opd",
    "general": "general_ward",
    "general ward": "general_ward",
    "general_ward": "general_ward",
    "semi-private": "semi_private",
    "semi private": "semi_private",
    "semi_private": "semi_private",
    "private": "private",
    "deluxe": "private",
    "suite": "private",
    "icu": "icu",
}

SPECIALTY_ALIASES = {
    "general": "General Medicine",
    "general physician": "General Medicine",
    "internal medicine": "General Medicine",
    "dental": "Dentistry",
    "emergency": "Emergency Medicine",
    "burn unit": "General Surgery",
    "ortho": "Orthopedics",
    "cardiac": "Cardiology",
    "eye": "Ophthalmology",
    "skin": "Dermatology",
}


def _round10(val: float) -> float:
    return float(max(0, round(val / 10.0) * 10))


def is_model_available() -> bool:
    """Return True if the trained ML cost model exists and deserializes cleanly."""
    if not MODEL_PATH.is_file():
        return False
    try:
        _load_bundle()
        return True
    except Exception:
        return False


@lru_cache(maxsize=1)
def _load_bundle() -> dict[str, Any]:
    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"ML cost model not found at {MODEL_PATH}. Run: python ai/train_cost_model.py"
        )
    return joblib.load(MODEL_PATH)


@lru_cache(maxsize=1)
def get_model_metrics() -> dict[str, Any] | None:
    if not METRICS_PATH.exists():
        return None
    return json.loads(METRICS_PATH.read_text(encoding="utf-8"))


def _normalize_specialty(raw: str | None, known: list[str]) -> tuple[str, bool]:
    known_map = {s.lower(): s for s in known}
    if not raw or not raw.strip():
        return "General Medicine", True
    low = raw.strip().lower()
    if low in known_map:
        return known_map[low], False
    if low in SPECIALTY_ALIASES and SPECIALTY_ALIASES[low].lower() in known_map:
        return known_map[SPECIALTY_ALIASES[low].lower()], False
    for s_low, s_canon in known_map.items():
        if s_low in low or low in s_low:
            return s_canon, False
    return "General Medicine", True


def _tree_spread_bounds(pipeline: Any, X: pd.DataFrame, expected_total: float) -> tuple[float, float, float]:
    """Compute (low, high, cv) from individual forest trees when available."""
    pre = pipeline.named_steps["preprocessor"]
    reg = pipeline.named_steps["regressor"]
    if hasattr(reg, "estimators_") and len(reg.estimators_) >= 10:
        # RandomForestRegressor / ExtraTreesRegressor multi-output trees
        if hasattr(reg.estimators_[0], "predict"):
            X_t = pre.transform(X)
            first_out = reg.estimators_[0].predict(X_t)
            if first_out.ndim == 2 and first_out.shape[1] == 4:
                tree_totals = np.array(
                    [np.clip(est.predict(X_t), 0.0, None).sum(axis=1)[0] for est in reg.estimators_]
                )
                low = float(np.percentile(tree_totals, 15))
                high = float(np.percentile(tree_totals, 85))
                std = float(np.std(tree_totals))
                cv = std / max(expected_total, 1.0)
                return low, high, cv
    # Fallback calibrated ±15% band (e.g. HistGradientBoosting)
    return expected_total * 0.85, expected_total * 1.15, 0.15


def predict_cost(
    city_tier: str | int | None = "tier_2",
    hospital_category: str | None = "private",
    specialty: str | None = "General Medicine",
    treatment_type: str | None = "consultation",
    room_category: str | None = "opd",
    stay_days: int | None = None,
    num_tests: int | None = None,
    include_addons: bool = True,
) -> dict[str, Any]:
    """Return itemized ML cost prediction dict with range, confidence & provenance."""
    bundle = _load_bundle()
    pipeline = bundle["pipeline"]
    known_specs: list[str] = bundle["known_specialties"]
    assumptions: list[str] = []

    tier_raw = str(city_tier).strip().lower() if city_tier is not None else "tier_2"
    tier_norm = CITY_TIER_ALIASES.get(tier_raw)
    if not tier_norm:
        tier_norm = "tier_2"
        assumptions.append(f"Defaulted unrecognized city_tier '{city_tier}' to 'tier_2' (Bhopal).")

    hosp_raw = (hospital_category or "private").strip().lower()
    hosp_norm = HOSP_CAT_ALIASES.get(hosp_raw)
    if not hosp_norm:
        hosp_norm = "private"
        assumptions.append(f"Defaulted unrecognized hospital_category '{hospital_category}' to 'private'.")

    spec_norm, spec_fallback = _normalize_specialty(specialty, known_specs)
    if spec_fallback:
        assumptions.append(f"Mapped specialty '{specialty}' to 'General Medicine' fallback.")

    ttype_raw = (treatment_type or "consultation").strip().lower()
    ttype_norm = TREATMENT_TYPE_ALIASES.get(ttype_raw)
    if not ttype_norm:
        ttype_norm = "consultation"
        assumptions.append(f"Defaulted unrecognized treatment_type '{treatment_type}' to 'consultation'.")

    default_room = "opd" if ttype_norm in {"consultation", "diagnostic", "day_care"} else "semi_private"
    room_raw = (room_category or default_room).strip().lower()
    room_norm = ROOM_ALIASES.get(room_raw, default_room)
    if ttype_norm in {"consultation", "diagnostic"} and room_norm != "opd":
        room_norm = "opd"
        assumptions.append("Forced room_category='opd' for outpatient consultation/diagnostic.")

    if stay_days is None:
        stay_norm = 0 if room_norm == "opd" else (3 if ttype_norm == "ipd" else 4)
        if room_norm != "opd":
            assumptions.append(f"Assumed stay_days={stay_norm} (typical synthetic default).")
    else:
        stay_norm = max(0, int(stay_days))
        if room_norm == "opd" and stay_norm > 0:
            stay_norm = 0
            assumptions.append("Forced stay_days=0 for OPD visit.")
        elif room_norm != "opd" and stay_norm == 0:
            stay_norm = 1
            assumptions.append("Adjusted stay_days=1 minimum for inpatient room.")

    if num_tests is None:
        tests_norm = {"consultation": 1, "diagnostic": 3, "day_care": 1, "ipd": 3, "surgery": 4}[ttype_norm]
        assumptions.append(f"Assumed num_tests={tests_norm}.")
    else:
        tests_norm = max(0, min(12, int(num_tests)))
        if ttype_norm == "diagnostic" and tests_norm == 0:
            tests_norm = 1
            assumptions.append("Adjusted num_tests=1 minimum for diagnostic visit.")

    X = pd.DataFrame(
        [
            {
                "city_tier": tier_norm,
                "hospital_category": hosp_norm,
                "specialty": spec_norm,
                "treatment_type": ttype_norm,
                "room_category": room_norm,
                "stay_days": stay_norm,
                "num_tests": tests_norm,
            }
        ]
    )

    raw_pred = np.clip(pipeline.predict(X)[0], 0.0, None)
    base_c = _round10(float(raw_pred[0]))
    diag_c = _round10(float(raw_pred[1])) if tests_norm > 0 else 0.0
    med_c = _round10(float(raw_pred[2]))
    fup_c = _round10(float(raw_pred[3]))
    if ttype_norm == "diagnostic":
        med_c = 0.0
        fup_c = 0.0

    gross_total = base_c + diag_c + med_c + fup_c
    addons_total = diag_c + med_c + fup_c
    expected_out = gross_total if include_addons else base_c

    tree_low, tree_high, cv = _tree_spread_bounds(pipeline, X, max(gross_total, 1.0))
    cal_rel = float(bundle.get("calibrated_rel_halfwidth") or 0.22)
    scale = (expected_out / gross_total) if gross_total > 0 else 1.0
    # Combine tree spread with conformal OOF residual quantile so empirical coverage stays honest
    half_cal = expected_out * cal_rel
    low_out = _round10(max(0.0, min(tree_low * scale, expected_out - half_cal)))
    high_out = _round10(max(tree_high * scale, expected_out + half_cal))
    if low_out == expected_out and expected_out > 0:
        low_out = _round10(expected_out * 0.85)
    if high_out == expected_out and expected_out > 0:
        high_out = _round10(expected_out * 1.15)

    # Confidence indicator based on tree spread & fallback usage
    conf_score = round(max(0.25, min(0.92, 1.0 - cv * 1.5 - (0.20 if spec_fallback else 0.0) - (0.05 if assumptions else 0.0))), 2)
    if spec_fallback or conf_score < 0.55:
        conf_level = "low"
    elif conf_score >= 0.75:
        conf_level = "high"
    else:
        conf_level = "medium"

    return {
        "estimate_status": "estimate_available",
        "model_name": bundle["model_name"],
        "normalized_inputs": {
            "city_tier": tier_norm,
            "hospital_category": hosp_norm,
            "specialty": spec_norm,
            "treatment_type": ttype_norm,
            "room_category": room_norm,
            "stay_days": stay_norm,
            "num_tests": tests_norm,
        },
        "low_inr": low_out,
        "expected_inr": expected_out,
        "high_inr": high_out,
        "breakdown": {
            "base_treatment_inr": base_c,
            "diagnostics_inr": diag_c if include_addons else None,
            "medicines_inr": med_c if include_addons else None,
            "followup_inr": fup_c if include_addons else None,
            "addons_included": include_addons,
            "addons_total_inr": addons_total if include_addons else 0.0,
            "gross_total_inr": gross_total,
        },
        "confidence_level": conf_level,
        "confidence_score": conf_score,
        "confidence_basis": (
            f"Conformal 5-fold OOF residual quantile (±{cal_rel*100:.0f}%) combined with ensemble "
            "tree variance across synthetic training data; lowered on fallback or defaults."
        ),
        "specialty_fallback_used": spec_fallback,
        "assumptions": assumptions,
        "data_source": bundle["data_source"],
        "source": "synthetic_demo",
        "data_status": "synthetic",
        "last_verified": None,
        "disclaimer": COST_DISCLAIMER,
    }
