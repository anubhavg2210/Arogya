"""Local-first RapidOCR pipeline + opt-in Gemini/OpenRouter Vision fallback
+ Jan Aushadhi generic & independent lab savings matcher
+ FHIR-like DocumentReference bundle
+ live plan recalculation delta.
"""

from __future__ import annotations

import io
import re
import time
from datetime import datetime, timezone
from typing import Any

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from ai.data_loader import (
    haversine_km,
    load_diagnostic_labs,
    load_jan_aushadhi_stores,
    load_lab_test_prices,
    load_medicines,
)
from ai.llm_client import LLMClient
from ai.report_guard import audit_bill_items, detect_health_myths, summarize_lab_report

try:
    from rapidfuzz import fuzz as _rf_fuzz
except ImportError:  # pragma: no cover
    _rf_fuzz = None

try:
    import pymupdf as fitz  # PyMuPDF for optional PDF page-1 conversion
except ImportError:  # pragma: no cover
    fitz = None

_OCR_SINGLETON: Any = None
_OCR_LOAD_ATTEMPTED = False
_OCR_LOAD_ERROR: str | None = None


class DocumentDecodeError(ValueError):
    """Raised when uploaded image or PDF bytes cannot be decoded."""


def _get_rapidocr() -> Any:
    """Lazy singleton so ONNX models load only once per process."""
    global _OCR_SINGLETON, _OCR_LOAD_ATTEMPTED, _OCR_LOAD_ERROR
    if _OCR_LOAD_ATTEMPTED:
        return _OCR_SINGLETON
    _OCR_LOAD_ATTEMPTED = True
    try:
        from rapidocr_onnxruntime import RapidOCR

        _OCR_SINGLETON = RapidOCR()
    except Exception as exc:  # pragma: no cover
        _OCR_SINGLETON = None
        _OCR_LOAD_ERROR = f"{type(exc).__name__}: {exc}"
    return _OCR_SINGLETON


def rapidocr_status() -> dict[str, Any]:
    engine = _get_rapidocr()
    return {
        "available": engine is not None,
        "engine": "rapidocr_onnxruntime",
        "error": _OCR_LOAD_ERROR,
        "pdf_support": fitz is not None,
    }


def _bytes_to_rgb_array(file_bytes: bytes, filename: str = "") -> tuple[np.ndarray, bytes, str, int]:
    """Decode PNG/JPG (or page 1 of PDF) into RGB array, PNG bytes, MIME type, and page count."""
    low = filename.lower()
    if low.endswith(".pdf") or file_bytes.startswith(b"%PDF"):
        if fitz is None:
            raise DocumentDecodeError("PDF support requires PyMuPDF (fitz).")
        try:
            doc = fitz.open(stream=file_bytes, filetype="pdf")
            try:
                if doc.needs_pass:
                    raise DocumentDecodeError(
                        "Encrypted/password-protected PDF documents are not supported."
                    )
                if doc.page_count < 1:
                    raise DocumentDecodeError("PDF document contains no pages.")
                page_count = int(doc.page_count)
                page = doc.load_page(0)
                pix = page.get_pixmap(dpi=180)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            finally:
                doc.close()
        except DocumentDecodeError:
            raise
        except (fitz.FileDataError, RuntimeError, IndexError, ValueError, OSError) as exc:
            raise DocumentDecodeError("Unsupported or corrupt PDF document.") from exc
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return np.array(img), buf.getvalue(), "image/png", page_count

    try:
        with Image.open(io.BytesIO(file_bytes)) as raw_img:
            transposed = ImageOps.exif_transpose(raw_img)
            img = transposed.convert("RGB")
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        SyntaxError,
        ValueError,
    ) as exc:
        raise DocumentDecodeError("Unsupported or corrupt image file.") from exc
    # Downscale giant phone photos so CPU inference stays fast (<2-3s)
    max_side = 1800
    if max(img.size) > max_side:
        img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return np.array(img), buf.getvalue(), "image/png", 1


