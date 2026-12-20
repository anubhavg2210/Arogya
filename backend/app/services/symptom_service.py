"""Deterministic keyword-based symptom routing service (Backend Module 5)."""

from __future__ import annotations

import re
from datetime import date

from app.repositories.emergency_symptoms_base import EmergencySymptomRepository
from app.schemas.common import ApiResponse, DataSource, DataStatus, ResponseMeta
from app.schemas.symptoms import (
    SYMPTOM_DISCLAIMER,
    SYMPTOM_DISCLAIMER_HI,
    SymptomRouteRequest,
    SymptomRouteResponseData,
)


def _keyword_matches(message_lower: str, keyword: str) -> bool:
    kw_lower = keyword.strip().lower()
    if not kw_lower:
        return False
    # Use word boundaries for pure ASCII phrases; substring match for Indic scripts
    if kw_lower.isascii():
        return re.search(rf"\b{re.escape(kw_lower)}\b", message_lower) is not None
    return kw_lower in message_lower


def _find_matching_keywords(message_lower: str, keywords: list[str]) -> list[str]:
    return [kw for kw in keywords if _keyword_matches(message_lower, kw)]


def route_symptoms(
    repo: EmergencySymptomRepository,
    payload: SymptomRouteRequest,
) -> ApiResponse[SymptomRouteResponseData]:
    """Deterministically match curated red-flag and specialty routing keywords.

    Does NOT diagnose, infer diseases, generate home remedies, or call any LLM.
    Red-flag rules are always evaluated before specialty routing rules.
    """
    dataset = repo.get_symptom_routing_dataset()
    ds_meta = dataset.get("metadata", {})
    source: DataSource = ds_meta.get("source", "curated_public")
    data_status: DataStatus = ds_meta.get("data_status", "unverified")
    raw_last_verified = ds_meta.get("last_verified")
    last_verified: date | None = (
        date.fromisoformat(raw_last_verified)
        if isinstance(raw_last_verified, str) and raw_last_verified.strip()
        else None
    )

    lang = payload.lang
    disclaimer = SYMPTOM_DISCLAIMER_HI if lang == "hi" else SYMPTOM_DISCLAIMER
    message_lower = re.sub(r"\s+", " ", payload.message.strip().lower())

    # 1. Always evaluate emergency red flags first.
    for rule in dataset.get("red_flag_rules", []):
        hits = _find_matching_keywords(message_lower, rule.get("keywords", []))
        if hits:
            messages = rule.get("message", {})
            red_flag_message = messages.get(lang) or messages.get("en")
            data = SymptomRouteResponseData(
                routing_status="matched",
                matched_category=rule.get("category"),
                matched_keywords=hits,
                recommended_specialty=rule.get("recommended_specialty"),
                general_guidance=None,
                is_emergency_red_flag=True,
                red_flag_message=red_flag_message,
                lang=lang,
                source=source,
                data_status=data_status,
                last_verified=last_verified,
                disclaimer=disclaimer,
            )
            meta = ResponseMeta(
                source=source,
                data_status=data_status,
                last_verified=last_verified,
                notes=[disclaimer],
            )
            return ApiResponse(data=data, meta=meta, error=None)

    # 2. Evaluate non-red-flag specialty routing rules.
    for rule in dataset.get("specialty_rules", []):
        hits = _find_matching_keywords(message_lower, rule.get("keywords", []))
        if hits:
            guidance_map = rule.get("general_guidance", {})
            general_guidance = guidance_map.get(lang) or guidance_map.get("en")
            data = SymptomRouteResponseData(
                routing_status="matched",
                matched_category=rule.get("category"),
                matched_keywords=hits,
                recommended_specialty=rule.get("recommended_specialty"),
                general_guidance=general_guidance,
                is_emergency_red_flag=False,
                red_flag_message=None,
                lang=lang,
                source=source,
                data_status=data_status,
                last_verified=last_verified,
                disclaimer=disclaimer,
            )
            meta = ResponseMeta(
                source=source,
                data_status=data_status,
                last_verified=last_verified,
                notes=[disclaimer],
            )
            return ApiResponse(data=data, meta=meta, error=None)

    # 3. Safe fallback when no curated rule matches.
    fallback_guidance = (
        "प्रदान किए गए विवरण से कोई सुरक्षित रूटिंग नियम मेल नहीं खाया। कृपया योग्य चिकित्सक से परामर्श करें।"
        if lang == "hi"
        else "No curated routing rule matched the provided text. Please consult a qualified healthcare professional."
    )
    data = SymptomRouteResponseData(
        routing_status="cannot_determine",
        matched_category=None,
        matched_keywords=[],
        recommended_specialty=None,
        general_guidance=fallback_guidance,
        is_emergency_red_flag=False,
        red_flag_message=None,
        lang=lang,
        source=source,
        data_status=data_status,
        last_verified=last_verified,
        disclaimer=disclaimer,
    )
    meta = ResponseMeta(
        source=source,
        data_status=data_status,
        last_verified=last_verified,
        notes=[disclaimer],
    )
    return ApiResponse(data=data, meta=meta, error=None)
