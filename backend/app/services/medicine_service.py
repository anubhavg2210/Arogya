"""Safe medicine matching and Jan Aushadhi store discovery service (Module 3)."""

from __future__ import annotations

import re

from app.repositories.medicine_base import MedicineStoreRepository
from app.schemas.common import ApiResponse
from app.schemas.records import (
    MEDICINE_CONFIRMATION_NOTICE,
    STORE_STOCK_NOTICE,
    JanAushadhiStore,
    JanAushadhiStoreWithDistance,
    MatchConfidence,
    Medicine,
    MedicineMatchType,
    MedicineSearchResult,
)
from app.services.geo import haversine_distance_km, validate_location_params
from app.services.metadata import build_response_meta

_STRENGTH_PATTERN = re.compile(
    r"(\d+(?:\.\d+)?)\s*(mg|mcg|g|ml|iu|%)(?:\s*/\s*(\d+(?:\.\d+)?)\s*(ml|mg))?",
    re.IGNORECASE,
)
_WORD_PATTERN = re.compile(r"[a-z0-9]+")

_DOSAGE_STOPWORDS = {
    "tab",
    "tabs",
    "tablet",
    "tablets",
    "cap",
    "caps",
    "capsule",
    "capsules",
    "syr",
    "syrup",
    "inj",
    "injection",
    "drop",
    "drops",
    "cream",
    "gel",
    "ointment",
    "bottle",
    "mg",
    "mcg",
    "ml",
    "iu",
    "od",
    "bd",
    "tds",
    "hs",
    "rx",
    "days",
    "day",
    "for",
    "after",
    "before",
    "food",
    "oral",
}

_CONFIDENCE_RANK: dict[MatchConfidence, int] = {"exact": 3, "close": 2, "weak": 1}
_TYPE_RANK: dict[MedicineMatchType, int] = {
    "jan_aushadhi_code": 3,
    "generic_salt": 2,
    "common_brand": 1,
}


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _extract_strengths(text: str) -> set[str]:
    strengths: set[str] = set()
    for match in _STRENGTH_PATTERN.finditer(text.lower()):
        num, unit, num2, unit2 = match.groups()
        token = f"{num}{unit}"
        if num2 and unit2:
            token = f"{token}/{num2}{unit2}"
        strengths.add(token)
    return strengths


def _extract_name_tokens(text: str) -> list[str]:
    cleaned = _STRENGTH_PATTERN.sub(" ", text.lower())
    tokens = _WORD_PATTERN.findall(cleaned)
    return [t for t in tokens if len(t) >= 3 and t not in _DOSAGE_STOPWORDS and not t.isdigit()]


def _compute_savings(
    jan_aushadhi_price_inr: float | None,
    avg_retail_brand_price_inr: float | None,
) -> tuple[float | None, float | None]:
    """Compute savings ONLY when both prices exist and are valid (>= 0)."""
    if (
        jan_aushadhi_price_inr is None
        or avg_retail_brand_price_inr is None
        or jan_aushadhi_price_inr < 0
        or avg_retail_brand_price_inr < 0
    ):
        return (None, None)

    savings_inr = round(avg_retail_brand_price_inr - jan_aushadhi_price_inr, 2)
    if avg_retail_brand_price_inr > 0:
        savings_percent: float | None = round(
            (savings_inr / avg_retail_brand_price_inr) * 100.0, 2
        )
    else:
        savings_percent = None
    return (savings_inr, savings_percent)