def _safe_fuzzy_window_score(cand_alt: str, line_norm: str) -> float:
    """Compare candidate only against word/n-gram windows of comparable length.

    Prevents rapidfuzz.partial_ratio from returning 100.0 when a tiny OCR line
    such as "HR" or "ID" is a substring of a medicine name like "azithral 500".
    """
    if _rf_fuzz is None or not cand_alt or not line_norm:
        return 0.0
    cand_len = len(cand_alt)
    if cand_len < 4 or len(line_norm) < max(4, int(cand_len * 0.7)):
        return 0.0

    cand_words = cand_alt.split()
    line_words = line_norm.split()
    if not cand_words or not line_words:
        return 0.0

    cand_compact = "".join(cand_words)
    n_cw = len(cand_words)
    best = 0.0

    # Check windows of length n_cw-1 .. n_cw+1 (handles missing/extra spaces)
    win_sizes = {max(1, n_cw - 1), n_cw, n_cw + 1}
    for w_sz in win_sizes:
        if w_sz > len(line_words):
            continue
        for i in range(len(line_words) - w_sz + 1):
            win_words = line_words[i : i + w_sz]
            win_text = " ".join(win_words)
            if len(win_text) < cand_len * 0.72 or len(win_text) > cand_len * 1.38:
                continue
            sc = float(_rf_fuzz.ratio(cand_alt, win_text))
            if sc > best:
                best = sc
            win_compact = "".join(win_words)
            if len(win_compact) >= len(cand_compact) * 0.72 and len(win_compact) <= len(cand_compact) * 1.38:
                sc_c = float(_rf_fuzz.ratio(cand_compact, win_compact))
                if sc_c > best:
                    best = sc_c
    return best


def _has_garbled_ocr(lines: list[str]) -> bool:
    """Detect phone-photo glare/compression gibberish while ignoring clean invoice/watermark headers."""
    for ln in lines:
        low_ln = ln.lower()
        if any(tag in low_ln for tag in ("synthetic", "invoiceno:", "demo-inv", "hackxcraft", "bhopal")):
            continue
        for tok in ln.split():
            # Skip structured metadata/codes (URLs, dates, pipe-delimited headers, invoice IDs)
            if "|" in tok or ":" in tok or "/" in tok or "@" in tok or "_" in tok:
                continue
            if re.fullmatch(r"[A-Z0-9\-]+", tok) and len(tok) >= 10:
                continue
            # Require genuine mixed-case alphanumeric noise (glare/handwriting artifacts)
            alpha_count = len(re.findall(r"[a-zA-Z]", tok))
            digit_count = len(re.findall(r"\d", tok))
            if len(tok) >= 24 and alpha_count >= 10 and digit_count >= 2 and re.search(r"[a-z]\d[a-z]", tok):
                return True
            if len(tok) >= 32 and re.search(r"[a-z]{14,}", tok, re.I) and not tok.isupper():
                return True
    return False


_SALT_NOISE_TOKENS = {
    "tablet",
    "tablets",
    "tab",
    "tabs",
    "capsule",
    "capsules",
    "cap",
    "caps",
    "syrup",
    "suspension",
    "oral",
    "paediatric",
    "pediatric",
    "injection",
    "inj",
    "drop",
    "drops",
    "cream",
    "gel",
    "ointment",
    "ip",
    "bp",
    "usp",
    "pr",
    "sr",
    "er",
    "xr",
    "dt",
    "mg",
    "mcg",
    "g",
    "ml",
    "iu",
    "sodium",
    "hydrochloride",
    "potassium",
    "hcl",
    "plus",
}


def _active_salt_tokens(generic_salt: str) -> list[str]:
    """Extract canonical active ingredient words from a catalog generic_salt string."""
    cleaned = re.sub(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|%)\b", " ", generic_salt.lower())
    cleaned = re.sub(r"[^a-z]+", " ", cleaned).replace("amoxycillin", "amoxicillin")
    tokens: list[str] = []
    for tok in cleaned.split():
        if len(tok) >= 5 and tok not in _SALT_NOISE_TOKENS and tok not in tokens:
            tokens.append(tok)
    return tokens


