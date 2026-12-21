"""Deterministic multi-policy out-of-pocket estimator & hospital feature comparator.

Applies 0, 1, or multiple insurance/scheme rules from ``data/insurance_rules.json``
to ML gross pre-insurance treatment estimates (``ai.cost_predictor.predict_cost``)
using a transparent coordination-of-benefits waterfall:
- Non-insurance entries always deduct ₹0 and carry an explicit disclaimer.
- Eligible government/employer schemes apply first (when hospital is listed as empaneled),
  followed by private insurance policies (secondary top-up / remaining balance).
- Every policy step records co-pay, annual limit, cashless-vs-reimbursement status,
  and room-tier upgrade warnings so ``total_covered_inr + net_expected_inr == gross_expected_inr``.
"""

from __future__ import annotations

import re
from typing import Any

from ai.cost_predictor import predict_cost
from ai.data_loader import haversine_km, hospital_matches_specialty, load_hospitals, load_insurance_rules

_OPD_TYPES = {"opd", "consultation", "outpatient"}
_IPD_TYPES = {"ipd", "hospitalization", "inpatient", "surgery", "day care"}

_ROOM_RANK: dict[str, int] = {
    "opd": 0,
    "general ward": 1,
    "general": 1,
    "entitlement based": 1,
    "semi private": 2,
    "private": 3,
    "deluxe": 4,
    "suite": 5,
    "icu": 6,
}

_ROOM_LABELS: dict[str, str] = {
    "opd": "OPD",
    "general ward": "General Ward",
    "general": "General Ward",
    "semi private": "Semi-Private",
    "private": "Private",
    "deluxe": "Deluxe",
    "suite": "Suite",
    "icu": "ICU",
}


def _format_room_label(room: str | None) -> str:
    norm = _norm(room)
    return _ROOM_LABELS.get(norm, norm.title()) if norm else ""


_PRIORITY_ORDER: dict[str, int] = {
    "government_scheme": 1,
    "employer_group": 2,
    "private_insurance": 3,
    "health_identity": 9,
}

OOP_DISCLAIMER = (
    "Indicative out-of-pocket estimate based on synthetic/demo policy rules and ML gross "
    "estimates — NOT a claim guarantee, pre-authorization, or official insurer quote. "
    "Actual payouts depend on active policy status, waiting periods, sub-limits, non-medical "
    "consumables, room-rent caps, and live hospital empanelment."
)


def _norm(text: str | None) -> str:
    return re.sub(r"[_-]+", " ", re.sub(r"\s+", " ", (text or "").strip().lower())).strip()


def _scheme_matches_hospital(rule: dict[str, Any], cashless_schemes: list[str] | None) -> bool:
    if not cashless_schemes:
        return False
    aliases = {_norm(a) for a in rule.get("scheme_aliases", []) if a}
    aliases.add(_norm(rule.get("plan_id")))
    aliases.add(_norm(rule.get("plan_name")))
    hosp_schemes = {_norm(s) for s in cashless_schemes if s}
    for alias in aliases:
        if not alias:
            continue
        for hs in hosp_schemes:
            if not hs:
                continue
            if alias == hs:
                return True
            if len(alias) >= 4 and len(hs) >= 4 and (
                re.search(rf"\b{re.escape(alias)}\b", hs)
                or re.search(rf"\b{re.escape(hs)}\b", alias)
            ):
                return True
    return False


def _infer_policy_ids_from_text(message: str) -> list[str]:
    low = (message or "").lower()
    found: list[str] = []
    checks = [
        ("pmjay_demo", r"\b(pm-?jay|pmjay|ayushman)\b|आयुष्मान"),
        ("cghs_demo", r"\bcghs\b"),
        ("bhel_demo", r"\bbhel\b"),
        ("lic_health_demo", r"\blic\b"),
        ("private_floater_demo", r"\b(policy\s*bazaar|policybazaar|floater|private\s+(?:health\s+)?(?:insurance|policy))\b"),
    ]
    for pid, pat in checks:
        if re.search(pat, low, re.I):
            found.append(pid)
    return found