def evaluate_medicine_match(
    query: str,
    medicine: Medicine,
    *,
    allow_prefix: bool = True,
) -> tuple[MedicineMatchType, MatchConfidence, str] | None:
    """Safely evaluate whether ``query`` matches ``medicine``.

    Avoids unsafe unrelated/mid-word substring matches:
    - Code match requires exact normalized ``jan_aushadhi_code``.
    - Salt/brand matches require whole-word token matches (never mid-word substrings).
    - Strength mismatches downgrade confidence to ``weak``.
    - Omitted strength downgrades generic/brand matches to ``close``.
    - Word-start prefix matching requires length >= 5 and is always ``weak``.
    """
    q_norm = _normalize_text(query)
    if not q_norm:
        return None

    # 1. Exact Jan Aushadhi code match
    if medicine.jan_aushadhi_code:
        code_norm = _normalize_text(medicine.jan_aushadhi_code)
        if q_norm == code_norm or (
            len(code_norm) >= 6
            and re.search(rf"\b{re.escape(code_norm)}\b", q_norm) is not None
        ):
            return (
                "jan_aushadhi_code",
                "exact",
                (
                    f"Exact match on jan_aushadhi_code '{medicine.jan_aushadhi_code}'. "
                    "Verify dosage form, strength, and pack size before dispensing."
                ),
            )

    q_strengths = _extract_strengths(q_norm)
    q_tokens = _extract_name_tokens(q_norm)
    if not q_tokens:
        return None
    q_token_set = set(q_tokens)

    # 2. Generic salt match
    salt_norm = _normalize_text(medicine.generic_salt)
    salt_strengths = _extract_strengths(salt_norm)
    salt_tokens = _extract_name_tokens(salt_norm)
    salt_token_set = set(salt_tokens)

    best_hit: tuple[MedicineMatchType, MatchConfidence, str] | None = None

    if salt_token_set and salt_token_set.issubset(q_token_set):
        if q_norm == salt_norm or (q_strengths and salt_strengths and q_strengths == salt_strengths):
            best_hit = (
                "generic_salt",
                "exact",
                (
                    f"Matched generic_salt '{medicine.generic_salt}' with matching strength. "
                    "Still confirm formulation, pack size, and suitability with doctor or pharmacist."
                ),
            )
        elif q_strengths and salt_strengths and q_strengths != salt_strengths:
            best_hit = (
                "generic_salt",
                "weak",
                (
                    f"Base salt matches '{medicine.generic_salt}', but strength differs "
                    f"(query: {', '.join(sorted(q_strengths))}; catalog: "
                    f"{', '.join(sorted(salt_strengths))}). Confirm exact strength with "
                    "the prescribing doctor or pharmacist."
                ),
            )
        else:
            best_hit = (
                "generic_salt",
                "close",
                (
                    f"Base salt matches '{medicine.generic_salt}', but strength/pack/formulation "
                    "was not fully confirmed in the query. Verify with doctor or pharmacist."
                ),
            )

    # 3. Common brand exact whole-word/phrase match
    if best_hit is None or _CONFIDENCE_RANK[best_hit[1]] < 3:
        for brand in medicine.common_brands:
            brand_norm = _normalize_text(brand)
            brand_strengths = _extract_strengths(brand_norm)
            brand_tokens = _extract_name_tokens(brand_norm)
            brand_token_set = set(brand_tokens)
            if not brand_token_set:
                continue
            if brand_token_set.issubset(q_token_set):
                if q_norm == brand_norm and (
                    not salt_strengths or (q_strengths and q_strengths == salt_strengths)
                ):
                    candidate = (
                        "common_brand",
                        "exact",
                        (
                            f"Exact brand name match on '{brand}' linked to catalog salt "
                            f"'{medicine.generic_salt}'. Confirm exact composition, strength, "
                            "dosage form, and pack size with doctor or pharmacist."
                        ),
                    )
                elif q_strengths and (brand_strengths or salt_strengths):
                    target_strengths = brand_strengths or salt_strengths
                    if q_strengths == target_strengths:
                        candidate = (
                            "common_brand",
                            "exact",
                            (
                                f"Matched brand '{brand}' with matching strength "
                                f"({', '.join(sorted(q_strengths))}). Confirm formulation and "
                                "pack size with doctor or pharmacist."
                            ),
                        )
                    else:
                        candidate = (
                            "common_brand",
                            "weak",
                            (
                                f"Brand word matches '{brand}', but strength differs or could "
                                f"not be confirmed against '{medicine.generic_salt}'. "
                                "Verify with doctor or pharmacist."
                            ),
                        )
                else:
                    candidate = (
                        "common_brand",
                        "close",
                        (
                            f"Brand name matches '{brand}' (catalog salt: "
                            f"'{medicine.generic_salt}'), but strength/formulation/pack "
                            "was not confirmed. Verify with doctor or pharmacist."
                        ),
                    )
                if best_hit is None or _CONFIDENCE_RANK[candidate[1]] > _CONFIDENCE_RANK[best_hit[1]]:
                    best_hit = candidate

    if best_hit is not None:
        return best_hit

    # 4. Safe word-start prefix match ONLY (length >= 5, never mid-word substring, always weak)
    if allow_prefix:
        for q_tok in q_tokens:
            if len(q_tok) < 5 or q_tok.isdigit():
                continue
            for s_tok in salt_tokens:
                if s_tok.startswith(q_tok) and len(s_tok) > len(q_tok):
                    return (
                        "generic_salt",
                        "weak",
                        (
                            f"Weak word-start prefix match for '{q_tok}' against "
                            f"'{medicine.generic_salt}'. Partial text does not confirm "
                            "composition, strength, or formulation; confirm with doctor or pharmacist."
                        ),
                    )
            for brand in medicine.common_brands:
                for b_tok in _extract_name_tokens(brand):
                    if b_tok.startswith(q_tok) and len(b_tok) > len(q_tok):
                        return (
                            "common_brand",
                            "weak",
                            (
                                f"Weak word-start prefix match for '{q_tok}' against brand "
                                f"'{brand}' (salt: '{medicine.generic_salt}'). Confirm exact "
                                "medicine, strength, and formulation with doctor or pharmacist."
                            ),
                        )

    return None