def _match_line_for_salt(salt_tokens: list[str], norm_lines: list[str]) -> tuple[float, str, str] | None:
    """Match active salt token(s) against individual OCR lines (handles R->P typos like PAPACETAMOL)."""
    if not salt_tokens or any(len(t) < 6 for t in salt_tokens):
        return None
    best: tuple[float, str, str] | None = None
    for ln in norm_lines:
        words = [w for w in ln.split() if len(w) >= 5 and not w.isdigit()]
        if not words:
            continue
        scores: list[float] = []
        hit_words: list[str] = []
        for s_tok in salt_tokens:
            if re.search(rf"\b{re.escape(s_tok)}\b", ln):
                scores.append(100.0)
                hit_words.append(s_tok)
                continue
            if _rf_fuzz is None:
                scores.append(0.0)
                continue
            best_w = ""
            best_sc = 0.0
            for w in words:
                if len(w) < len(s_tok) - 2 or len(w) > len(s_tok) + 2:
                    continue
                sc = float(_rf_fuzz.ratio(s_tok, w))
                if sc > best_sc:
                    best_sc = sc
                    best_w = w
            scores.append(best_sc)
            if best_w:
                hit_words.append(best_w)
        if scores and min(scores) >= 86.0:
            avg_sc = sum(scores) / len(scores)
            if best is None or avg_sc > best[0]:
                best = (avg_sc, ln, " + ".join(hit_words))
    return best


