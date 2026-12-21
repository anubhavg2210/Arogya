"""Deterministic coverage rule lookup service (POST /api/coverage/check)."""

from __future__ import annotations

import re

from app.exceptions import NotFoundError
from app.repositories.base import FacilityRepository
from app.repositories.cost_coverage_base import CostCoverageRepository
from app.schemas.common import ApiResponse
from app.schemas.coverage import (
    ABHA_NOT_INSURANCE_EXPLANATION,
    COVERAGE_DISCLAIMER,
    CoverageCheckRequest,
    CoverageCheckResponseData,
    InsuranceRule,
    MatchedRuleSummary,
)
from app.services.metadata import build_response_meta

_ROOM_TIER_RANK: dict[str, int] = {
    "general_ward": 1,
    "general ward": 1,
    "semi_private": 2,
    "semi-private": 2,
    "semi private": 2,
    "private": 3,
    "deluxe": 4,
    "suite": 5,
}

_OPD_TYPES = {"opd", "consultation", "outpatient"}
_IPD_TYPES = {"ipd", "hospitalization", "inpatient", "surgery"}


def _normalize(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"[_-]+", " ", re.sub(r"\s+", " ", text.strip().lower())).strip()


def _to_summary(rule: InsuranceRule) -> MatchedRuleSummary:
    return MatchedRuleSummary(
        plan_id=rule.plan_id,
        provider_type=rule.provider_type,
        plan_name=rule.plan_name,
        is_insurance=rule.is_insurance,
        annual_limit_inr=rule.annual_limit_inr,
        covers_opd=rule.covers_opd,
        covers_hospitalization=rule.covers_hospitalization,
        pre_existing_waiting_days=rule.pre_existing_waiting_days,
        copay_percent=rule.copay_percent,
        room_rent_limit=rule.room_rent_limit,
        covered_categories=list(rule.covered_categories),
        excluded_items=list(rule.excluded_items),
        notes=rule.notes,
    )


_GENERIC_EXCLUSION_STOPWORDS = {
    "surgery",
    "treatment",
    "medicine",
    "medicines",
    "care",
    "procedure",
    "consultation",
    "therapy",
    "routine",
    "general",
    "outpatient",
}


def _find_exclusion_match(
    rule: InsuranceRule,
    category_norm: str,
    name_norm: str,
    treatment_type_norm: str,
) -> str | None:
    targets = [t for t in (category_norm, name_norm) if t]
    if treatment_type_norm in _OPD_TYPES:
        targets.append("opd consultation")
    for exclusion in rule.excluded_items:
        excl_norm = _normalize(exclusion)
        if not excl_norm:
            continue
        for target in targets:
            if excl_norm == target:
                return exclusion
            if len(excl_norm) >= 4 and re.search(rf"\b{re.escape(excl_norm)}\b", target):
                return exclusion
            if (
                len(target) >= 5
                and target not in _GENERIC_EXCLUSION_STOPWORDS
                and re.search(rf"\b{re.escape(target)}\b", excl_norm)
            ):
                return exclusion
    return None


def _matches_covered_category(
    rule: InsuranceRule,
    category_norm: str,
    name_norm: str,
) -> bool | None:
    """Return True if matched, False if category explicitly unmatched, None if ambiguous."""
    if not rule.covered_categories:
        return None
    covered_norm = [_normalize(c) for c in rule.covered_categories]
    if category_norm:
        return any(
            c == category_norm or c in category_norm or category_norm in c
            for c in covered_norm
        )
    if name_norm:
        if any(c in name_norm for c in covered_norm if len(c) >= 4):
            return True
        return None
    return None


def _scheme_matches_list(rule: InsuranceRule, schemes: list[str]) -> bool:
    aliases = {_normalize(a) for a in rule.scheme_aliases if a}
    aliases.add(_normalize(rule.plan_name))
    aliases.add(_normalize(rule.plan_id))
    normalized_schemes = {_normalize(s) for s in schemes if s}
    return any(
        alias and scheme and (alias == scheme or alias in scheme or scheme in alias)
        for alias in aliases
        for scheme in normalized_schemes
    )


def _build_conditions(
    rule: InsuranceRule,
    request: CoverageCheckRequest,
) -> list[str]:
    conditions: list[str] = []
    if rule.pre_existing_waiting_days is not None and rule.pre_existing_waiting_days > 0:
        conditions.append(
            f"Pre-existing condition waiting period: {rule.pre_existing_waiting_days} days."
        )
    elif rule.pre_existing_waiting_days is None and rule.is_insurance:
        conditions.append(
            "Pre-existing condition waiting period is unknown for this rule."
        )
    if rule.copay_percent is not None and rule.copay_percent > 0:
        conditions.append(f"Indicative co-pay: {rule.copay_percent}%.")
    if rule.room_rent_limit:
        conditions.append(f"Room rent limit rule: {rule.room_rent_limit}.")
        if request.requested_room_category:
            req_rank = _ROOM_TIER_RANK.get(_normalize(request.requested_room_category))
            limit_rank = _ROOM_TIER_RANK.get(_normalize(rule.room_rent_limit))
            if req_rank is not None and limit_rank is not None and req_rank > limit_rank:
                conditions.append(
                    f"Requested room '{request.requested_room_category}' exceeds listed "
                    f"room limit '{rule.room_rent_limit}'; out-of-pocket room differential "
                    "or proportionate deductions may apply."
                )
    if rule.notes:
        conditions.append(rule.notes)
    return conditions


