import React, { useEffect, useState } from "react";
import { apiFetch, formatInr, humanizeLabel, humanizeReasonText } from "../api/client";

export default function CostCoveragePage({ selectedMember, onAddCostPlan, onNavigateTab }) {
  const [hospitals, setHospitals] = useState([]);
  const [rules, setRules] = useState([]);
  const [savedNotice, setSavedNotice] = useState(false);

  // Cost estimator state
  const [treatmentName, setTreatmentName] = useState("Total Knee Replacement (Unilateral)");
  const [treatmentType, setTreatmentType] = useState("surgery");
  const [specialty, setSpecialty] = useState("Orthopedics");
  const [hospitalId, setHospitalId] = useState("");
  const [hospitalCategory, setHospitalCategory] = useState("private");
  const [roomCategory, setRoomCategory] = useState("semi_private");
  const [includeAddons, setIncludeAddons] = useState(true);
  const [costLoading, setCostLoading] = useState(false);
  const [costError, setCostError] = useState("");
  const [ruleCostResult, setRuleCostResult] = useState(null);
  const [mlCostResult, setMlCostResult] = useState(null);

  // Coverage checker state
  const [planId, setPlanId] = useState("pmjay_demo");
  const [covType, setCovType] = useState("ipd");
  const [covCategory, setCovCategory] = useState("orthopedics");
  const [covTreatment, setCovTreatment] = useState("Total Knee Replacement");
  const [covHospitalId, setCovHospitalId] = useState("HOSP_001");
  const [covRoom, setCovRoom] = useState("semi_private");
  const [covLoading, setCovLoading] = useState(false);
  const [covError, setCovError] = useState("");
  const [covResult, setCovResult] = useState(null);

  useEffect(() => {
    apiFetch("/api/hospitals?limit=50")
      .then((res) => setHospitals(res.data || []))
      .catch(() => {});
    fetch("/data/insurance_rules.json")
      .then((r) => (r.ok ? r.json() : []))
      .then((data) => {
        if (Array.isArray(data)) setRules(data);
      })
      .catch(() => {});
  }, []);

  const handleEstimateBoth = async (e) => {
    e.preventDefault();
    setCostLoading(true);
    setCostError("");
    try {
      const rulePayload = {
        treatment_name: treatmentName.trim(),
        include_addons: includeAddons,
      };
      if (treatmentType) rulePayload.treatment_type = treatmentType;
      if (specialty.trim()) rulePayload.specialty = specialty.trim();
      if (hospitalId) rulePayload.hospital_id = hospitalId;
      if (hospitalCategory) rulePayload.hospital_category = hospitalCategory;
      if (roomCategory) rulePayload.room_category = roomCategory;

      const mlPayload = {
        city_tier: "tier_2",
        hospital_category: hospitalCategory || "private",
        specialty: specialty.trim() || "General Medicine",
        treatment_type: treatmentType || "consultation",
        room_category: roomCategory || "opd",
        include_addons: includeAddons,
      };

      const [ruleRes, mlRes] = await Promise.all([
        apiFetch("/api/cost/estimate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(rulePayload),
        }),
        apiFetch("/api/ai/cost/predict", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(mlPayload),
        }),
      ]);
      setRuleCostResult(ruleRes.data);
      setMlCostResult(mlRes.data);
    } catch (err) {
      setCostError(err.message);
    } finally {
      setCostLoading(false);
    }
  };

  const handleCoverageCheck = async (e) => {
    e.preventDefault();
    setCovLoading(true);
    setCovError("");
    try {
      const payload = {
        plan_id: planId,
        treatment_type: covType,
      };
      if (covCategory.trim()) payload.treatment_category = covCategory.trim();
      if (covTreatment.trim()) payload.treatment_name = covTreatment.trim();
      if (covHospitalId) payload.hospital_id = covHospitalId;
      if (covRoom) payload.requested_room_category = covRoom;

      const res = await apiFetch("/api/coverage/check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      setCovResult(res.data);
    } catch (err) {
      setCovError(err.message);
    } finally {
      setCovLoading(false);
    }
  };

  return (
    <div className="grid-2">
      <section className="card">
        <div className="card-header">
          <div>
            <h2>Treatment Cost Estimator</h2>
            <p className="muted">
              Compares stored hospital/benchmark records with the ML itemized cost model.
            </p>
          </div>
          <span className="badge badge-info">/api/cost/estimate + ML</span>
        </div>

        <form onSubmit={handleEstimateBoth}>
          <div className="form-grid-2">
            <label className="field span-all" htmlFor="cost-treatment">
              Treatment / Procedure Name
              <input
                id="cost-treatment"
                name="treatment_name"
                type="text"
                value={treatmentName}
                onChange={(e) => setTreatmentName(e.target.value)}
                required
              />
            </label>
            <label className="field" htmlFor="cost-type">
              Treatment Type
              <select
                id="cost-type"
                name="treatment_type"
                value={treatmentType}
                onChange={(e) => setTreatmentType(e.target.value)}
              >
                <option value="surgery">Surgery</option>
                <option value="ipd">IPD (Inpatient)</option>
                <option value="opd">OPD (Outpatient)</option>
                <option value="consultation">Consultation</option>
                <option value="day_care">Day Care</option>
                <option value="diagnostic">Diagnostic</option>
              </select>
            </label>
            <label className="field" htmlFor="cost-specialty">
              Specialty
              <input
                id="cost-specialty"
                name="specialty"
                type="text"
                value={specialty}
                onChange={(e) => setSpecialty(e.target.value)}
              />
            </label>
            <label className="field span-all" htmlFor="cost-hospital">
              Specific Hospital
              <select
                id="cost-hospital"
                name="hospital_id"
                value={hospitalId}
                onChange={(e) => setHospitalId(e.target.value)}
              >
                <option value="">Any / Benchmark</option>
                {hospitals.map((h) => (
                  <option key={h.hospital_id} value={h.hospital_id}>
                    {h.hospital_id} — {h.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="field" htmlFor="cost-hcat">
              Hospital Category
              <select
                id="cost-hcat"
                name="hospital_category"
                value={hospitalCategory}
                onChange={(e) => setHospitalCategory(e.target.value)}
              >
                <option value="govt">Government</option>
                <option value="trust">Trust</option>
                <option value="private">Private</option>
                <option value="corporate">Corporate</option>
              </select>
            </label>
            <label className="field" htmlFor="cost-room">
              Room Category
              <select
                id="cost-room"
                name="room_category"
                value={roomCategory}
                onChange={(e) => setRoomCategory(e.target.value)}
              >
                <option value="general_ward">General Ward</option>
                <option value="semi_private">Semi-Private</option>
                <option value="private">Private</option>
                <option value="opd">OPD</option>
              </select>
            </label>
            <label className="check-row span-all" htmlFor="cost-addons">
              <input
                id="cost-addons"
                name="include_addons"
                type="checkbox"
                checked={includeAddons}
                onChange={(e) => setIncludeAddons(e.target.checked)}
              />
              <span>Include Diagnostics, Medicines &amp; Follow-up</span>
            </label>
          </div>

          <div className="actions">
            <button type="submit" className="btn btn-primary" disabled={costLoading}>
              {costLoading ? "Estimating..." : "Estimate Cost"}
            </button>
          </div>
        </form>

        {costError && <div className="alert alert-err" style={{ marginTop: 14 }}>{costError}</div>}

        {ruleCostResult && (
          <div style={{ marginTop: 16 }}>
            <h3 style={{ fontSize: "0.94rem", marginBottom: 6 }}>
              1. Stored Benchmark / Hospital Record
            </h3>
            {ruleCostResult.estimate_status === "estimate_available" ? (
              <>
                <div className="stat-row-3">
                  <div className="stat-box">
                    <div className="label">Low</div>
                    <div className="value">{formatInr(ruleCostResult.low_inr)}</div>
                  </div>
                  <div className="stat-box">
                    <div className="label">Expected</div>
                    <div className="value">{formatInr(ruleCostResult.expected_inr)}</div>
                  </div>
                  <div className="stat-box">
                    <div className="label">High</div>
                    <div className="value">{formatInr(ruleCostResult.high_inr)}</div>
                  </div>
                </div>
                <div className="inline-meta muted">
                  <span>
                    Matched <strong>{ruleCostResult.matched_context?.treatment_name}</strong>
                  </span>
                  <span className="badge">
                    {humanizeLabel(ruleCostResult.matched_context?.match_type)}
                  </span>
                  <span className="badge badge-info">
                    Confidence: {humanizeLabel(ruleCostResult.confidence_level)}
                  </span>
                </div>
              </>
            ) : (
              <div className="alert alert-warn">
                {ruleCostResult.message || "No exact stored benchmark record matched."}
              </div>
            )}
          </div>
        )}

        {mlCostResult && (
          <div style={{ marginTop: 16 }}>
            <h3 style={{ fontSize: "0.94rem", marginBottom: 6 }}>
              2. ML Itemized Cost Prediction (Gross Pre-Insurance)
            </h3>
            <div className="stat-row-2">
              <div className="stat-box">
                <div className="label">ML Range</div>
                <div className="value nowrap">
                  {formatInr(mlCostResult.low_inr)} – {formatInr(mlCostResult.high_inr)}
                </div>
              </div>
              <div className="stat-box">
                <div className="label">ML Expected</div>
                <div className="value">{formatInr(mlCostResult.expected_inr)}</div>
              </div>
            </div>
            {mlCostResult.breakdown && (
              <div className="table-wrap">
                <table>
                  <tbody>
                    <tr><td>Base Treatment</td><td className="nowrap"><strong>{formatInr(mlCostResult.breakdown.base_treatment_inr)}</strong></td></tr>
                    <tr><td>Diagnostics</td><td className="nowrap"><strong>{formatInr(mlCostResult.breakdown.diagnostics_inr)}</strong></td></tr>
                    <tr><td>Medicines</td><td className="nowrap"><strong>{formatInr(mlCostResult.breakdown.medicines_inr)}</strong></td></tr>
                    <tr><td>Follow-up</td><td className="nowrap"><strong>{formatInr(mlCostResult.breakdown.followup_inr)}</strong></td></tr>
                  </tbody>
                </table>
              </div>
            )}
            <div className="actions">
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => {
                  const matchedHosp = hospitals.find((h) => h.hospital_id === hospitalId);
                  const ok = onAddCostPlan({
                    hospitalId: hospitalId || null,
                    hospitalName: matchedHosp?.name || `${humanizeLabel(hospitalCategory)} benchmark`,
                    treatmentName: treatmentName.trim(),
                    specialty: specialty.trim() || "General Medicine",
                    roomCategory,
                    baseCostInr: mlCostResult.breakdown?.base_treatment_inr || mlCostResult.expected_inr || 0,
                    diagnosticsCostInr: mlCostResult.breakdown?.diagnostics_inr || 0,
                    medicinesCostInr: mlCostResult.breakdown?.medicines_inr || 0,
                    followupCostInr: mlCostResult.breakdown?.followup_inr || 0,
                    savingsInr: 0,
                  });
                  if (ok === false) {
                    return;
                  }
                  setSavedNotice(true);
                  setTimeout(() => setSavedNotice(false), 2500);
                }}
              >
                {savedNotice
                  ? "✓ Saved to Plan"
                  : selectedMember
                  ? `+ Save to ${selectedMember.name.split(" ")[0]}'s Plan`
                  : "+ Save to Expense Plan"}
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => onNavigateTab("plans")}
              >
                Open Family &amp; Plans →
              </button>
            </div>
            <p className="disclaimer">{mlCostResult.disclaimer}</p>
          </div>
        )}
      </section>

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Insurance &amp; Scheme Coverage Check</h2>
            <p className="muted">
              Deterministic rule lookup for PM-JAY, CGHS, BHEL, LIC, Private Floaters, and ABHA ID.
            </p>
          </div>
          <span className="badge badge-info">POST /api/coverage/check</span>
        </div>

        <form onSubmit={handleCoverageCheck}>
          <div className="form-grid-2">
            <label className="field span-all" htmlFor="cov-plan">
              Plan / Scheme
              <select
                id="cov-plan"
                name="plan_id"
                value={planId}
                onChange={(e) => setPlanId(e.target.value)}
              >
                {rules.length > 0 ? (
                  rules.map((r) => (
                    <option key={r.plan_id} value={r.plan_id}>
                      {r.plan_name}
                    </option>
                  ))
                ) : (
                  <>
                    <option value="pmjay_demo">Ayushman Bharat (PM-JAY)</option>
                    <option value="cghs_demo">CGHS</option>
                    <option value="bhel_demo">BHEL Employee Health Scheme</option>
                    <option value="lic_health_demo">LIC Health Plan</option>
                    <option value="private_floater_demo">Private Health Floater</option>
                    <option value="abha_id">ABHA Health ID</option>
                  </>
                )}
              </select>
            </label>
            <label className="field" htmlFor="cov-type">
              Treatment Type
              <select
                id="cov-type"
                name="cov_type"
                value={covType}
                onChange={(e) => setCovType(e.target.value)}
              >
                <option value="ipd">IPD (Inpatient)</option>
                <option value="surgery">Surgery</option>
                <option value="opd">OPD (Outpatient)</option>
                <option value="day_care">Day Care</option>
                <option value="diagnostic">Diagnostic</option>
              </select>
            </label>
            <label className="field" htmlFor="cov-category">
              Specialty / Category
              <input
                id="cov-category"
                name="treatment_category"
                type="text"
                value={covCategory}
                onChange={(e) => setCovCategory(e.target.value)}
                placeholder="e.g. cardiology, dermatology"
              />
            </label>
            <label className="field span-all" htmlFor="cov-treatment">
              Treatment Name
              <input
                id="cov-treatment"
                name="cov_treatment"
                type="text"
                value={covTreatment}
                onChange={(e) => setCovTreatment(e.target.value)}
              />
            </label>
            <label className="field span-all" htmlFor="cov-hospital">
              Hospital
              <select
                id="cov-hospital"
                name="cov_hospital_id"
                value={covHospitalId}
                onChange={(e) => setCovHospitalId(e.target.value)}
              >
                <option value="">Not specified</option>
                {hospitals.map((h) => (
                  <option key={h.hospital_id} value={h.hospital_id}>
                    {h.hospital_id} — {h.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="field" htmlFor="cov-room">
              Requested Room
              <select
                id="cov-room"
                name="requested_room_category"
                value={covRoom}
                onChange={(e) => setCovRoom(e.target.value)}
              >
                <option value="">Not specified</option>
                <option value="general_ward">General Ward</option>
                <option value="semi_private">Semi-Private</option>
                <option value="private">Private</option>
                <option value="deluxe">Deluxe</option>
                <option value="suite">Suite</option>
              </select>
            </label>
            <div className="actions actions-end">
              <button type="submit" className="btn btn-primary" disabled={covLoading} style={{ width: "100%" }}>
                {covLoading ? "Checking..." : "Check Coverage"}
              </button>
            </div>
          </div>
        </form>

        {covError && <div className="alert alert-err" style={{ marginTop: 14 }}>{covError}</div>}

        {covResult && (
          <div style={{ marginTop: 16 }}>
            <div
              className={`alert ${
                covResult.coverage_status === "likely_covered"
                  ? "alert-ok"
                  : covResult.coverage_status === "likely_not_covered"
                  ? "alert-err"
                  : "alert-warn"
              }`}
            >
              <strong>
                {covResult.coverage_status === "likely_covered"
                  ? "Eligible according to available rules"
                  : covResult.coverage_status === "likely_not_covered"
                  ? "Not eligible according to available rules"
                  : covResult.coverage_status === "conditional" || covResult.coverage_status === "requires_verification"
                  ? "Conditional — additional verification required"
                  : "Unknown / insufficient information"}
                {" "}({humanizeLabel(covResult.coverage_status)})
              </strong>
              <div style={{ marginTop: 4 }}>{humanizeReasonText(covResult.reason)}</div>
            </div>

            <div className="stat-row-3" style={{ marginBottom: 12 }}>
                <div className="stat-box">
                <div className="label">Family Member</div>
                <div className="value" style={{ fontSize: "0.95rem" }}>
                  {selectedMember?.name || "Sign in to link"}
                </div>
              </div>
              <div className="stat-box">
                <div className="label">Linked Policy</div>
                <div className="value" style={{ fontSize: "0.9rem" }}>
                  {(() => {
                    const linked = (selectedMember?.policies || []).find((p) => p.planId === planId);
                    return linked ? (linked.policyNumber || "Linked (Masked)") : "Not linked";
                  })()}
                </div>
              </div>
              <div className="stat-box">
                <div className="label">Evaluation Source</div>
                <div className="value" style={{ fontSize: "0.9rem" }}>
                  Rule-based (Synthetic Demo)
                </div>
              </div>
            </div>

            <div style={{ fontSize: "0.84rem", color: "var(--muted)", marginBottom: 8 }}>
              Evaluated <strong>{covResult.matched_rule?.plan_name || covResult.plan_name || planId}</strong> for{" "}
              <strong>{covTreatment || covType}</strong>
              {covHospitalId ? ` at ${covHospitalId}` : ""}.
            </div>

            {Array.isArray(covResult.exclusions_or_conditions) &&
              covResult.exclusions_or_conditions.length > 0 && (
                <div>
                  <h3 style={{ fontSize: "0.9rem", marginBottom: 6 }}>
                    Conditions, Missing Info &amp; Exclusions
                  </h3>
                  <ul style={{ margin: 0, paddingLeft: 18, fontSize: "0.86rem" }}>
                    {covResult.exclusions_or_conditions.map((item, i) => (
                      <li key={i}>{humanizeReasonText(item)}</li>
                    ))}
                  </ul>
                </div>
              )}

            <p className="disclaimer">
              {covResult.disclaimer} Final eligibility and claim approval depend on the applicable scheme/insurer and authorized provider.
            </p>
          </div>
        )}
      </section>
    </div>
  );
}