def _match_medicines(text: str, extra_names: list[str] | None = None) -> dict[str, Any]:
    """Match scanned text against medicines_jan_aushadhi.csv with safe strength handling.

    - Conflicting explicit strengths (e.g. 500mg vs 650mg) are strictly blocked.
    - When a prescription names a valid single salt or OCR-typo variant (e.g. "PAPACETAMOL")
      with NO strength specified, catalog options are surfaced marked
      ``strength_confirmed=False`` / ``match_confidence="confirm_strength"`` so the user
      can see indicative Jan Aushadhi rates, availability codes, and nearby stores while
      confirming the exact strength with their doctor or pharmacist.
    """
    meds = load_medicines()
    haystack_lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    if extra_names:
        haystack_lines.extend(n for n in extra_names if n)
    haystack_low = "\n".join(haystack_lines).lower()
    # Separate glued dosage/pack suffixes like "625Strip" -> "625 Strip" or "500mgTab" -> "500mg Tab"
    haystack_spaced = re.sub(
        r"(\d)(strip|tab|tabs|tablet|tablets|cap|caps|capsule|capsules|syrup|inj|vial)\b",
        r"\1 \2",
        haystack_low,
        flags=re.IGNORECASE,
    )
    h_norm = re.sub(r"[^a-z0-9]+", " ", haystack_spaced).strip()
    h_alt = h_norm.replace("amoxycillin", "amoxicillin")
    norm_lines = [
        re.sub(
            r"[^a-z0-9]+",
            " ",
            re.sub(
                r"(\d)(strip|tab|tabs|tablet|tablets|cap|caps|capsule|capsules|syrup|inj|vial)\b",
                r"\1 \2",
                ln.lower(),
                flags=re.IGNORECASE,
            ),
        ).replace("amoxycillin", "amoxicillin").strip()
        for ln in haystack_lines
    ]

    matched: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    confirmed_salt_keys: set[tuple[str, ...]] = set()

    # Pass 1: Exact / brand+strength / full salt+strength matches
    for m in meds:
        best_score = 0.0
        matched_term = None
        candidates = list(m["common_brands"]) + [m["generic_salt"]]
        for cand in candidates:
            c_low = cand.strip().lower()
            if not c_low:
                continue
            # Match full brand phrase (e.g. "zerodol-p", "augmentin 625", "dolo 650")
            c_norm = re.sub(r"[^a-z0-9]+", " ", c_low).strip()
            # Handle British/US spelling variant Amoxycillin <-> Amoxicillin
            c_alt = c_norm.replace("amoxycillin", "amoxicillin")

            if re.search(rf"\b{re.escape(c_norm)}\b", h_norm) or re.search(rf"\b{re.escape(c_alt)}\b", h_alt):
                score = 100.0
            else:
                # Try matching core brand word + strength when present
                brand_tokens = c_norm.split()
                if (
                    len(brand_tokens) >= 2
                    and len(brand_tokens[0]) >= 4
                    and re.search(rf"\b{re.escape(brand_tokens[0])}\b", h_norm)
                    and re.search(rf"\b{re.escape(brand_tokens[1])}\b", h_norm)
                ):
                    score = 96.0
                elif _rf_fuzz is not None and len(c_alt) >= 5:
                    score = max(
                        (_safe_fuzzy_window_score(c_alt, ln_norm) for ln_norm in norm_lines),
                        default=0.0,
                    )
                else:
                    score = 0.0

            # Guard against strength mismatch on BOTH brands and generic salts (e.g. 500mg != 650mg)
            if score < 100.0:
                if cand == m["generic_salt"]:
                    nums = set(re.findall(r"\b(\d+(?:\.\d+)?)\s*(?:mg|mcg|g|ml)\b", c_low))
                    if nums and not all(
                        re.search(rf"\b{re.escape(n)}\s*(?:mg|mcg|g|ml)\b", haystack_low) for n in nums
                    ):
                        score = 0.0
                else:
                    brand_nums = set(re.findall(r"\b(\d+(?:\.\d+)?)\b", c_low))
                    if brand_nums and not all(
                        re.search(rf"\b{re.escape(n)}\b", h_norm) for n in brand_nums
                    ):
                        score = 0.0
            if score > best_score:
                best_score = score
                matched_term = cand

        # Strict threshold (86) to prevent dangerous wrong-salt substitution guesses
        if best_score >= 86.0 and m["med_id"] not in seen_ids:
            seen_ids.add(m["med_id"])
            salt_key = tuple(_active_salt_tokens(m["generic_salt"]))
            if salt_key:
                confirmed_salt_keys.add(salt_key)
            matched.append(
                {
                    "med_id": m["med_id"],
                    "matched_term": matched_term,
                    "match_confidence": "exact" if best_score >= 95 else "close",
                    "strength_confirmed": True,
                    "match_score": round(best_score, 1),
                    "generic_salt": m["generic_salt"],
                    "common_brands": m["common_brands"],
                    "dosage_form": m["dosage_form"],
                    "pack_size": m["pack_size"],
                    "jan_aushadhi_code": m["jan_aushadhi_code"],
                    "jan_aushadhi_price_inr": m["jan_aushadhi_price_inr"],
                    "avg_retail_brand_price_inr": m["avg_retail_brand_price_inr"],
                    "savings_inr": m["savings_inr"],
                    "savings_percent": m["savings_percent"],
                    "availability_status": "catalog_listed_confirm_stock",
                    "confirmation_notice": (
                        "Unconfirmed candidate match — always verify exact salt and strength "
                        "with your prescribing doctor or Jan Aushadhi pharmacist before switching."
                    ),
                }
            )

    # Pass 2: Base active-salt fallback ONLY when that salt had NO strength-confirmed match
    # (e.g. OCR read "PAPACETAMOL" or "PARACETAMOL" with no mg/ml printed on the prescription).
    for m in meds:
        if m["med_id"] in seen_ids:
            continue
        salt_tokens = _active_salt_tokens(m["generic_salt"])
        salt_key = tuple(salt_tokens)
        if not salt_tokens or salt_key in confirmed_salt_keys:
            continue
        hit = _match_line_for_salt(salt_tokens, norm_lines)
        if hit is None:
            continue
        score, matched_line, hit_word = hit
        line_strengths = set(re.findall(r"\b(\d+(?:\.\d+)?)\s*(?:mg|mcg|g|ml)\b", matched_line))
        salt_strengths = set(re.findall(r"\b(\d+(?:\.\d+)?)\s*(?:mg|mcg|g|ml)\b", m["generic_salt"].lower()))
        # If the matched line explicitly specifies a strength, never show conflicting strengths
        if line_strengths and salt_strengths and not line_strengths.issubset(salt_strengths):
            continue
        strength_ok = bool(line_strengths and line_strengths.issubset(salt_strengths))
        seen_ids.add(m["med_id"])
        matched.append(
            {
                "med_id": m["med_id"],
                "matched_term": hit_word.upper() if hit_word else m["generic_salt"],
                "match_confidence": "close" if strength_ok else "confirm_strength",
                "strength_confirmed": strength_ok,
                "match_score": round(score, 1),
                "generic_salt": m["generic_salt"],
                "common_brands": m["common_brands"],
                "dosage_form": m["dosage_form"],
                "pack_size": m["pack_size"],
                "jan_aushadhi_code": m["jan_aushadhi_code"],
                "jan_aushadhi_price_inr": m["jan_aushadhi_price_inr"],
                "avg_retail_brand_price_inr": m["avg_retail_brand_price_inr"],
                "savings_inr": m["savings_inr"],
                "savings_percent": m["savings_percent"],
                "availability_status": "catalog_listed_confirm_stock",
                "confirmation_notice": (
                    "Strength not detected in scan — confirm exact strength/form (e.g. tablet mg vs syrup) "
                    "with your prescribing doctor or Jan Aushadhi pharmacist before buying."
                    if not strength_ok
                    else "Verify exact salt and strength with your prescribing doctor or pharmacist before switching."
                ),
            }
        )

    # Sum only strength-confirmed items automatically so mutually-exclusive strengths (500mg + 650mg + syrup)
    # are never double-counted in the default plan cost delta.
    billable = [x for x in matched if x.get("strength_confirmed", True)]
    total_retail = round(sum(x["avg_retail_brand_price_inr"] or 0.0 for x in billable), 2)
    total_ja = round(sum(x["jan_aushadhi_price_inr"] or 0.0 for x in billable), 2)
    return {
        "matches": matched,
        "total_retail_inr": total_retail,
        "total_jan_aushadhi_inr": total_ja,
        "total_savings_inr": round(total_retail - total_ja, 2),
        "savings_percent": round(100.0 * (total_retail - total_ja) / total_retail, 1) if total_retail > 0 else 0.0,
    }


