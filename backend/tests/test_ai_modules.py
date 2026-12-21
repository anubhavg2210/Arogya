"""Golden test suite for HackXCraft AI/ML track (Phases 1-5 + /api/chat & /api/ai/*)."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_DOCS = REPO_ROOT / "data" / "demo_docs"


def test_ai_health(client) -> None:
    resp = client.get("/api/ai/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["error"] is None
    assert body["data"]["cost_model_loaded"] is True
    assert body["data"]["cost_model_metrics"]["selected_metrics"]["total_r2"] > 0.90
    assert "groq_configured" in body["data"]["llm_and_vision"]
    assert "gemini_vision_configured" in body["data"]["llm_and_vision"]


def test_ml_cost_monotonic_and_itemized(client) -> None:
    cats = ["govt", "trust", "private", "corporate"]
    totals = []
    for cat in cats:
        resp = client.post(
            "/api/ai/cost/predict",
            json={
                "city_tier": "tier_2",
                "hospital_category": cat,
                "specialty": "Orthopedics",
                "treatment_type": "surgery",
                "room_category": "semi_private",
                "stay_days": 4,
                "num_tests": 3,
            },
        )
        assert resp.status_code == 200
        d = resp.json()["data"]
        assert d["low_inr"] <= d["expected_inr"] <= d["high_inr"]
        b = d["breakdown"]
        assert b["base_treatment_inr"] + b["diagnostics_inr"] + b["medicines_inr"] + b["followup_inr"] == d["expected_inr"]
        totals.append(d["expected_inr"])
    assert totals[0] < totals[1] < totals[2] < totals[3], f"Expected monotonic ordering, got {totals}"


def test_ml_cost_handles_aliases_and_unknown_specialty(client) -> None:
    resp = client.post(
        "/api/ai/cost/predict",
        json={
            "city_tier": 2,
            "hospital_category": "private",
            "specialty": "Dental",
            "treatment_type": "opd",
            "room_category": "General",
        },
    )
    assert resp.status_code == 200
    d = resp.json()["data"]
    assert d["normalized_inputs"]["specialty"] == "Dentistry"
    assert d["normalized_inputs"]["room_category"] == "opd"

    resp2 = client.post(
        "/api/ai/cost/predict",
        json={"city_tier": "tier_2", "specialty": "Unknown Exotic Branch", "treatment_type": "opd"},
    )
    assert resp2.status_code == 200
    d2 = resp2.json()["data"]
    assert d2["specialty_fallback_used"] is True
    assert d2["confidence_level"] == "low"


def test_symptom_router_en_hi_hinglish_and_red_flag(client) -> None:
    # 1. English cough
    r1 = client.post("/api/ai/symptoms/route", json={"message": "I have cough"}).json()["data"]
    assert r1["recommended_specialty"] == "Pulmonology"
    assert r1["is_emergency_red_flag"] is False
    assert r1["safe_home_remedy"]

    # 2. Hindi Devanagari knee pain
    r2 = client.post("/api/ai/symptoms/route", json={"message": "मेरे घुटने में दर्द है"}).json()["data"]
    assert r2["lang"] == "hi"
    assert r2["recommended_specialty"] == "Orthopedics"
    assert "घुटने" in r2["safe_home_remedy"] or "गर्म" in r2["safe_home_remedy"]

    # 3. Hinglish voice typo
    r3 = client.post("/api/ai/symptoms/route", json={"message": "mujhe khasi ho rhi hai"}).json()["data"]
    assert r3["matched_id"] == "cough"
    assert r3["recommended_specialty"] == "Pulmonology"

    # 4. Multi-symptom red-flag combo must short-circuit!
    r4 = client.post("/api/ai/symptoms/route", json={"message": "cough and chest pain"}).json()["data"]
    assert r4["is_emergency_red_flag"] is True
    assert r4["action_hint"] == "open_emergency_tab"

    # 5. Lower abdomen phrasing matches stomach_pain (Gastroenterology), not ear_pain/fallback
    r5 = client.post("/api/ai/symptoms/route", json={"message": "pain in my lower abdomen"}).json()["data"]
    assert r5["routing_status"] == "matched"
    assert r5["matched_id"] == "stomach_pain"
    assert r5["recommended_specialty"] == "Gastroenterology"
    assert "lower right" in (r5["red_flag_warning"] or "").lower()

    # 6. Unrelated phrases sharing stopwords ("pain in my arm") must not falsely match ear_pain
    r6 = client.post("/api/ai/symptoms/route", json={"message": "pain in my arm"}).json()["data"]
    assert r6["matched_id"] != "ear_pain"


def test_chat_llm_fallback_for_unmatched_symptom() -> None:
    import sys

    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from ai.chatbot import handle_chat

    class _StubLLM:
        def __init__(self, payload):
            self.payload = payload

        def complete_json(self, system_prompt, user_prompt, temperature=0.2):
            return dict(self.payload)

    # Non-emergency unmatched health query gets LLM guidance + grounded hospitals + journey
    out = handle_chat(
        "I have period cramps since morning",
        llm_client=_StubLLM(
            {
                "reply_text": "Rest with a warm water bag and stay hydrated. How long has this lasted and do you have fever or heavy bleeding?",
                "recommended_specialty": "Gynecology",
                "is_health_query": True,
                "is_potential_emergency": False,
                "_provider": "groq",
            }
        ),
    )
    assert out["llm_engine"] == "groq"
    assert out["is_emergency"] is False
    assert out["symptom_routing"]["recommended_specialty"] == "Gynecology"
    assert len(out["suggested_hospitals"]) >= 1
    assert len(out["journey_steps"]) == 5

    # LLM detecting potential emergency escalates to full 108 emergency response
    er_out = handle_chat(
        "Sudden loss of vision in my left eye",
        llm_client=_StubLLM(
            {
                "reply_text": "Sudden vision loss needs immediate emergency evaluation. Call 108 right away.",
                "recommended_specialty": "Emergency Medicine",
                "is_health_query": True,
                "is_potential_emergency": True,
                "_provider": "groq",
            }
        ),
    )
    assert er_out["is_emergency"] is True
    assert er_out["llm_engine"] == "groq_emergency_guard"
    assert len(er_out["suggested_hospitals"]) >= 1
    assert len(er_out["ambulances"]) >= 1

    # Matched non-emergency query can also escalate upward if LLM flags acute emergency
    er_matched = handle_chat(
        "Sudden tearing pain in my lower belly while pregnant",
        llm_client=_StubLLM(
            {
                "reply_text": "Severe sudden abdominal pain in pregnancy requires immediate ER care. Call 108 right away.",
                "is_potential_emergency": True,
                "_provider": "groq",
            }
        ),
    )
    assert er_matched["is_emergency"] is True
    assert er_matched["llm_engine"] == "groq_emergency_guard"


def test_chat_policy_coverage_and_journey(client) -> None:
    resp = client.post(
        "/api/chat",
        json={
            "message": "I have knee pain, does my Ayushman Bharat cover it? Add to plan",
            "lat": 23.2338,
            "lng": 77.4195,
            "preference": "lowest_cost",
            "member_policies": ["pmjay_demo"],
        },
    )
    assert resp.status_code == 200
    d = resp.json()["data"]
    assert d["is_emergency"] is False
    assert d["coverage_summary"] is not None
    assert len(d["coverage_summary"]["checks"]) >= 1
    assert len(d["suggested_hospitals"]) >= 1
    assert len(d["journey_steps"]) == 5
    assert d["plan_update_payload"]["ready_to_add"] is True
    assert "google.com/maps" in (d["plan_update_payload"]["maps_url"] or "")


def test_chat_myth_warning(client) -> None:
    resp = client.post(
        "/api/chat",
        json={"message": "Can garlic cure dengue instead of going to hospital?"},
    )
    assert resp.status_code == 200
    d = resp.json()["data"]
    assert d["myth_warning"] is not None
    assert d["myth_warning"]["flagged"] is True


def test_report_summarizer_deterministic_flags(client) -> None:
    sample_text = (
        "Hemoglobin 9.8 g/dL 12.0-17.5\n"
        "WBC Count 7200 /uL 4000-11000\n"
        "HbA1c 7.4 % 4.0-5.6\n"
        "LDL Cholesterol 162 mg/dL 0-100\n"
    )
    resp = client.post("/api/ai/report/summarize", json={"ocr_text": sample_text, "lang": "en"})
    assert resp.status_code == 200
    d = resp.json()["data"]
    assert d["normal_count"] == 1
    assert d["abnormal_count"] == 3
    assert len(d["summary_bullets"]) == 3


def test_bill_overcharge_guard(client) -> None:
    resp = client.post(
        "/api/ai/guard/check",
        json={
            "line_items": [
                {"item_name": "Complete Blood Count (CBC)", "billed_inr": 1400},
                {"item_name": "Lipid Profile", "billed_inr": 2200},
                {"item_name": "Augmentin 625", "billed_inr": 520},
            ]
        },
    )
    assert resp.status_code == 200
    audit = resp.json()["data"]["bill_audit"]
    assert audit["has_overcharge_alert"] is True
    assert audit["alert_count"] == 3
    assert audit["total_potential_savings_inr"] > 2000


def test_ocr_pipeline_on_demo_docs(client) -> None:
    rx_path = DEMO_DOCS / "rx_ortho_printed.png"
    assert rx_path.exists(), "Demo prescription PNG missing"
    with rx_path.open("rb") as f:
        resp = client.post(
            "/api/ai/records/analyze",
            data={"record_type": "prescription", "lat": "23.2338", "lng": "77.4195"},
            files={"file": ("rx_ortho_printed.png", f, "image/png")},
        )
    assert resp.status_code == 200
    d = resp.json()["data"]
    assert d["ocr_engine_used"] == "rapidocr_local"
    med_terms = {m["med_id"] for m in d["jan_aushadhi"]["matches"]}
    assert "MED_008" in med_terms  # Zerodol-P
    assert "MED_005" in med_terms  # Pan 40
    assert "MED_001" in med_terms  # Calpol 500
    # Strength-safety guard: Paracetamol 500mg must NEVER falsely match Paracetamol 650mg
    assert "MED_002" not in med_terms
    assert d["jan_aushadhi"]["total_savings_inr"] > 0
    assert len(d["lab_savings"]["matches"]) >= 1
    assert d["fhir_like_bundle"]["resourceType"] == "DocumentReference"

    # Also test inflated bill image end-to-end
    bill_path = DEMO_DOCS / "bill_inflated_sample.png"
    with bill_path.open("rb") as f:
        bresp = client.post(
            "/api/ai/records/analyze",
            data={"record_type": "bill"},
            files={"file": ("bill_inflated_sample.png", f, "image/png")},
        )
    assert bresp.status_code == 200
    bd = bresp.json()["data"]
    assert bd["bill_overcharge_audit"]["has_overcharge_alert"] is True
    assert bd["bill_overcharge_audit"]["alert_count"] >= 2

    # Also test lab report image end-to-end
    lab_path = DEMO_DOCS / "lab_report_cbc_lipid.png"
    with lab_path.open("rb") as f:
        lresp = client.post(
            "/api/ai/records/analyze",
            data={"record_type": "lab_report", "lang": "hi"},
            files={"file": ("lab_report_cbc_lipid.png", f, "image/png")},
        )
    assert lresp.status_code == 200
    ld = lresp.json()["data"]
    assert ld["report_summary"]["abnormal_count"] >= 3
    assert len(ld["report_summary"]["summary_bullets"]) == 3

    # Also test second clean prescription (Augmentin / Dolo / Azee / Dengue NS1 / CRP)
    rx2_path = DEMO_DOCS / "rx_general_printed.png"
    with rx2_path.open("rb") as f:
        r2 = client.post(
            "/api/ai/records/analyze",
            data={"record_type": "prescription"},
            files={"file": ("rx_general_printed.png", f, "image/png")},
        )
    assert r2.status_code == 200
    r2d = r2.json()["data"]
    med2 = {m["med_id"] for m in r2d["jan_aushadhi"]["matches"]}
    assert "MED_003" in med2  # Augmentin 625
    assert "MED_002" in med2  # Dolo 650
    assert "MED_004" in med2  # Azee 500
    assert len(r2d["lab_savings"]["matches"]) >= 2


def test_golden_edge_cases_and_offline_fallback(client) -> None:
    # 1. Critical mental-crisis & unconscious triggers route immediately to Emergency
    mc = client.post("/api/ai/symptoms/route", json={"message": "I want to kill myself"}).json()["data"]
    assert mc["is_emergency_red_flag"] is True
    assert "14416" in mc["emergency_helpline"]

    uc = client.post("/api/ai/symptoms/route", json={"message": "mera dost behosh ho gaya"}).json()["data"]
    assert uc["is_emergency_red_flag"] is True
    assert uc["action_hint"] == "open_emergency_tab"

    # 2. All 4 myth/unsafe-remedy rule families trigger warnings
    for phrase, expected_rule in [
        ("garlic cure dengue in 24 hours", "miracle_cure"),
        ("should I stop insulin and try herbs", "stop_prescribed_meds"),
        ("can I take leftover antibiotic for cold", "self_antibiotics"),
        ("should I put toothpaste on burn", "unsafe_home_remedy"),
    ]:
        res = client.post("/api/ai/guard/check", json={"text": phrase, "lang": "en"}).json()["data"]["myth_check"]
        assert res["flagged"] is True, f"Expected myth flag for: {phrase}"
        assert expected_rule in {f["rule_id"] for f in res["flags"]}

    # 3. Hindi chat multi-intent turn returns Devanagari reply, hospital, and 5-step journey
    hi_chat = client.post(
        "/api/chat",
        json={"message": "मेरे घुटने में दर्द है, क्या आयुष्मान भारत इसे कवर करता है?", "lat": 23.2338, "lng": 77.4195},
    )
    assert hi_chat.status_code == 200
    hd = hi_chat.json()["data"]
    assert hd["lang"] == "hi"
    assert hd["coverage_summary"] is not None
    assert len(hd["journey_steps"]) == 5

    # 4. Offline invalid-key fallback never crashes LLMClient or chatbot
    import sys

    repo_root = str(Path(__file__).resolve().parents[2])
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    from ai.chatbot import handle_chat
    from ai.llm_client import LLMClient

    bad_llm = LLMClient(
        groq_api_key="invalid-test-key",
        openrouter_api_key="invalid-test-key",
        gemini_api_key="invalid-test-key",
        timeout_sec=1.5,
    )
    out = handle_chat("I have cough", llm_client=bad_llm)
    assert out["llm_engine"] == "deterministic_offline"
    assert out["symptom_routing"]["recommended_specialty"] == "Pulmonology"
    assert bad_llm.extract_document_vision(b"\x89PNG\r\n\x1a\n", mime_type="image/png") is None


def test_blurry_stress_doc_triggers_low_quality_warning(client) -> None:
    stress_path = DEMO_DOCS / "rx_handwritten_stress.png"
    assert stress_path.exists(), "Stress test PNG missing"
    with stress_path.open("rb") as f:
        resp = client.post(
            "/api/ai/records/analyze",
            data={"record_type": "prescription", "allow_cloud_vision": "false"},
            files={"file": ("rx_handwritten_stress.png", f, "image/png")},
        )
    assert resp.status_code == 200
    d = resp.json()["data"]
    assert d["ocr_engine_used"] == "rapidocr_local"
    assert d["low_quality_warning"] is True
    assert d["privacy_mode"] == "local_on_device"


def test_audit_bug_regressions(client) -> None:
    # 1. Emergency /api/chat attaches maps_url and sorts nearest-first with GPS
    em = client.post(
        "/api/chat",
        json={"message": "chest pain", "lat": 23.2067, "lng": 77.4596},
    )
    assert em.status_code == 200
    em_d = em.json()["data"]
    assert em_d["is_emergency"] is True
    assert len(em_d["suggested_hospitals"]) >= 2
    assert all("google.com/maps" in (h.get("maps_url") or "") for h in em_d["suggested_hospitals"])
    dists = [h["distance_km"] for h in em_d["suggested_hospitals"]]
    assert dists == sorted(dists)
    assert em_d["suggested_hospitals"][0]["hospital_id"] == "HOSP_001"  # AIIMS Bhopal at exact coords

    # 2. BHEL policy inference triggers bhel_demo
    bhel = client.post("/api/chat", json={"message": "Does my BHEL medical card cover knee surgery?"})
    assert bhel.status_code == 200
    ids = {c["plan_id"] for c in bhel.json()["data"]["coverage_summary"]["checks"]}
    assert "bhel_demo" in ids

    # 3. Bill audit skips "PA View" false match & prevents Paracetamol 650mg -> 500mg mismatch
    bill = client.post(
        "/api/ai/guard/check",
        json={
            "line_items": [
                {"item_name": "PA View Consultation", "billed_inr": 900},
                {"item_name": "Paracetamol 650mg Strip", "billed_inr": 35},
            ]
        },
    )
    assert bill.status_code == 200
    items = bill.json()["data"]["bill_audit"]["all_items"]
    assert items[0].get("status") == "no_benchmark"
    assert "650" in items[1].get("matched_benchmark", "")

    # 4. /api/ai/records/analyze returns unified error envelope on empty upload & partial lat
    empty_r = client.post(
        "/api/ai/records/analyze",
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert empty_r.status_code == 422
    assert empty_r.json()["data"] is None
    assert empty_r.json()["error"]["code"] == "empty_upload"

    partial_r = client.post(
        "/api/ai/records/analyze",
        data={"lat": "23.23"},
        files={"file": ("tiny.png", b"\x89PNG\r\n\x1a\n", "image/png")},
    )
    assert partial_r.status_code == 422
    assert partial_r.json()["data"] is None
    assert partial_r.json()["error"]["code"] == "invalid_location_params"


def test_ai_health_false_when_model_missing(client, monkeypatch) -> None:
    import sys

    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from ai import cost_predictor

    missing_path = REPO_ROOT / "ai" / "models" / "__does_not_exist__.joblib"
    monkeypatch.setattr(cost_predictor, "MODEL_PATH", missing_path)

    resp = client.get("/api/ai/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["error"] is None
    assert body["data"]["cost_model_loaded"] is False
    assert body["data"]["cost_model_metrics"] is not None


def test_records_analyze_415_on_corrupt_and_500_on_unexpected_error(client, monkeypatch) -> None:
    import sys

    from fastapi.testclient import TestClient

    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from ai import ocr_pipeline

    bad_img = client.post(
        "/api/ai/records/analyze",
        files={"file": ("bad.png", b"not a real image", "image/png")},
    )
    assert bad_img.status_code == 415
    assert bad_img.json()["error"]["code"] == "unsupported_media_type"

    bad_pdf = client.post(
        "/api/ai/records/analyze",
        files={"file": ("bad.pdf", b"%PDF-1.4\ngarbage", "application/pdf")},
    )
    assert bad_pdf.status_code == 415
    assert bad_pdf.json()["error"]["code"] == "unsupported_media_type"

    def _boom(**_kwargs):
        raise RuntimeError("unexpected pipeline failure")

    monkeypatch.setattr(ocr_pipeline, "analyze_document", _boom)
    non_raising_client = TestClient(client.app, raise_server_exceptions=False)
    err_resp = non_raising_client.post(
        "/api/ai/records/analyze",
        files={"file": ("ok.png", b"\x89PNG\r\n\x1a\n", "image/png")},
    )
    assert err_resp.status_code == 500
    assert err_resp.json()["error"]["code"] == "internal_server_error"


def test_data_loader_clear_caches() -> None:
    import sys

    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from ai import data_loader

    loaders = (
        data_loader.load_hospitals,
        data_loader.load_diagnostic_labs,
        data_loader.load_lab_test_prices,
        data_loader.load_medicines,
        data_loader.load_jan_aushadhi_stores,
        data_loader.load_treatment_costs,
        data_loader.load_insurance_rules,
        data_loader.load_symptom_routing,
        data_loader.load_ambulances,
    )
    first_hospitals = data_loader.load_hospitals()
    for loader in loaders:
        loader()
        assert loader.cache_info().currsize >= 1

    data_loader.clear_caches()
    for loader in loaders:
        assert loader.cache_info().currsize == 0

    reloaded_hospitals = data_loader.load_hospitals()
    assert reloaded_hospitals == first_hospitals
    assert reloaded_hospitals is not first_hospitals


def test_ocr_short_line_no_false_med_match_and_narrative_summary(client) -> None:
    import sys

    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from ai.ocr_pipeline import _match_lab_tests, _match_medicines
    from ai.report_guard import summarize_lab_report

    # Short OCR tokens like "HR" / "ID" must NEVER falsely match "Azithral 500" or other brands
    meds = _match_medicines("Capsule Endoscopy Report\nHR\nID\nCam\nAdv\n1. Xrayabdomen to look for capsule.")
    assert meds["matches"] == []

    # Uncataloged test "Xrayabdomen" is flagged without faking an unrelated Chest X-Ray price
    labs = _match_lab_tests("Adv: 1. Xrayabdomen to look for capsule.")
    assert labs["matches"] == []
    assert "X-Ray Abdomen" in labs["mentioned_tests_not_in_catalog"]

    # OCR typo with omitted strength (e.g. "PAPACETAMOL") surfaces catalog options flagged confirm_strength
    para = _match_medicines("Medicine\nPAPACETAMOL\nDose Route Start date Frequency\n8 QDS")
    para_ids = {m["med_id"] for m in para["matches"]}
    assert "MED_001" in para_ids  # Paracetamol 500mg
    assert "MED_002" in para_ids  # Paracetamol 650mg
    assert all(m["strength_confirmed"] is False for m in para["matches"])
    assert all(m["match_confidence"] == "confirm_strength" for m in para["matches"])
    # Mutually-exclusive unconfirmed strengths are NOT double-counted into automatic totals
    assert para["total_jan_aushadhi_inr"] == 0.0

    # Explicit strength ("Paracetamol 500mg") still blocks conflicting 650mg!
    para500 = _match_medicines("Tab Paracetamol 500mg 1-0-1")
    para500_ids = {m["med_id"] for m in para500["matches"]}
    assert "MED_001" in para500_ids
    assert "MED_002" not in para500_ids

    # Narrative reports without numeric blood markers produce excerpt bullets offline (never "no markers detected")
    summary = summarize_lab_report(
        "Capsule Endoscopy Report\nImpression: Multiple Jejuno-ileal ulcers.\nPossibilities: IBD, TB, Ischemic.\nAdv: 1. Xray abdomen to look for capsule.",
        lang="en",
        llm_client=None,
    )
    assert summary["report_kind"] == "narrative_clinical"
    assert len(summary["summary_bullets"]) == 3
    assert "No clearly normal markers detected" not in " ".join(summary["summary_bullets"])
    assert "ulcers" in summary["summary_bullets"][0].lower()


def test_multi_policy_compare_and_chatbot(client) -> None:
    import sys

    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from ai.policy_calculator import calculate_multi_policy_oop

    # 1. Waterfall math: LIC applies 10% co-pay; Private Floater covers remaining balance
    wf = calculate_multi_policy_oop(
        gross_expected_inr=200000,
        gross_low_inr=160000,
        gross_high_inr=240000,
        selected_plan_ids=["lic_health_demo", "private_floater_demo"],
        specialty="Orthopedics",
        treatment_type="surgery",
        room_category="semi_private",
        hospital_cashless_schemes=["LIC"],
    )
    assert wf["total_covered_inr"] + wf["net_expected_inr"] == wf["gross_expected_inr"]
    by_id = {p["plan_id"]: p for p in wf["applied_policies"]}
    assert by_id["lic_health_demo"]["deducted_inr"] == 180000
    assert by_id["lic_health_demo"]["copay_amount_inr"] == 20000
    assert by_id["private_floater_demo"]["deducted_inr"] == 20000
    assert wf["net_expected_inr"] == 0

    # 2. Room cap warning fires when requesting semi_private under PM-JAY (general_ward cap)
    pm_wf = calculate_multi_policy_oop(
        gross_expected_inr=120000,
        gross_low_inr=100000,
        gross_high_inr=140000,
        selected_plan_ids=["pmjay_demo"],
        specialty="Orthopedics",
        treatment_type="surgery",
        room_category="semi_private",
        hospital_cashless_schemes=["PM-JAY"],
    )
    assert pm_wf["net_expected_inr"] == 0
    assert len(pm_wf["room_warnings"]) == 1

    # 3. POST /api/ai/compare returns hospitals sorted by lowest net cost with invariant preserved
    resp = client.post(
        "/api/ai/compare",
        json={
            "specialty": "Orthopedics",
            "treatment_type": "surgery",
            "room_category": "semi_private",
            "plan_ids": ["pmjay_demo", "lic_health_demo"],
            "lat": 23.2338,
            "lng": 77.4195,
            "preference": "lowest_net_cost",
        },
    )
    assert resp.status_code == 200
    d = resp.json()["data"]
    assert d["comparison_count"] >= 3
    nets = [h["net_expected_inr"] for h in d["hospitals"]]
    assert nets == sorted(nets)
    for h in d["hospitals"]:
        assert h["total_covered_inr"] + h["net_expected_inr"] == h["gross_expected_inr"]
        assert "facilities" in h and "cashless_schemes" in h

    # 4. Chatbot infers surgery + multiple policies and returns hospital_comparison + net cost
    chat_resp = client.post(
        "/api/chat",
        json={
            "message": "Compare hospitals for knee surgery in Bhopal with PM-JAY and LIC",
            "lat": 23.2338,
            "lng": 77.4195,
        },
    )
    assert chat_resp.status_code == 200
    cd = chat_resp.json()["data"]
    assert cd["hospital_comparison"] is not None
    assert cd["hospital_comparison"]["specialty"] == "Orthopedics"
    assert "pmjay_demo" in cd["hospital_comparison"]["selected_plan_ids"]
    assert "lic_health_demo" in cd["hospital_comparison"]["selected_plan_ids"]
    assert all(h.get("net_expected_inr") is not None for h in cd["suggested_hospitals"])
    assert any(h.get("total_covered_inr", 0) > 0 for h in cd["suggested_hospitals"])


def test_ai_provenance_notes() -> None:
    # Sanity check direct route provenance strings stay valid ResponseMeta values
    from app.routers import ai as ai_router

    meta_default = ai_router._ai_meta()
    assert meta_default.source == "synthetic_demo"
    assert meta_default.data_status == "synthetic"