def _compute_waterfall_net(
    amount: float,
    unique_ids: list[str],
    rules_by_id: dict[str, dict[str, Any]],
    *,
    is_opd: bool,
    is_ipd: bool,
    spec_norm: str,
    hospital_cashless_schemes: list[str] | None,
) -> float:
    remaining = max(0.0, float(amount))
    for pid in unique_ids:
        rule = rules_by_id[pid]
        if not rule.get("is_insurance", False):
            continue
        if is_opd and not rule.get("covers_opd", False):
            continue
        if is_ipd and not rule.get("covers_hospitalization", False):
            continue
        cats = {_norm(c) for c in rule.get("covered_categories", [])}
        cat_ok = (not spec_norm) or (spec_norm in cats) or (spec_norm == "general" and "general medicine" in cats)
        if not cat_ok:
            continue
        provider_type = rule.get("provider_type", "")
        empaneled = _scheme_matches_hospital(rule, hospital_cashless_schemes)
        if provider_type in {"government_scheme", "employer_group"} and not empaneled:
            continue
        if remaining <= 0:
            break
        copay_pct = float(rule.get("copay_percent") or 0.0)
        annual_limit = rule.get("annual_limit_inr")
        eligible_after_copay = max(0.0, remaining * (1.0 - copay_pct / 100.0))
        deduction = min(eligible_after_copay, float(annual_limit)) if (annual_limit is not None and float(annual_limit) > 0) else eligible_after_copay
        deduction_int = min(int(round(deduction)), int(round(remaining)))
        remaining = max(0.0, remaining - deduction_int)
    return remaining