def _match_lab_tests(
    text: str,
    lat: float | None = None,
    lng: float | None = None,
    extra_tests: list[str] | None = None,
) -> dict[str, Any]:
    """Match prescribed tests against Bhopal Dr. Lal PathLabs demo pricing."""
    prices = load_lab_test_prices()
    labs_by_id = {lb["lab_id"]: lb for lb in load_diagnostic_labs()}
    haystack = ((text or "") + "\n" + "\n".join(extra_tests or [])).lower()

    # Group prices by canonical test_name
    by_test: dict[str, list[dict[str, Any]]] = {}
    for p in prices:
        by_test.setdefault(p["test_name"], []).append(p)

    # Also normalize x-ray/xray variants so "Chest Xray" matches catalog cleanly
    haystack_norm = re.sub(r"x[\s-]?ray", "x-ray", haystack)
    matched_names_low: set[str] = set()
    matched_tests: list[dict[str, Any]] = []
    for t_name, options in by_test.items():
        t_low = t_name.lower()
        acronym_m = re.search(r"\(([^)]+)\)", t_name)
        cands = [t_low]
        if acronym_m:
            ac = acronym_m.group(1).strip().lower()
            if len(ac) >= 3:
                cands.append(ac)
        # Also allow base name before parentheses (e.g. "vitamin d", "complete blood count")
        base_name = re.sub(r"\([^)]*\)", "", t_low).strip()
        if len(base_name) >= 5:
            cands.append(base_name)

        hit = False
        for cand in cands:
            c_norm = re.sub(r"x[\s-]?ray", "x-ray", cand)
            if re.search(rf"\b{re.escape(c_norm)}\b", haystack_norm):
                hit = True
                break
        if not hit:
            continue
        matched_names_low.add(t_low)

        # Pick cheapest or nearest option
        enriched_opts = []
        for opt in options:
            lb = labs_by_id.get(opt["lab_id"])
            dist = None
            if lat is not None and lng is not None and lb and lb["latitude"] is not None and lb["longitude"] is not None:
                dist = haversine_km(lat, lng, lb["latitude"], lb["longitude"])
            enriched_opts.append(
                {
                    **opt,
                    "lab_name": lb["name"] if lb else opt["lab_id"],
                    "lab_address": lb["address"] if lb else None,
                    "distance_km": dist,
                }
            )
        enriched_opts.sort(key=lambda x: (x["distance_km"] if x["distance_km"] is not None else 9999.0, x["lab_price_inr"] or 1e9))
        best = enriched_opts[0]
        matched_tests.append(
            {
                "test_name": t_name,
                "category": best["category"],
                "recommended_lab_id": best["lab_id"],
                "recommended_lab_name": best["lab_name"],
                "distance_km": best["distance_km"],
                "lab_price_inr": best["lab_price_inr"],
                "avg_hospital_price_inr": best["avg_hospital_price_inr"],
                "savings_inr": best["savings_inr"],
                "fasting_required": best["fasting_required"],
                "alternatives_count": len(enriched_opts),
            }
        )

    # Detect uncataloged recommended tests (e.g. "Xray abdomen") without faking unrelated prices
    mentioned_not_in_catalog: list[str] = []
    haystack_compact = re.sub(r"[^a-z0-9]+", "", haystack)
    extra_patterns = [
        (r"x-?ray\s*abdomen|abdominal\s*x-?ray|xrayabdomen", "X-Ray Abdomen"),
        (r"x-?ray\s*knee|knee\s*x-?ray|xrayknee", "X-Ray Knee"),
        (r"x-?ray\s*spine|spine\s*x-?ray", "X-Ray Spine"),
        (r"colonoscopy", "Colonoscopy"),
        (r"endoscopy", "Endoscopy"),
        (r"biopsy", "Biopsy"),
    ]
    for pat, label in extra_patterns:
        if (re.search(pat, haystack_norm) or re.search(pat, haystack_compact)) and label.lower() not in matched_names_low:
            if label not in mentioned_not_in_catalog:
                mentioned_not_in_catalog.append(label)

    total_hosp = round(sum(t["avg_hospital_price_inr"] or 0.0 for t in matched_tests), 2)
    total_lab = round(sum(t["lab_price_inr"] or 0.0 for t in matched_tests), 2)
    return {
        "matches": matched_tests,
        "mentioned_tests_not_in_catalog": mentioned_not_in_catalog,
        "total_hospital_price_inr": total_hosp,
        "total_lab_price_inr": total_lab,
        "total_savings_inr": round(total_hosp - total_lab, 2),
        "savings_percent": round(100.0 * (total_hosp - total_lab) / total_hosp, 1) if total_hosp > 0 else 0.0,
    }


