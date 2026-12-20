import React, { useEffect, useState } from "react";
import { apiFetch, formatInr } from "../api/client";

export default function CostCoveragePage() {
  const [hospitals, setHospitals] = useState([]);
  const [rules, setRules] = useState([]);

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
          <div className="form-grid">
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              Treatment / Procedure Name
              <input
                type="text"
                value={treatmentName}
                onChange={(e) => setTreatmentName(e.target.value)}
                required
              />
            </label>
            <label className="field">
              Treatment Type
              <select
                value={treatmentType}
                onChange={(e) => setTreatmentType(e.target.value)}
              >
                <option value="surgery">surgery</option>
                <option value="ipd">ipd</option>
                <option value="opd">opd</option>
                <option value="consultation">consultation</option>
                <option value="day_care">day_care</option>
                <option value="diagnostic">diagnostic</option>
              </select>
            </label>
            <label className="field">
              Specialty
              <input
                type="text"
                value={specialty}
                onChange={(e) => setSpecialty(e.target.value)}
              />
            </label>
            <label className="field">
              Specific Hospital
              <select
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
            <label className="field">
              Hospital Category
              <select
                value={hospitalCategory}
                onChange={(e) => setHospitalCategory(e.target.value)}
              >
                <option value="govt">govt</option>
                <option value="trust">trust</option>
                <option value="private">private</option>
                <option value="corporate">corporate</option>
              </select>
            </label>
            <label className="field">
              Room Category
              <select
                value={roomCategory}
                onChange={(e) => setRoomCategory(e.target.value)}
              >
                <option value="general_ward">general_ward</option>
                <option value="semi_private">semi_private</option>
                <option value="private">private</option>
                <option value="opd">opd</option>
              </select>
            </label>
            <label className="check-row">
              <input
                type="checkbox"
                checked={includeAddons}
                onChange={(e) => setIncludeAddons(e.target.checked)}
              />
              Include Diagnostics, Meds &amp; Follow-up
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
                <div className="stat-row">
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
                <p className="muted">
                  Matched <strong>{ruleCostResult.matched_context?.treatment_name}</strong>{" "}
                  ({ruleCostResult.matched_context?.match_type}, confidence:{" "}
                  <span className="badge">{ruleCostResult.confidence_level}</span>)
                </p>
              </>
            ) : (
              <div className="alert alert-warn">
                {ruleCostResult.message || "No exact stored benchmark record matched."}
              </div>
            )}
          </div>
        )}

        {mlCostResult && (
          <div style={{ marginTop: 14 }}>
            <h3 style={{ fontSize: "0.94rem", marginBottom: 6 }}>
              2. ML Itemized Cost Prediction (Gross Pre-Insurance)
            </h3>
            <div className="stat-row">
              <div className="stat-box">
                <div className="label">ML Range</div>
                <div className="value">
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
                    <tr><td>Base Treatment</td><td><strong>{formatInr(mlCostResult.breakdown.base_treatment_inr)}</strong></td></tr>
                    <tr><td>Diagnostics</td><td><strong>{formatInr(mlCostResult.breakdown.diagnostics_inr)}</strong></td></tr>
                    <tr><td>Medicines</td><td><strong>{formatInr(mlCostResult.breakdown.medicines_inr)}</strong></td></tr>
                    <tr><td>Follow-up</td><td><strong>{formatInr(mlCostResult.breakdown.followup_inr)}</strong></td></tr>
                  </tbody>
                </table>
              </div>
            )}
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
          <div className="form-grid">
            <label className="field">
              Plan / Scheme
              <select value={planId} onChange={(e) => setPlanId(e.target.value)}>
                {rules.length > 0 ? (
                  rules.map((r) => (
                    <option key={r.plan_id} value={r.plan_id}>
                      {r.plan_name} ({r.plan_id})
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
            <label className="field">
              Treatment Type
              <select value={covType} onChange={(e) => setCovType(e.target.value)}>
                <option value="ipd">ipd (Inpatient)</option>
                <option value="surgery">surgery</option>
                <option value="opd">opd (Outpatient)</option>
                <option value="day_care">day_care</option>
                <option value="diagnostic">diagnostic</option>
              </select>
            </label>
            <label className="field">
              Specialty / Category
              <input
                type="text"
                value={covCategory}
                onChange={(e) => setCovCategory(e.target.value)}
                placeholder="e.g. cardiology, dermatology, psychiatry"
              />
            </label>
            <label className="field">
              Treatment Name
              <input
                type="text"
                value={covTreatment}
                onChange={(e) => setCovTreatment(e.target.value)}
              />
            </label>
            <label className="field">
              Hospital
              <select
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
            <label className="field">
              Requested Room
              <select value={covRoom} onChange={(e) => setCovRoom(e.target.value)}>
                <option value="">Not specified</option>
                <option value="general_ward">general_ward</option>
                <option value="semi_private">semi_private</option>
                <option value="private">private</option>
                <option value="deluxe">deluxe</option>
                <option value="suite">suite</option>
              </select>
            </label>
          </div>

          <div className="actions">
            <button type="submit" className="btn btn-primary" disabled={covLoading}>
              {covLoading ? "Checking..." : "Check Coverage"}
            </button>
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
              <strong>Status: {covResult.coverage_status.replace(/_/g, " ").toUpperCase()}</strong>
              <div style={{ marginTop: 4 }}>{covResult.reason}</div>
            </div>

            {Array.isArray(covResult.exclusions_or_conditions) &&
              covResult.exclusions_or_conditions.length > 0 && (
                <div>
                  <h3 style={{ fontSize: "0.9rem", marginBottom: 6 }}>
                    Conditions &amp; Exclusions
                  </h3>
                  <ul style={{ margin: 0, paddingLeft: 18, fontSize: "0.86rem" }}>
                    {covResult.exclusions_or_conditions.map((item, i) => (
                      <li key={i}>{item}</li>
                    ))}
                  </ul>
                </div>
              )}

            <p className="disclaimer">{covResult.disclaimer}</p>
          </div>
        )}
      </section>
    </div>
  );
}