def build_medicine_search_result(
    medicine: Medicine,
    *,
    match_type: MedicineMatchType,
    match_confidence: MatchConfidence,
    explanation: str,
) -> MedicineSearchResult:
    savings_inr, savings_percent = _compute_savings(
        medicine.jan_aushadhi_price_inr,
        medicine.avg_retail_brand_price_inr,
    )
    return MedicineSearchResult(
        **medicine.model_dump(),
        match_type=match_type,
        match_confidence=match_confidence,
        explanation=explanation,
        savings_inr=savings_inr,
        savings_percent=savings_percent,
        stock_status="unknown_not_checked",
        confirmation_notice=MEDICINE_CONFIRMATION_NOTICE,
    )


def search_medicines(
    repo: MedicineStoreRepository,
    *,
    q: str,
    dosage_form: str | None = None,
    limit: int = 20,
) -> ApiResponse[list[MedicineSearchResult]]:
    """Search medicines by generic_salt, common_brands, and jan_aushadhi_code safely."""
    form_norm = _normalize_text(dosage_form) if dosage_form else ""
    matches: list[tuple[int, int, str, MedicineSearchResult]] = []

    for med in repo.list_medicines():
        if form_norm and (not med.dosage_form or _normalize_text(med.dosage_form) != form_norm):
            continue
        hit = evaluate_medicine_match(q, med, allow_prefix=True)
        if hit is None:
            continue
        match_type, match_confidence, explanation = hit
        result = build_medicine_search_result(
            med,
            match_type=match_type,
            match_confidence=match_confidence,
            explanation=explanation,
        )
        matches.append(
            (
                -_CONFIDENCE_RANK[match_confidence],
                -_TYPE_RANK[match_type],
                med.med_id,
                result,
            )
        )

    matches.sort(key=lambda item: (item[0], item[1], item[2]))
    total = len(matches)
    items = [item[3] for item in matches[:limit]]

    meta = build_response_meta(
        items,
        count=len(items),
        total=total,
        limit=limit,
        offset=0,
        extra_notes=[
            MEDICINE_CONFIRMATION_NOTICE,
            "Catalog match only; live Jan Aushadhi store stock is not checked.",
        ],
    )
    return ApiResponse(data=items, meta=meta, error=None)


def list_jan_aushadhi_stores(
    repo: MedicineStoreRepository,
    *,
    lat: float | None = None,
    lng: float | None = None,
    max_distance_km: float | None = None,
    limit: int = 20,
    offset: int = 0,
) -> ApiResponse[list[JanAushadhiStoreWithDistance]]:
    """Return Jan Aushadhi stores with optional approximate straight-line distance."""
    coords = validate_location_params(
        lat=lat, lng=lng, max_distance_km=max_distance_km
    )

    stores = repo.list_jan_aushadhi_stores()
    matched: list[tuple[JanAushadhiStore, float | None]] = []

    for store in stores:
        if coords is not None and store.latitude is not None and store.longitude is not None:
            distance_km: float | None = haversine_distance_km(
                coords[0], coords[1], store.latitude, store.longitude
            )
        else:
            distance_km = None

        if max_distance_km is not None:
            if distance_km is None or distance_km > max_distance_km:
                continue

        matched.append((store, distance_km))

    if coords is not None:
        matched.sort(
            key=lambda entry: (
                entry[1] is None,
                entry[1] if entry[1] is not None else float("inf"),
                entry[0].store_id,
            )
        )
    else:
        matched.sort(key=lambda entry: entry[0].store_id)

    total = len(matched)
    page = matched[offset : offset + limit]

    items: list[JanAushadhiStoreWithDistance] = []
    for store, distance_km in page:
        data = store.model_dump()
        data["stock_status"] = "unknown_not_checked"
        if distance_km is not None:
            data["distance_km"] = distance_km
        items.append(JanAushadhiStoreWithDistance(**data))

    meta = build_response_meta(
        [s for s, _ in page],
        count=len(items),
        total=total,
        limit=limit,
        offset=offset,
        include_distance_note=coords is not None,
        extra_notes=[STORE_STOCK_NOTICE],
    )
    return ApiResponse(data=items, meta=meta, error=None)