def _nearest_jan_aushadhi_stores(lat: float | None, lng: float | None, limit: int = 3) -> list[dict[str, Any]]:
    stores = load_jan_aushadhi_stores()
    enriched = []
    for s in stores:
        dist = None
        if lat is not None and lng is not None and s["latitude"] is not None and s["longitude"] is not None:
            dist = haversine_km(lat, lng, s["latitude"], s["longitude"])
        enriched.append({**s, "distance_km": dist})
    if lat is not None and lng is not None:
        enriched.sort(key=lambda x: x["distance_km"] if x["distance_km"] is not None else 9999.0)
    return enriched[:limit]


def analyze_document(
    file_bytes: bytes,
    filename: str = "document.png",
    record_type: str = "prescription",
    member_id: str | None = None,
    lang: str = "en",
    lat: float | None = None,
    lng: float | None = None,
    allow_cloud_vision: bool = False,
    allow_cloud_ai: bool = False,
    llm_client: LLMClient | None = None,
) -> dict[str, Any]:
    """Run local RapidOCR (+ opt-in Gemini/OpenRouter Vision fallback) & full AI enrichment."""
    t0 = time.perf_counter()
    img_array, png_bytes, mime_type, pdf_page_count = _bytes_to_rgb_array(file_bytes, filename=filename)

    ocr_engine = _get_rapidocr()
    lines: list[str] = []
    scores: list[float] = []
    engine_used = "rapidocr_local" if ocr_engine is not None else "ocr_unavailable"
    warnings: list[str] = []
    if pdf_page_count > 1:
        warnings.append(
            f"PDF has {pdf_page_count} pages; only page 1 was processed. Upload remaining pages separately if needed."
        )

    if ocr_engine is not None:
        result, _ = ocr_engine(img_array)
        if result:
            # Cluster OCR boxes on the same horizontal row using adaptive bbox-height threshold
            boxes: list[tuple[float, float, float, str, float]] = []
            heights: list[float] = []
            for item in result:
                if isinstance(item, (list, tuple)) and len(item) >= 2 and item[1]:
                    txt = str(item[1]).strip()
                    bbox = item[0]
                    ys = [pt[1] for pt in bbox] if bbox else [0.0]
                    y_c = sum(ys) / len(ys)
                    box_h = (max(ys) - min(ys)) if len(ys) >= 2 else 20.0
                    x_c = min(pt[0] for pt in bbox) if bbox else 0.0
                    sc = float(item[2]) if len(item) >= 3 and isinstance(item[2], (int, float)) else 0.0
                    boxes.append((y_c, x_c, box_h, txt, sc))
                    heights.append(box_h)
                    scores.append(sc)
            heights.sort()
            median_h = heights[len(heights) // 2] if heights else 24.0
            row_tol = max(8.0, median_h * 0.65)
            boxes.sort(key=lambda b: (b[0], b[1]))
            rows: list[list[tuple[float, float, float, str, float]]] = []
            for b in boxes:
                if rows and abs(b[0] - rows[-1][0][0]) <= row_tol:
                    rows[-1].append(b)
                else:
                    rows.append([b])
            for row in rows:
                row.sort(key=lambda b: b[1])
                lines.append("  ".join(b[3] for b in row))
    else:
        warnings.append(f"Local RapidOCR unavailable: {_OCR_LOAD_ERROR}")

    raw_text = "\n".join(lines)
    avg_conf = round(sum(scores) / len(scores), 3) if scores else 0.0
    garbled = _has_garbled_ocr(lines)
    low_quality = (len(raw_text.strip()) < 20) or (scores and avg_conf < 0.72) or garbled or (ocr_engine is None)

    vision_extra_meds: list[str] = []
    vision_extra_tests: list[str] = []
    vision_billed_items: list[dict[str, Any]] = []

    # Opt-in privacy-controlled cloud vision fallback (Gemini -> OpenRouter)
    vision_updated_text = False
    if low_quality:
        warnings.append(
            "Some lines look compressed, blurry, or handwritten (phone-photo glare can miss text even with high OCR confidence). "
            if garbled
            else "Low OCR text/confidence detected (possible blurry or handwritten scan). "
            "Enable opt-in cloud vision fallback (Gemini/OpenRouter) or upload a clearer photo."
        )
        if garbled:
            warnings[-1] += "Enable opt-in cloud vision fallback (Gemini/OpenRouter) for full findings and handwritten notes."
        if allow_cloud_vision and llm_client is not None:
            vis = llm_client.extract_document_vision(png_bytes, mime_type=mime_type)
            if vis:
                engine_used = str(vis.get("_provider", "cloud_vision_fallback"))
                vis_text = str(vis.get("raw_text", "")).strip()
                if vis_text:
                    raw_text = vis_text if len(vis_text) > len(raw_text) else raw_text + "\n" + vis_text
                    vision_updated_text = True
                vision_extra_meds = [
                    str(m.get("name", "")).strip() for m in vis.get("medicines", []) if isinstance(m, dict) and m.get("name")
                ]
                vision_extra_tests = [str(t).strip() for t in vis.get("tests", []) if t]
                vision_billed_items = [
                    b for b in vis.get("billed_items", []) if isinstance(b, dict) and b.get("item_name") and b.get("billed_inr")
                ]
                warnings.append(f"Used opt-in cloud vision fallback ({engine_used}).")

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    med_results = _match_medicines(raw_text, extra_names=vision_extra_meds)
    lab_results = _match_lab_tests(raw_text, lat=lat, lng=lng, extra_tests=vision_extra_tests)
    nearest_stores = _nearest_jan_aushadhi_stores(lat=lat, lng=lng, limit=3)

    summary_llm = llm_client if allow_cloud_ai else None
    report_summary = (
        summarize_lab_report(raw_text, lang=lang, llm_client=summary_llm)
        if record_type == "lab_report"
        else None
    )
    used_cloud_summary = bool(
        report_summary
        and report_summary.get("summary_engine")
        not in {"deterministic_template", "narrative_section_extractor", "deterministic_offline"}
    )
    if engine_used == "rapidocr_local":
        privacy_mode = "local_ocr_plus_cloud_summary" if used_cloud_summary else "local_on_device"
    elif engine_used == "ocr_unavailable":
        privacy_mode = "ocr_unavailable"
    else:
        privacy_mode = "opt_in_cloud_vision"
    bill_audit = (
        audit_bill_items(ocr_text=raw_text, line_items=vision_billed_items or None)
        if record_type == "bill"
        else None
    )

    total_retail_and_hosp = round(med_results["total_retail_inr"] + lab_results["total_hospital_price_inr"], 2)
    total_generic_and_lab = round(med_results["total_jan_aushadhi_inr"] + lab_results["total_lab_price_inr"], 2)
    total_savings = round(med_results["total_savings_inr"] + lab_results["total_savings_inr"], 2)

    # Simulated FHIR DocumentReference bundle
    fhir_bundle = {
        "resourceType": "DocumentReference",
        "status": "current",
        "type": {"text": record_type},
        "subject": {"reference": f"Member/{member_id}" if member_id else "anonymous"},
        "date": datetime.now(timezone.utc).isoformat(),
        "description": f"Extracted via {engine_used} (Simulated local bundle — not synced live)",
        "extractedMedicinesCount": len(med_results["matches"]),
        "extractedTestsCount": len(lab_results["matches"]),
    }

    return {
        "record_type": record_type,
        "ocr_engine_used": engine_used,
        "privacy_mode": privacy_mode,
        "processing_time_ms": elapsed_ms,
        "ocr_avg_confidence": avg_conf,
        "low_quality_warning": bool(low_quality),
        "raw_text": raw_text,
        "extracted_lines": (
            [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
            if vision_updated_text
            else (lines if lines else [ln for ln in raw_text.splitlines() if ln.strip()])
        ),
        "warnings": warnings,
        "myth_check": detect_health_myths(raw_text, lang=lang),
        "jan_aushadhi": med_results,
        "nearest_jan_aushadhi_stores": nearest_stores,
        "lab_savings": lab_results,
        "report_summary": report_summary,
        "bill_overcharge_audit": bill_audit,
        "plan_cost_delta": {
            "retail_and_hospital_est_inr": total_retail_and_hosp,
            "optimized_generic_and_lab_est_inr": total_generic_and_lab,
            "estimated_total_savings_inr": total_savings,
            "add_medicines_inr": med_results["total_jan_aushadhi_inr"],
            "add_diagnostics_inr": lab_results["total_lab_price_inr"],
        },
        "fhir_like_bundle": fhir_bundle,
        "source": "synthetic_demo",
        "data_status": "synthetic",
        "disclaimer": (
            "OCR extractions and generic/lab matches are unconfirmed candidates based on "
            "synthetic/public demo prices. Confirm any medicine or treatment change with a "
            "qualified doctor or pharmacist."
        ),
    }