def calculate_multi_policy_oop(
    *,
    gross_expected_inr: float,
    gross_low_inr: float,
    gross_high_inr: float,
    selected_plan_ids: list[str] | None,
    specialty: str | None,
    treatment_type: str = "opd",
    room_category: str = "opd",
    hospital_cashless_schemes: list[str] | None = None,
) -> dict[str, Any]:
    """Run coordination-of-benefits waterfall across 0, 1, or multiple policy IDs."""
    rules_by_id = {r["plan_id"]: r for r in load_insurance_rules()}
    unique_ids: list[str] = []
    for pid in selected_plan_ids or []:
        p = str(pid).strip()
        if p and p in rules_by_id and p not in unique_ids:
            unique_ids.append(p)

    # Sort eligible claim order: govt -> employer -> private -> identity
    unique_ids.sort(key=lambda pid: _PRIORITY_ORDER.get(rules_by_id[pid].get("provider_type", ""), 5))

    gross_exp = max(0.0, float(gross_expected_inr or 0.0))
    gross_lo = max(0.0, float(gross_low_inr or 0.0))
    gross_hi = max(0.0, float(gross_high_inr or 0.0))
    remaining = gross_exp

    tx_norm = _norm(treatment_type)
    spec_norm = _norm(specialty)
    room_norm = _norm(room_category)
    is_opd = tx_norm in _OPD_TYPES
    is_ipd = tx_norm in _IPD_TYPES
    req_room_rank = _ROOM_RANK.get(room_norm)

    applied: list[dict[str, Any]] = []
    room_warnings: list[str] = []

    for pid in unique_ids:
        rule = rules_by_id[pid]
        plan_name = rule.get("plan_name", pid)
        provider_type = rule.get("provider_type", "")
        annual_limit = rule.get("annual_limit_inr")
        copay_pct = float(rule.get("copay_percent") or 0.0)
        room_limit = rule.get("room_rent_limit")
        empaneled = _scheme_matches_hospital(rule, hospital_cashless_schemes)

        if not rule.get("is_insurance", False):
            applied.append(
                {
                    "plan_id": pid,
                    "plan_name": plan_name,
                    "is_insurance": False,
                    "status": "not_insurance",
                    "cashless_at_hospital": False,
                    "copay_percent": None,
                    "annual_limit_inr": None,
                    "deducted_inr": 0,
                    "copay_amount_inr": 0,
                    "remaining_after_inr": int(round(remaining)),
                    "room_warning": None,
                    "reason": f"{plan_name} is not an insurance policy (₹0 deduction).",
                }
            )
            continue

        # Coverage eligibility checks
        if is_opd and not rule.get("covers_opd", False):
            applied.append(
                {
                    "plan_id": pid,
                    "plan_name": plan_name,
                    "is_insurance": True,
                    "status": "not_covered",
                    "cashless_at_hospital": empaneled,
                    "copay_percent": copay_pct,
                    "annual_limit_inr": annual_limit,
                    "deducted_inr": 0,
                    "copay_amount_inr": 0,
                    "remaining_after_inr": int(round(remaining)),
                    "room_warning": None,
                    "reason": "Routine OPD/consultation is not covered under this demo rule (hospitalization/packages only).",
                }
            )
            continue

        if is_ipd and not rule.get("covers_hospitalization", False):
            applied.append(
                {
                    "plan_id": pid,
                    "plan_name": plan_name,
                    "is_insurance": True,
                    "status": "not_covered",
                    "cashless_at_hospital": empaneled,
                    "copay_percent": copay_pct,
                    "annual_limit_inr": annual_limit,
                    "deducted_inr": 0,
                    "copay_amount_inr": 0,
                    "remaining_after_inr": int(round(remaining)),
                    "room_warning": None,
                    "reason": "Inpatient/surgery is not covered under this demo rule.",
                }
            )
            continue

        cats = {_norm(c) for c in rule.get("covered_categories", [])}
        cat_ok = (not spec_norm) or (spec_norm in cats) or (spec_norm == "general" and "general medicine" in cats)
        if not cat_ok:
            applied.append(
                {
                    "plan_id": pid,
                    "plan_name": plan_name,
                    "is_insurance": True,
                    "status": "not_covered",
                    "cashless_at_hospital": empaneled,
                    "copay_percent": copay_pct,
                    "annual_limit_inr": annual_limit,
                    "deducted_inr": 0,
                    "copay_amount_inr": 0,
                    "remaining_after_inr": int(round(remaining)),
                    "room_warning": None,
                    "reason": f"Specialty '{specialty}' is not listed under covered categories.",
                }
            )
            continue

        # Government/employer schemes require hospital empanelment for cashless/scheme cover
        if provider_type in {"government_scheme", "employer_group"} and not empaneled:
            applied.append(
                {
                    "plan_id": pid,
                    "plan_name": plan_name,
                    "is_insurance": True,
                    "status": "not_empaneled",
                    "cashless_at_hospital": False,
                    "copay_percent": copay_pct,
                    "annual_limit_inr": annual_limit,
                    "deducted_inr": 0,
                    "copay_amount_inr": 0,
                    "remaining_after_inr": int(round(remaining)),
                    "room_warning": None,
                    "reason": "Hospital is not listed as empaneled for this scheme in demo records.",
                }
            )
            continue

        # Eligible policy — check room tier cap warning
        room_warn = None
        limit_rank = _ROOM_RANK.get(_norm(room_limit)) if room_limit else None
        if not is_opd and req_room_rank is not None and limit_rank is not None and req_room_rank > limit_rank:
            req_label = _format_room_label(room_category)
            lim_label = _format_room_label(room_limit)
            room_warn = f"Requested {req_label} room exceeds {lim_label} limit — room differential may apply."
            room_warnings.append(f"{plan_name}: {room_warn}")

        if remaining <= 0:
            applied.append(
                {
                    "plan_id": pid,
                    "plan_name": plan_name,
                    "is_insurance": True,
                    "status": "already_covered",
                    "cashless_at_hospital": empaneled,
                    "copay_percent": copay_pct,
                    "annual_limit_inr": annual_limit,
                    "deducted_inr": 0,
                    "copay_amount_inr": 0,
                    "remaining_after_inr": 0,
                    "room_warning": room_warn,
                    "reason": "Balance already ₹0 after primary policy deduction.",
                }
            )
            continue

        copay_amt = remaining * (copay_pct / 100.0)
        eligible_after_copay = max(0.0, remaining - copay_amt)
        if annual_limit is not None and float(annual_limit) > 0:
            deduction = min(eligible_after_copay, float(annual_limit))
        else:
            deduction = eligible_after_copay

        deduction_int = int(round(deduction))
        deduction_int = min(deduction_int, int(round(remaining)))
        remaining = max(0.0, remaining - deduction_int)
        copay_int = int(round(copay_amt))

        claim_mode = "Cashless (listed)" if empaneled else "Reimbursement / verify TPA network"
        if len([x for x in applied if x.get("deducted_inr", 0) > 0]) > 0:
            role = "Secondary top-up"
        else:
            role = "Primary policy"
        status = "applied_cashless" if empaneled else "applied_reimbursement"
        reason = (
            f"{role} · {claim_mode} · Deducts ₹{deduction_int:,}"
            + (f" ({copay_pct:g}% co-pay ≈ ₹{copay_int:,})" if copay_pct > 0 else " (0% co-pay)")
            + (f" · Annual cap ₹{int(annual_limit):,}" if annual_limit else " · Per entitlement")
        )
        applied.append(
            {
                "plan_id": pid,
                "plan_name": plan_name,
                "is_insurance": True,
                "status": status,
                "cashless_at_hospital": empaneled,
                "copay_percent": copay_pct,
                "annual_limit_inr": annual_limit,
                "deducted_inr": deduction_int,
                "copay_amount_inr": copay_int,
                "remaining_after_inr": int(round(remaining)),
                "room_warning": room_warn,
                "reason": reason,
            }
        )

    gross_exp_int = int(round(gross_exp))
    net_exp_int = int(round(remaining))
    covered_int = max(0, gross_exp_int - net_exp_int)
    net_low_int = int(
        round(
            _compute_waterfall_net(
                gross_lo,
                unique_ids,
                rules_by_id,
                is_opd=is_opd,
                is_ipd=is_ipd,
                spec_norm=spec_norm,
                hospital_cashless_schemes=hospital_cashless_schemes,
            )
        )
    )
    net_high_int = int(
        round(
            _compute_waterfall_net(
                gross_hi,
                unique_ids,
                rules_by_id,
                is_opd=is_opd,
                is_ipd=is_ipd,
                spec_norm=spec_norm,
                hospital_cashless_schemes=hospital_cashless_schemes,
            )
        )
    )

    return {
        "gross_low_inr": int(round(gross_lo)),
        "gross_expected_inr": gross_exp_int,
        "gross_high_inr": int(round(gross_hi)),
        "total_covered_inr": covered_int,
        "net_low_inr": net_low_int,
        "net_expected_inr": net_exp_int,
        "net_high_inr": net_high_int,
        "coverage_percent": round((covered_int / gross_exp_int) * 100.0, 1) if gross_exp_int > 0 else 0.0,
        "applied_policies": applied,
        "room_warnings": room_warnings,
    }


