"""Multilingual (EN + HI + Hinglish) AI Healthcare Navigation Chatbot & Journey Planner.

Orchestrates all AI/ML phases cleanly in a deterministic-first safety order:
1. Emergency red-flag short circuit (108 / Emergency tab)
2. Health myth & unsafe-advice detection
3. Policy / ABHA coverage check (explicitly states ABHA != insurance!)
4. Safe OTC-free home remedy -> specialty routing (Phase 2)
5. Bhopal hospital ranking + ML itemized cost estimates (Phase 1 + data_loader)
6. Personalized 5-step healthcare journey + My Plans update action payload
7. Optional Groq -> OpenRouter phrasing polish (strictly grounded in tool results;
   full offline fallback works seamlessly if API keys or Wi-Fi are unavailable!).
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

from ai.cost_predictor import predict_cost
from ai.data_loader import haversine_km, load_ambulances, load_hospitals, load_insurance_rules, rank_hospitals
from ai.llm_client import LLMClient
from ai.policy_calculator import compare_hospitals_with_policies, infer_policy_ids_from_text
from ai.report_guard import detect_health_myths
from ai.symptom_router import (
    NON_DIAGNOSIS_DISCLAIMER_EN,
    NON_DIAGNOSIS_DISCLAIMER_HI,
    detect_language,
    route_symptom,
)

ABHA_CLARIFICATION_EN = (
    "ABHA (Ayushman Bharat Health Account) is a digital health record ID — NOT health "
    "insurance. It does not pay medical bills, though it helps store and share reports "
    "paperlessly."
)
ABHA_CLARIFICATION_HI = (
    "ABHA (आयुष्मान भारत हेल्थ अकाउंट) एक डिजिटल स्वास्थ्य रिकॉर्ड आईडी है — यह स्वास्थ्य "
    "बीमा नहीं है। यह अस्पताल का बिल नहीं भरता, बल्कि रिपोर्ट को डिजिटल रूप से सुरक्षित और साझा करने में मदद करता है।"
)

_POLICY_TRIGGER_RE = re.compile(
    r"\b(abha|ayushman|pm-?jay|pmjay|cghs|lic|bhel|policybazaar|policy|insurance|cover|covered|coverage|cashless|bima)\b|बीमा|आयुष्मान|कवर|पॉलिसी|आभा|एबीएचए",
    re.IGNORECASE,
)
_UNSAFE_DIAGNOSIS_RE = re.compile(
    r"\b(you definitely have|confirmed diagnosis|i diagnose you with|you are diagnosed with|take \d+\s*mg)\b",
    re.IGNORECASE,
)
_PLAN_TRIGGER_RE = re.compile(
    r"\b(add to plan|add this|update plan|book|save plan|select hospital|प्लान में जोड़|योजना में जोड़)\b",
    re.IGNORECASE,
)
_CANONICAL_SPECIALTIES = {
    "general medicine": "General Medicine",
    "general": "General Medicine",
    "emergency medicine": "Emergency Medicine",
    "emergency": "Emergency Medicine",
    "general surgery": "General Surgery",
    "dentistry": "Dentistry",
    "dental": "Dentistry",
    "pulmonology": "Pulmonology",
    "ophthalmology": "Ophthalmology",
    "dermatology": "Dermatology",
    "psychiatry": "Psychiatry",
    "urology": "Urology",
    "orthopedics": "Orthopedics",
    "cardiology": "Cardiology",
    "ent": "ENT",
    "gastroenterology": "Gastroenterology",
    "gynecology": "Gynecology",
    "neurology": "Neurology",
    "nephrology": "Nephrology",
    "oncology": "Oncology",
    "pediatrics": "Pediatrics",
}


_PROCEDURE_SPECIALTY_PATTERNS: list[tuple[str, str]] = [
    (r"\b(knee|joint|bone|spine|fracture|hip\s+replacement|orthop(?:a?edic|a?edics)?|ligament|acl|घुटन|हड्डी|जोड़)\b", "Orthopedics"),
    (r"\b(heart|cardiac|cardio|angioplasty|bypass|stent|pacemaker|ecg|echo|दिल|हृदय)\b", "Cardiology"),
    (r"\b(cataract|eye|retina|glaucoma|lasik|ophthalm|आंख|मोतियाबिंद)\b", "Ophthalmology"),
    (r"\b(delivery|c-?section|pregnancy|maternity|gynec|uterus|ovary|fibroid|गर्भ|प्रसव)\b", "Gynecology"),
    (r"\b(kidney|dialysis|renal|nephro|किडनी|गुर्दा)\b", "Nephrology"),
    (r"\b(urine|urinary|prostate|kidney\s+stone|urol|मूत्र|पथरी)\b", "Urology"),
    (r"\b(tooth|dental|dentist|root\s+canal|braces|gum|दांत)\b", "Dentistry"),
    (r"\b(skin|eczema|psoriasis|acne|dermat|rash|त्वचा)\b", "Dermatology"),
    (r"\b(brain|neuro|migraine|epilepsy|seizure|parkinson|मस्तिष्क)\b", "Neurology"),
    (r"\b(stomach|gastro|ulcer|endoscopy|colonoscopy|liver|jaundice|acidity|पेट|लिवर)\b", "Gastroenterology"),
    (r"\b(lung|pulmon|asthma|copd|pneumonia|bronchitis|फेफड़|दमा)\b", "Pulmonology"),
    (r"\b(ear|nose|throat|sinus|tonsil|\bent\b|कान|नाक|गला)\b", "ENT"),
    (r"\b(cancer|tumor|chemo|radiation|oncol|biopsy|कैंसर)\b", "Oncology"),
    (r"\b(child|pediat|infant|baby|newborn|बच्चे|शिशु)\b", "Pediatrics"),
    (r"\b(mental|depression|anxiety|psychiat|therapy|मानसिक|अवसाद)\b", "Psychiatry"),
    (r"\b(hernia|appendix|appendectomy|gallbladder|piles|laparoscop|general\s+surgery|हर्निया|अपेंडिक्स)\b", "General Surgery"),
]


def _normalize_specialty(raw: Any) -> str:
    if not isinstance(raw, str):
        return "General Medicine"
    return _CANONICAL_SPECIALTIES.get(raw.strip().lower(), "General Medicine")


def _infer_specialty_from_text(message: str) -> str | None:
    for pat, spec in _PROCEDURE_SPECIALTY_PATTERNS:
        if re.search(pat, message or "", re.I):
            return spec
    return None


def _build_emergency_response(
    *,
    reply_text: str,
    lang: str,
    sym: dict[str, Any],
    myth: dict[str, Any],
    lat: float | None,
    lng: float | None,
    llm_engine: str,
    disclaimer: str,
) -> dict[str, Any]:
    er_candidates = [h for h in load_hospitals() if h.get("emergency_available")]
    er_hospitals: list[dict[str, Any]] = []
    for h in er_candidates:
        dist = (
            haversine_km(lat, lng, h["latitude"], h["longitude"])
            if (lat is not None and lng is not None and h["latitude"] is not None and h["longitude"] is not None)
            else None
        )
        maps_url = (
            f"https://www.google.com/maps/search/?api=1&query={h['latitude']},{h['longitude']}"
            if (h["latitude"] is not None and h["longitude"] is not None)
            else None
        )
        er_hospitals.append(
            {
                **h,
                "distance_km": dist,
                "distance_method": "haversine_straight_line" if dist is not None else None,
                "maps_url": maps_url,
                "app_link": f"/hospitals/{h['hospital_id']}",
            }
        )
    if lat is not None and lng is not None:
        er_hospitals.sort(key=lambda x: x["distance_km"] if x["distance_km"] is not None else 9999.0)
    er_hospitals = er_hospitals[:3]
    ambulances = load_ambulances()[:3]
    clean_reply = reply_text.strip()
    return {
        "reply_text": clean_reply if clean_reply.startswith("🚨") else f"🚨 {clean_reply}",
        "lang": lang,
        "is_emergency": True,
        "emergency_helpline": sym.get("emergency_helpline", "108"),
        "symptom_routing": sym,
        "myth_warning": myth if myth["flagged"] else None,
        "suggested_hospitals": er_hospitals,
        "ambulances": ambulances,
        "coverage_summary": None,
        "journey_steps": [],
        "action_links": [{"label": "Open Emergency Tab", "route": "/emergency"}, {"label": "Call 108", "route": "tel:108"}],
        "plan_update_payload": None,
        "llm_engine": llm_engine,
        "disclaimer": disclaimer,
    }


def _check_policy_coverage(
    message: str,
    member_policies: list[str] | None,
    specialty: str | None,
    treatment_type: str = "opd",
    lang: str = "en",
) -> dict[str, Any]:
    rules = load_insurance_rules()
    msg_low = message.lower()
    mentioned_abha = bool(re.search(r"\babha\b|आभा|एबीएचए", msg_low, re.IGNORECASE))

    active_ids = set(member_policies or [])
    if not active_ids:
        # Infer from query mentions if caller didn't pass profile policies
        if "pm-jay" in msg_low or "pmjay" in msg_low or "ayushman" in msg_low or "आयुष्मान" in msg_low:
            active_ids.add("pmjay_demo")
        if "cghs" in msg_low:
            active_ids.add("cghs_demo")
        if "bhel" in msg_low:
            active_ids.add("bhel_demo")
        if "lic" in msg_low:
            active_ids.add("lic_health_demo")
        if "policybazaar" in msg_low or "private" in msg_low:
            active_ids.add("private_floater_demo")
        if not active_ids:
            active_ids = {"pmjay_demo", "lic_health_demo", "private_floater_demo"}

    results: list[dict[str, Any]] = []
    spec_low = (specialty or "").lower()
    is_opd = treatment_type in {"opd", "consultation"}

    for rule in rules:
        pid = rule["plan_id"]
        if pid == "abha_id":
            if mentioned_abha or "abha_id" in active_ids:
                results.append(
                    {
                        "plan_id": pid,
                        "plan_name": rule["plan_name"],
                        "is_insurance": False,
                        "covered": False,
                        "reason": ABHA_CLARIFICATION_HI if lang == "hi" else ABHA_CLARIFICATION_EN,
                    }
                )
            continue
        if pid not in active_ids:
            continue
        cats = {c.lower() for c in rule.get("covered_categories", [])}
        cat_ok = (not spec_low) or (spec_low in cats) or (spec_low == "general" and "general medicine" in cats)
        if is_opd and not rule.get("covers_opd"):
            status = "likely_not_covered"
            reason = (
                f"{rule['plan_name']}: OPD परामर्श सामान्यतः कवर नहीं है (केवल अस्पताल में भर्ती/सर्वेक्षित पैकेज)।"
                if lang == "hi"
                else f"{rule['plan_name']}: Routine OPD is typically NOT covered (hospitalization/packages only)."
            )
        elif cat_ok:
            status = "likely_covered"
            reason = (
                f"{rule['plan_name']}: संभावित रूप से कवर (नियम आधारित डेमो जांच; वार्षिक सीमा ₹{rule['annual_limit_inr'] or 'लागू नियमानुसार'})।"
                if lang == "hi"
                else f"{rule['plan_name']}: Likely covered under demo rules (annual limit ₹{rule['annual_limit_inr'] or 'per entitlement'}; verify active policy & empanelment)."
            )
        else:
            status = "cannot_determine"
            reason = (
                f"{rule['plan_name']}: {specialty} के लिए डेमो नियम स्पष्ट नहीं — बीमा प्रदाता से पुष्टि करें।"
                if lang == "hi"
                else f"{rule['plan_name']}: Coverage for {specialty} is not listed in demo rules — verify with insurer."
            )
        results.append(
            {
                "plan_id": pid,
                "plan_name": rule["plan_name"],
                "is_insurance": True,
                "coverage_status": status,
                "copay_percent": rule.get("copay_percent"),
                "room_rent_limit": rule.get("room_rent_limit"),
                "reason": reason,
            }
        )

    return {
        "mentioned_abha": mentioned_abha,
        "abha_clarification": (ABHA_CLARIFICATION_HI if lang == "hi" else ABHA_CLARIFICATION_EN) if mentioned_abha else None,
        "checks": results,
        "disclaimer": (
            "Demo rule lookup only — not a claim guarantee or pre-authorization. "
            "No live insurer or PM-JAY API is called."
        ),
    }


def _build_journey(
    specialty: str,
    top_hospital: dict[str, Any] | None,
    lang: str,
    safe_remedy: str | None,
) -> list[dict[str, Any]]:
    followup_date = (datetime.now(timezone.utc) + timedelta(days=7)).strftime("%Y-%m-%d")
    hosp_name = top_hospital["name"] if top_hospital else ("योग्य अस्पताल" if lang == "hi" else "suitable hospital")
    est_cost = top_hospital.get("expected_cost_inr") if top_hospital else None
    cost_str = f" (₹{int(est_cost)})" if est_cost is not None else ""

    if lang == "hi":
        return [
            {"step": 1, "title": "सुरक्षित प्रारंभिक देखभाल", "detail": safe_remedy or "आराम करें और लक्षणों पर नज़र रखें।", "type": "self_care"},
            {"step": 2, "title": f"{specialty} विशेषज्ञ से परामर्श", "detail": f"चयनित प्राथमिकता अनुसार {hosp_name}{cost_str} में OPD बुक करें।", "type": "appointment"},
            {"step": 3, "title": "लैब टेस्ट पर बचत", "detail": "यदि डॉक्टर टेस्ट लिखें, तो अस्पताल की जगह नज़दीकी स्वतंत्र लैब (जैसे Dr. Lal PathLabs) के दर जांचें।", "type": "diagnostics"},
            {"step": 4, "title": "जन औषधि जेनेरिक विकल्प", "detail": "प्रिस्क्रिप्शन अपलोड कर Jan Aushadhi Kendra के संभावित जेनेरिक दाम देखें (डॉक्टर/फार्मासिस्ट से पुष्टि करें)।", "type": "pharmacy"},
            {"step": 5, "title": "फॉलो-अप रिमाइंडर", "detail": f"यदि लक्षण ठीक न हों तो {followup_date} तक दोबारा जांच की याद सेट करें।", "type": "reminder", "suggested_date": followup_date},
        ]
    return [
        {"step": 1, "title": "Safe Interim Comfort Care", "detail": safe_remedy or "Rest and monitor your symptoms.", "type": "self_care"},
        {"step": 2, "title": f"Consult a {specialty} Specialist", "detail": f"Consider {hosp_name}{cost_str} (best match for selected preferences).", "type": "appointment"},
        {"step": 3, "title": "Save on Diagnostics", "detail": "If tests are prescribed, compare nearby independent lab prices before paying hospital rates.", "type": "diagnostics"},
        {"step": 4, "title": "Check Jan Aushadhi Generics", "detail": "Upload your prescription to compare retail vs. Jan Aushadhi Kendra prices (verify with pharmacist).", "type": "pharmacy"},
        {"step": 5, "title": "Follow-Up Reminder", "detail": f"Set a follow-up check-in around {followup_date} if symptoms persist.", "type": "reminder", "suggested_date": followup_date},
    ]


def handle_chat(
    message: str,
    member_id: str | None = None,
    lang: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    preference: str = "balanced",
    member_policies: list[str] | None = None,
    llm_client: LLMClient | None = None,
) -> dict[str, Any]:
    """Handle one conversational turn returning rich structured cards + safe text."""
    detected_lang = detect_language(message, preferred=lang if lang in {"en", "hi"} else None)
    disclaimer = NON_DIAGNOSIS_DISCLAIMER_HI if detected_lang == "hi" else NON_DIAGNOSIS_DISCLAIMER_EN

    # 1. Symptom routing & strict red-flag priority
    sym = route_symptom(message, preferred_lang=detected_lang)

    # 2. Health myth / unsafe remedy detection
    myth = detect_health_myths(message, lang=detected_lang)

    # 3. Emergency short-circuit (sort nearest-first when GPS supplied & attach maps_url)
    if sym["is_emergency_red_flag"]:
        return _build_emergency_response(
            reply_text=sym["red_flag_warning"] or sym["safe_home_remedy"] or "Call 108 immediately.",
            lang=detected_lang,
            sym=sym,
            myth=myth,
            lat=lat,
            lng=lng,
            llm_engine="deterministic_emergency_guard",
            disclaimer=disclaimer,
        )

    # 4. Infer treatment type, room tier, and active single/multiple policies
    inferred_tx_type = "opd"
    inferred_room = "opd"
    if re.search(r"\b(surgery|operation|operate|knee replacement|cataract|angioplasty|सर्जरी|ऑपरेशन)\b", message, re.I):
        inferred_tx_type = "surgery"
        inferred_room = "semi_private"
    elif re.search(r"\b(ipd|inpatient|hospitali[sz]ation|admit|admission|ward|भर्ती)\b", message, re.I):
        inferred_tx_type = "ipd"
        inferred_room = "semi_private"
    if re.search(r"\b(private\s+room|single\s+room)\b", message, re.I) and inferred_tx_type != "opd":
        inferred_room = "private"
    elif re.search(r"\b(general\s+ward)\b", message, re.I) and inferred_tx_type != "opd":
        inferred_room = "general_ward"

    mentioned_policies = infer_policy_ids_from_text(message)
    effective_policies: list[str] = []
    for pid in list(member_policies or []) + mentioned_policies:
        if pid and pid not in effective_policies:
            effective_policies.append(pid)

    # 5. Hospital ranking + ML cost predictions + post-policy comparison
    specialty = sym.get("recommended_specialty")
    if sym["routing_status"] != "matched" or not specialty:
        inferred_spec = _infer_specialty_from_text(message)
        specialty = inferred_spec or specialty or "General Medicine"
        if inferred_spec and sym["routing_status"] != "matched":
            sym = {
                **sym,
                "recommended_specialty": inferred_spec,
                "hospital_search_specialty": inferred_spec,
            }
    suggested_hospitals: list[dict[str, Any]] = []
    hospital_comparison: dict[str, Any] | None = None
    wants_hospitals = sym["routing_status"] == "matched" or re.search(
        r"\b(hospital|doctor|clinic|compare|cost|feature|policy|insurance|pm-?jay|ayushman|cghs|lic|bhel|bhopal|अस्पताल|डॉक्टर|तुलना|खर्च)\b",
        message,
        re.I,
    )
    if wants_hospitals:
        active_scheme_hint = (
            "PM-JAY" if "pmjay_demo" in effective_policies else (
                "CGHS" if "cghs_demo" in effective_policies else (
                    "BHEL" if "bhel_demo" in effective_policies else None
                )
            )
        )
        suggested_hospitals = rank_hospitals(
            specialty=specialty,
            lat=lat,
            lng=lng,
            preference=preference,
            scheme=active_scheme_hint,
            limit=3,
            cost_estimator=predict_cost,
        )
        hospital_comparison = compare_hospitals_with_policies(
            specialty=specialty,
            treatment_type=inferred_tx_type,
            room_category=inferred_room,
            plan_ids=effective_policies,
            lat=lat,
            lng=lng,
            preference="lowest_net_cost" if effective_policies else ("nearest" if preference == "nearest" else "lowest_net_cost"),
            include_addons=True,
            limit=15,
        )
        comp_by_id = {c["hospital_id"]: c for c in hospital_comparison["hospitals"]}
        hospital_comparison["hospitals"] = hospital_comparison["hospitals"][:6]
        hospital_comparison["comparison_count"] = len(hospital_comparison["hospitals"])
        enriched_suggested: list[dict[str, Any]] = []
        for h in suggested_hospitals:
            c = comp_by_id.get(h["hospital_id"])
            if c:
                enriched_suggested.append(
                    {
                        **h,
                        "gross_expected_inr": c["gross_expected_inr"],
                        "net_expected_inr": c["net_expected_inr"],
                        "total_covered_inr": c["total_covered_inr"],
                        "coverage_percent": c["coverage_percent"],
                        "applied_policies": c["applied_policies"],
                        "room_warnings": c["room_warnings"],
                        "gross_low_inr": c["gross_low_inr"],
                        "gross_high_inr": c["gross_high_inr"],
                    }
                )
            else:
                enriched_suggested.append(h)
        suggested_hospitals = enriched_suggested

    # 6. Policy / ABHA coverage check
    coverage_summary = None
    if _POLICY_TRIGGER_RE.search(message) or effective_policies:
        if _POLICY_TRIGGER_RE.search(message):
            coverage_summary = _check_policy_coverage(
                message=message,
                member_policies=effective_policies or None,
                specialty=specialty,
                treatment_type=inferred_tx_type,
                lang=detected_lang,
            )

    # 6. Personalized 5-step journey (also generated for direct specialty/cost/surgery queries)
    top_hosp = suggested_hospitals[0] if suggested_hospitals else None
    journey = (
        _build_journey(specialty, top_hosp, detected_lang, sym.get("safe_home_remedy"))
        if (sym["routing_status"] == "matched" or (top_hosp and wants_hospitals))
        else []
    )

    # 7. Action links & optional My Plans payload
    action_links: list[dict[str, str]] = []
    plan_payload = None
    if top_hosp:
        action_links.append({"label": f"View {top_hosp['name']}", "route": top_hosp["app_link"]})
        if top_hosp.get("maps_url"):
            action_links.append({"label": "Open in Google Maps", "route": top_hosp["maps_url"]})
        if _PLAN_TRIGGER_RE.search(message) or sym["routing_status"] == "matched":
            plan_payload = {
                "ready_to_add": bool(_PLAN_TRIGGER_RE.search(message)),
                "member_id": member_id,
                "hospital_id": top_hosp["hospital_id"],
                "hospital_name": top_hosp["name"],
                "specialty": specialty,
                "estimated_opd_cost": top_hosp.get("estimated_opd_cost"),
                "app_link": top_hosp["app_link"],
                "maps_url": top_hosp.get("maps_url"),
            }

    # 8. Compose safe deterministic base reply
    parts: list[str] = []
    if myth["flagged"]:
        parts.append(f"⚠️ {myth['flags'][0]['warning']}")
    if sym.get("safe_home_remedy") and (sym["routing_status"] == "matched" or not coverage_summary):
        parts.append(sym["safe_home_remedy"])
    if top_hosp:
        dist_txt = (
            (f", ~{top_hosp['distance_km']} किमी" if detected_lang == "hi" else f", ~{top_hosp['distance_km']} km")
            if top_hosp.get("distance_km") is not None
            else ""
        )
        display_gross = (
            top_hosp.get("gross_expected_inr")
            if top_hosp.get("gross_expected_inr") is not None
            else top_hosp.get("expected_cost_inr")
        )
        cost_txt = f"₹{int(display_gross):,}" if display_gross is not None else "N/A"
        net_note = ""
        if effective_policies and top_hosp.get("net_expected_inr") is not None and top_hosp.get("gross_expected_inr") is not None:
            net_note = (
                f" | पॉलिसी के बाद अनुमानित खर्च: ₹{int(top_hosp['net_expected_inr']):,} (पहले ₹{int(top_hosp['gross_expected_inr']):,})"
                if detected_lang == "hi"
                else f" | est. after selected policies: ₹{int(top_hosp['net_expected_inr']):,} (gross ₹{int(top_hosp['gross_expected_inr']):,})"
            )
        if detected_lang == "hi":
            parts.append(
                f"यदि आराम न मिले तो **{specialty}** विशेषज्ञ से मिलें। चयनित प्राथमिकता अनुसार उपयुक्त विकल्प: "
                f"**{top_hosp['name']}** (अनुमानित {inferred_tx_type.upper()}: {cost_txt}{dist_txt}{net_note})।"
            )
        else:
            parts.append(
                f"If it doesn't improve, consider a **{specialty}** specialist. Best match for selected preferences: "
                f"**{top_hosp['name']}** (indicative {inferred_tx_type.upper()}: {cost_txt}{dist_txt}{net_note})."
            )
    if coverage_summary and coverage_summary.get("abha_clarification"):
        parts.append(coverage_summary["abha_clarification"])
    if coverage_summary and coverage_summary.get("checks"):
        ins_lines = [c["reason"] for c in coverage_summary["checks"] if c.get("is_insurance")]
        if ins_lines:
            parts.append(" ".join(ins_lines[:2]))

    reply_text = "\n\n".join(parts)
    llm_engine = "deterministic_offline"

    # 9. Optional Groq -> OpenRouter phrasing polish & unmatched-symptom fallback
    # (never overrides deterministic red flags or invents hospitals/prices!)
    if llm_client is not None and not myth["flagged"]:
        lang_label = "natural Hindi (Devanagari)" if detected_lang == "hi" else "clear concise English"
        if sym["routing_status"] == "matched" or coverage_summary:
            polished = llm_client.complete_json(
                system_prompt=(
                    "You are ArogyaNav, a careful Indian healthcare navigation assistant. "
                    "NEVER diagnose, NEVER name, suggest, or prescribe ANY medicine or OTC drug "
                    "(no paracetamol, ibuprofen, antibiotics, antacids, etc.), NEVER invent hospital names or prices, "
                    "ALWAYS keep ABHA explained as NOT insurance if mentioned, briefly mention key red-flag "
                    "warning signs when relevant (e.g. severe/sudden pain, lower-right pain with fever/vomiting, "
                    "pregnancy bleeding, breathing trouble), and keep reply under 130 words. "
                    "Set is_potential_emergency to true ONLY if the user explicitly describes an urgent red-flag emergency "
                    "right now (severe sudden pain, pregnancy bleeding/severe pain, blood in vomit/stool, stroke signs, etc.). "
                    'Return STRICT JSON: {"reply_text": "...", "is_potential_emergency": false}.'
                ),
                user_prompt=(
                    f"User ({lang_label}): {message}\n"
                    f"Grounded safe guidance: {sym.get('safe_home_remedy')}\n"
                    f"Red-flag guidance (condense briefly if relevant): {sym.get('red_flag_warning')}\n"
                    f"Specialty: {specialty}\n"
                    f"Top hospital option: {top_hosp['name'] if top_hosp else None} | gross={top_hosp.get('gross_expected_inr') if top_hosp else None} | net_after_policies={top_hosp.get('net_expected_inr') if top_hosp else None} | policies={effective_policies}\n"
                    f"Comparison summary (name, category, gross_inr, net_after_policies_inr, facilities): {[(c['name'], c['category'], c['gross_expected_inr'], c['net_expected_inr'], c['facilities'][:3]) for c in (hospital_comparison['hospitals'][:3] if hospital_comparison else [])]}\n"
                    f"Coverage info: {coverage_summary['checks'] if coverage_summary else None}\n"
                    f"Rewrite warmly and concisely in {lang_label} keeping all facts accurate."
                ),
            )
            if polished and isinstance(polished.get("reply_text"), str) and polished["reply_text"].strip():
                provider = str(polished.get("_provider", "cloud"))
                if polished.get("is_potential_emergency") is True:
                    sym = {
                        **sym,
                        "is_emergency_red_flag": True,
                        "recommended_specialty": "Emergency Medicine",
                        "hospital_search_specialty": "Emergency",
                        "red_flag_warning": polished["reply_text"].strip(),
                        "action_hint": "open_emergency_tab",
                    }
                    return _build_emergency_response(
                        reply_text=polished["reply_text"].strip(),
                        lang=detected_lang,
                        sym=sym,
                        myth=myth,
                        lat=lat,
                        lng=lng,
                        llm_engine=f"{provider}_emergency_guard",
                        disclaimer=disclaimer,
                    )
                if _UNSAFE_DIAGNOSIS_RE.search(polished["reply_text"]):
                    llm_engine = "deterministic_safety_override"
                else:
                    reply_text = polished["reply_text"].strip()
                    llm_engine = provider
        else:
            allowed_specs = ", ".join(sorted(set(_CANONICAL_SPECIALTIES.values())))
            guided = llm_client.complete_json(
                system_prompt=(
                    "You are ArogyaNav, a careful Indian healthcare navigation assistant. "
                    "The user's message did not match the static symptom dictionary. "
                    "NEVER diagnose, NEVER name, suggest, or prescribe ANY medicine, drug, or OTC painkiller "
                    "(no ibuprofen, paracetamol, antibiotics, antacids, etc.) or dosage, "
                    "and NEVER invent hospital names or prices. "
                    "If it describes a health concern or symptom: share brief safe non-medicinal comfort guidance "
                    "(if appropriate), ask 2-3 concise clarifying questions (location, duration, and relevant red flags "
                    "like fever, vomiting, trouble breathing, or pregnancy), and recommend the safest specialty. "
                    "Set is_potential_emergency to true ONLY for urgent red-flag signs (severe sudden pain, chest pain, "
                    "breathing trouble, stroke signs, heavy bleeding, fainting, poisoning, self-harm, sudden vision loss). "
                    "Set is_health_query to false for greetings or non-medical chatter. "
                    "Keep reply_text warm and under 120 words. "
                    'Return STRICT JSON: {"reply_text": "...", "recommended_specialty": "General Medicine", '
                    '"is_health_query": true, "is_potential_emergency": false}.'
                ),
                user_prompt=(
                    f"User ({lang_label}): {message}\n"
                    f"Allowed specialties: {allowed_specs}\n"
                    f"Respond in {lang_label}."
                ),
            )
            if guided and isinstance(guided.get("reply_text"), str) and guided["reply_text"].strip():
                provider = str(guided.get("_provider", "cloud"))
                if guided.get("is_potential_emergency") is True:
                    sym = {
                        **sym,
                        "is_emergency_red_flag": True,
                        "recommended_specialty": "Emergency Medicine",
                        "hospital_search_specialty": "Emergency",
                        "red_flag_warning": guided["reply_text"].strip(),
                        "action_hint": "open_emergency_tab",
                    }
                    return _build_emergency_response(
                        reply_text=guided["reply_text"].strip(),
                        lang=detected_lang,
                        sym=sym,
                        myth=myth,
                        lat=lat,
                        lng=lng,
                        llm_engine=f"{provider}_emergency_guard",
                        disclaimer=disclaimer,
                    )
                if _UNSAFE_DIAGNOSIS_RE.search(guided["reply_text"]):
                    llm_engine = "deterministic_safety_override"
                else:
                    reply_text = guided["reply_text"].strip()
                    llm_engine = provider
                if guided.get("is_health_query") is True and not suggested_hospitals:
                    specialty = _normalize_specialty(guided.get("recommended_specialty"))
                    sym = {
                        **sym,
                        "recommended_specialty": specialty,
                        "hospital_search_specialty": specialty,
                    }
                    suggested_hospitals = rank_hospitals(
                        specialty=specialty,
                        lat=lat,
                        lng=lng,
                        preference=preference,
                        scheme=None,
                        limit=3,
                        cost_estimator=predict_cost,
                    )
                    top_hosp = suggested_hospitals[0] if suggested_hospitals else None
                    journey = _build_journey(specialty, top_hosp, detected_lang, None)
                    if top_hosp:
                        action_links.append({"label": f"View {top_hosp['name']}", "route": top_hosp["app_link"]})
                        if top_hosp.get("maps_url"):
                            action_links.append({"label": "Open in Google Maps", "route": top_hosp["maps_url"]})
                        plan_payload = {
                            "ready_to_add": bool(_PLAN_TRIGGER_RE.search(message)),
                            "member_id": member_id,
                            "hospital_id": top_hosp["hospital_id"],
                            "hospital_name": top_hosp["name"],
                            "specialty": specialty,
                            "estimated_opd_cost": top_hosp.get("estimated_opd_cost"),
                            "app_link": top_hosp["app_link"],
                            "maps_url": top_hosp.get("maps_url"),
                        }

    return {
        "reply_text": reply_text,
        "lang": detected_lang,
        "is_emergency": False,
        "emergency_helpline": "108",
        "symptom_routing": sym,
        "myth_warning": myth if myth["flagged"] else None,
        "suggested_hospitals": suggested_hospitals,
        "hospital_comparison": hospital_comparison,
        "coverage_summary": coverage_summary,
        "journey_steps": journey,
        "action_links": action_links,
        "plan_update_payload": plan_payload,
        "llm_engine": llm_engine,
        "disclaimer": disclaimer,
    }