def _make_response(
    *,
    rule: InsuranceRule,
    coverage_status: str,
    reason: str,
    exclusions_or_conditions: list[str],
    extra_notes: list[str] | None = None,
) -> ApiResponse[CoverageCheckResponseData]:
    data = CoverageCheckResponseData(
        coverage_status=coverage_status,  # type: ignore[arg-type]
        reason=reason,
        matched_rule=_to_summary(rule),
        exclusions_or_conditions=exclusions_or_conditions,
        source=rule.source,
        data_status=rule.data_status,
        last_verified=rule.last_verified,
        disclaimer=COVERAGE_DISCLAIMER,
    )
    notes = [COVERAGE_DISCLAIMER]
    if extra_notes:
        notes.extend(extra_notes)
    meta = build_response_meta([rule], extra_notes=notes)
    return ApiResponse(data=data, meta=meta, error=None)


def check_coverage(
    cost_coverage_repo: CostCoverageRepository,
    facility_repo: FacilityRepository,
    request: CoverageCheckRequest,
) -> ApiResponse[CoverageCheckResponseData]:
    """Perform a deterministic demo rule lookup without calling live insurers."""
    rule = cost_coverage_repo.get_insurance_rule(request.plan_id)
    if rule is None:
        raise NotFoundError(
            code="plan_not_found",
            message=f"Plan or scheme rule '{request.plan_id}' was not found.",
            details={"plan_id": request.plan_id},
        )

    # 1. Non-insurance identifiers (e.g., ABHA) MUST always return likely_not_covered.
    if not rule.is_insurance:
        is_abha = "abha" in _normalize(rule.plan_id) or "abha" in _normalize(rule.plan_name)
        reason = (
            ABHA_NOT_INSURANCE_EXPLANATION
            if is_abha
            else f"'{rule.plan_name}' is not an insurance policy (is_insurance=false) and does not cover medical expenses."
        )
        return _make_response(
            rule=rule,
            coverage_status="likely_not_covered",
            reason=reason,
            exclusions_or_conditions=list(rule.excluded_items),
        )

    tx_type_norm = _normalize(request.treatment_type)
    category_norm = _normalize(request.treatment_category)
    name_norm = _normalize(request.treatment_name)
    conditions = _build_conditions(rule, request)

    # 2. OPD vs Hospitalization rule checks (PM-JAY never implies OPD is covered).
    if tx_type_norm in _OPD_TYPES:
        if rule.covers_opd is False:
            return _make_response(
                rule=rule,
                coverage_status="likely_not_covered",
                reason=(
                    f"'{rule.plan_name}' does not cover OPD treatments under this rule "
                    "(covers_opd=false)."
                ),
                exclusions_or_conditions=["OPD treatment not covered", *conditions],
            )
        if rule.covers_opd is None:
            return _make_response(
                rule=rule,
                coverage_status="cannot_determine",
                reason=(
                    f"OPD coverage for '{rule.plan_name}' is unknown or conditional "
                    "(covers_opd=null)."
                ),
                exclusions_or_conditions=conditions,
            )

    if tx_type_norm in _IPD_TYPES:
        if rule.covers_hospitalization is False:
            return _make_response(
                rule=rule,
                coverage_status="likely_not_covered",
                reason=(
                    f"'{rule.plan_name}' does not cover inpatient hospitalization under "
                    "this rule (covers_hospitalization=false)."
                ),
                exclusions_or_conditions=[
                    "Hospitalization not covered",
                    *conditions,
                ],
            )
        if rule.covers_hospitalization is None:
            return _make_response(
                rule=rule,
                coverage_status="cannot_determine",
                reason=(
                    f"Hospitalization coverage for '{rule.plan_name}' is unknown "
                    "(covers_hospitalization=null)."
                ),
                exclusions_or_conditions=conditions,
            )

    if tx_type_norm and tx_type_norm not in _OPD_TYPES and tx_type_norm not in _IPD_TYPES:
        if rule.covers_hospitalization is False and rule.covers_opd is False:
            return _make_response(
                rule=rule,
                coverage_status="likely_not_covered",
                reason=(
                    f"'{rule.plan_name}' does not cover OPD or hospitalization under this rule."
                ),
                exclusions_or_conditions=[f"Treatment type '{request.treatment_type}' not covered", *conditions],
            )
        return _make_response(
            rule=rule,
            coverage_status="cannot_determine",
            reason=(
                f"Coverage rules for treatment_type '{request.treatment_type}' cannot be "
                f"confirmed automatically under '{rule.plan_name}'. Verify day-care/diagnostic terms with insurer."
            ),
            exclusions_or_conditions=[f"Unclassified treatment_type: {request.treatment_type}", *conditions],
        )

    # 3. Exclusion list check.
    matched_exclusion = _find_exclusion_match(
        rule, category_norm, name_norm, tx_type_norm
    )
    if matched_exclusion is not None:
        return _make_response(
            rule=rule,
            coverage_status="likely_not_covered",
            reason=(
                f"Requested treatment matches listed exclusion '{matched_exclusion}' "
                f"for '{rule.plan_name}'."
            ),
            exclusions_or_conditions=[
                f"Excluded item matched: {matched_exclusion}",
                *conditions,
            ],
        )

    # 4. Covered categories check.
    category_match = _matches_covered_category(rule, category_norm, name_norm)
    if category_match is False:
        return _make_response(
            rule=rule,
            coverage_status="likely_not_covered",
            reason=(
                f"Treatment category '{request.treatment_category}' is not listed under "
                f"covered_categories for '{rule.plan_name}'."
            ),
            exclusions_or_conditions=[
                f"Category not in covered_categories: {request.treatment_category}",
                *conditions,
            ],
        )
    if category_match is None:
        return _make_response(
            rule=rule,
            coverage_status="cannot_determine",
            reason=(
                "Could not deterministically map the requested treatment to a listed "
                f"covered category for '{rule.plan_name}'. Supply 'treatment_category' "
                "or verify directly with the insurer/scheme."
            ),
            exclusions_or_conditions=conditions,
        )

    # 5. Empanelment check for government cashless schemes (e.g., PM-JAY, CGHS).
    if rule.provider_type == "government_scheme":
        if request.hospital_cashless_schemes is not None:
            if _scheme_matches_list(rule, request.hospital_cashless_schemes):
                conditions.append(
                    "Hospital cashless_schemes supplied by caller lists this scheme; "
                    "live empanelment and beneficiary eligibility are not verified."
                )
                return _make_response(
                    rule=rule,
                    coverage_status="likely_covered",
                    reason=(
                        f"Under demo rules for '{rule.plan_name}', the treatment type "
                        "and category appear eligible and the supplied hospital scheme "
                        "list includes this scheme. This is not an eligibility guarantee."
                    ),
                    exclusions_or_conditions=conditions,
                )
            return _make_response(
                rule=rule,
                coverage_status="likely_not_covered",
                reason=(
                    f"The supplied hospital_cashless_schemes list does not include "
                    f"'{rule.plan_name}', so cashless coverage at this facility is "
                    "unlikely under this rule lookup."
                ),
                exclusions_or_conditions=[
                    "Facility not listed as empaneled in supplied hospital_cashless_schemes.",
                    *conditions,
                ],
            )

        if request.hospital_id is not None:
            hospital = facility_repo.get_hospital_by_id(request.hospital_id)
            if hospital is None or not hospital.cashless_schemes:
                return _make_response(
                    rule=rule,
                    coverage_status="cannot_determine",
                    reason=(
                        f"Hospital empanelment for '{request.hospital_id}' is unknown "
                        f"(facility not found or cashless_schemes empty), so coverage "
                        f"under '{rule.plan_name}' cannot be determined."
                    ),
                    exclusions_or_conditions=[
                        "Unknown hospital empanelment status.",
                        *conditions,
                    ],
                )
            conditions.append(
                f"Checked stored cashless_schemes for '{hospital.hospital_id}' "
                f"(facility data_status='{hospital.data_status}'); verify live "
                "empanelment directly with the hospital."
            )
            if _scheme_matches_list(rule, hospital.cashless_schemes):
                return _make_response(
                    rule=rule,
                    coverage_status="likely_covered",
                    reason=(
                        f"Under demo rules for '{rule.plan_name}', the treatment type "
                        "and category match and the stored facility record lists this "
                        "scheme. Confirm live empanelment and beneficiary eligibility."
                    ),
                    exclusions_or_conditions=conditions,
                )
            return _make_response(
                rule=rule,
                coverage_status="likely_not_covered",
                reason=(
                    f"Stored cashless_schemes for '{hospital.hospital_id}' do not list "
                    f"'{rule.plan_name}'."
                ),
                exclusions_or_conditions=[
                    "Scheme not listed in stored facility cashless_schemes.",
                    *conditions,
                ],
            )

        return _make_response(
            rule=rule,
            coverage_status="cannot_determine",
            reason=(
                f"Hospital empanelment and beneficiary eligibility for '{rule.plan_name}' "
                "are unknown because neither 'hospital_id' nor 'hospital_cashless_schemes' "
                "was provided."
            ),
            exclusions_or_conditions=[
                "Provide hospital_cashless_schemes or hospital_id to check stored empanelment.",
                *conditions,
            ],
        )

    # 6. Private / employer plans matching type, category, and not excluded.
    conditions.append(
        "Cashless network hospital status, active policy status, and sub-limits "
        "must be confirmed directly with the insurer/TPA."
    )
    return _make_response(
        rule=rule,
        coverage_status="likely_covered",
        reason=(
            f"Under demo rules for '{rule.plan_name}', the requested treatment type "
            "and category match listed coverage rules with no exclusion triggered. "
            "Confirm network empanelment and policy terms with the insurer."
        ),
        exclusions_or_conditions=conditions,
    )