def compare_hospitals_with_policies(
    *,
    specialty: str = "General Medicine",
    treatment_type: str = "surgery",
    room_category: str = "semi_private",
    city_tier: str = "tier_2",
    stay_days: int | None = None,
    num_tests: int | None = None,
    plan_ids: list[str] | None = None,
    hospital_ids: list[str] | None = None,
    lat: float | None = None,
    lng: float | None = None,
    preference: str = "lowest_net_cost",
    include_addons: bool = True,
    limit: int = 8,
) -> dict[str, Any]:
    """Compare hospitals side-by-side: features vs gross cost vs post-policy net OOP."""
    all_hospitals = load_hospitals()
    spec_low = (specialty or "").strip().lower()
    specialty_fallback_used = False

    if hospital_ids:
        id_set = {str(h).strip() for h in hospital_ids if h}
        candidates = [h for h in all_hospitals if h["hospital_id"] in id_set]
    elif spec_low in {"emergency", "emergency medicine"}:
        candidates = [h for h in all_hospitals if h.get("emergency_available") is True]
        if not candidates:
            candidates = list(all_hospitals)
            specialty_fallback_used = True
    else:
        candidates = [
            h for h in all_hospitals
            if not specialty or hospital_matches_specialty(h, specialty)
        ]
        if not candidates:
            candidates = list(all_hospitals)
            specialty_fallback_used = True

    # Cache ML cost predictions per hospital category to stay ultra-fast (<5ms)
    cost_cache: dict[str, dict[str, Any]] = {}
    items: list[dict[str, Any]] = []

    tx_clean = (treatment_type or "consultation").strip().lower()
    room_clean = "opd" if tx_clean in _OPD_TYPES else (room_category or "semi_private")

    for h in candidates:
        cat = str(h.get("category") or "private").lower()
        if cat not in cost_cache:
            cost_cache[cat] = predict_cost(
                city_tier=city_tier or "tier_2",
                hospital_category=cat,
                specialty=specialty or "General Medicine",
                treatment_type=tx_clean,
                room_category=room_clean,
                stay_days=stay_days,
                num_tests=num_tests,
                include_addons=include_addons,
            )
        gross = cost_cache[cat]
        oop = calculate_multi_policy_oop(
            gross_expected_inr=gross["expected_inr"],
            gross_low_inr=gross["low_inr"],
            gross_high_inr=gross["high_inr"],
            selected_plan_ids=plan_ids,
            specialty=specialty,
            treatment_type=tx_clean,
            room_category=room_clean,
            hospital_cashless_schemes=h.get("cashless_schemes", []),
        )
        dist = (
            haversine_km(lat, lng, h["latitude"], h["longitude"])
            if (lat is not None and lng is not None and h.get("latitude") is not None and h.get("longitude") is not None)
            else None
        )
        maps_url = (
            f"https://www.google.com/maps/search/?api=1&query={h['latitude']},{h['longitude']}"
            if (h.get("latitude") is not None and h.get("longitude") is not None)
            else None
        )
        items.append(
            {
                "hospital_id": h["hospital_id"],
                "name": h["name"],
                "category": h["category"],
                "address": h.get("address"),
                "phone": h.get("phone"),
                "latitude": h.get("latitude"),
                "longitude": h.get("longitude"),
                "distance_km": dist,
                "rating": h.get("rating"),
                "operating_hours": h.get("operating_hours"),
                "emergency_available": h.get("emergency_available"),
                "abdm_enabled": h.get("abdm_enabled"),
                "specialties": h.get("specialties", []),
                "facilities": h.get("facilities", []),
                "room_tiers": h.get("room_tiers", []),
                "cashless_schemes": h.get("cashless_schemes", []),
                "features_count": len(h.get("facilities", [])) + (2 if h.get("emergency_available") else 0) + (1 if h.get("abdm_enabled") else 0),
                "breakdown": gross.get("breakdown"),
                "confidence_level": gross.get("confidence_level"),
                "confidence_score": gross.get("confidence_score"),
                "data_source": gross.get("data_source"),
                "data_status": gross.get("data_status"),
                **oop,
                "maps_url": maps_url,
                "app_link": f"/hospitals/{h['hospital_id']}",
            }
        )

    if preference == "nearest":
        items.sort(key=lambda x: (x["distance_km"] if x["distance_km"] is not None else 9999.0, x["net_expected_inr"]))
    elif preference == "best_facilities":
        items.sort(key=lambda x: (-x["features_count"], -(x["rating"] or 0.0), x["net_expected_inr"]))
    elif preference == "lowest_gross_cost":
        items.sort(key=lambda x: (x["gross_expected_inr"], x["distance_km"] if x["distance_km"] is not None else 9999.0))
    else:
        items.sort(key=lambda x: (x["net_expected_inr"], -x["features_count"], x["distance_km"] if x["distance_km"] is not None else 9999.0))

    items = items[:limit]
    rules_by_id = {r["plan_id"]: r["plan_name"] for r in load_insurance_rules()}
    selected_clean = [pid for pid in (plan_ids or []) if pid in rules_by_id]

    return {
        "specialty": specialty or "General Medicine",
        "specialty_fallback_used": specialty_fallback_used,
        "treatment_type": tx_clean,
        "room_category": room_clean,
        "city_tier": city_tier or "tier_2",
        "include_addons": include_addons,
        "selected_plan_ids": selected_clean,
        "selected_plan_names": [rules_by_id[p] for p in selected_clean],
        "comparison_count": len(items),
        "hospitals": items,
        "disclaimer": OOP_DISCLAIMER,
    }


def infer_policy_ids_from_text(message: str) -> list[str]:
    """Export helper for chatbot policy auto-detection."""
    return _infer_policy_ids_from_text(message)
