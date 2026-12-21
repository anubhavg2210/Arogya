import React, { useEffect, useState } from "react";
import {
  apiFetch,
  buildMapsUrl,
  formatInr,
  humanizeLabel,
  humanizeReasonText,
  sanitizeTelHref,
} from "../api/client";
import { getHospitalImage } from "../state/healthStore";
import FacilityMap from "./FacilityMap";

const POPOUT_POLICIES = [
  { id: "pmjay_demo", label: "PM-JAY" },
  { id: "cghs_demo", label: "CGHS" },
  { id: "bhel_demo", label: "BHEL" },
  { id: "lic_health_demo", label: "LIC (10% co-pay)" },
  { id: "private_floater_demo", label: "Private Floater" },
];

export default function ResultsPopout({
  open,
  query,
  result,
  loading,
  error,
  coords,
  selectedMember,
  allMapData,
  onClose,
  onNewSearch,
  onStartVoice,
  onJumpToHospital,
  onAddHospitalPlan,
  onOpenDocuments,
  onRequireSignIn,
  onNavigateTab,
}) {
  const [followUp, setFollowUp] = useState("");
  const [comparison, setComparison] = useState([]);
  const [compLoading, setCompLoading] = useState(false);
  const [selectedPolicies, setSelectedPolicies] = useState([]);
  const [hospCompare, setHospCompare] = useState(null);
  const [hospCmpLoading, setHospCmpLoading] = useState(false);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => {
      if (e.key === "Escape") onClose?.();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const specialty =
    result?.symptom_routing?.recommended_specialty ||
    result?.suggested_hospitals?.[0]?.specialties?.[0] ||
    "General Medicine";

  const isSurgery = /surgery|operation|replacement|cataract|angioplasty|सर्जरी|ऑपरेशन/i.test(
    query || ""
  );
  const txType = isSurgery ? "surgery" : "consultation";
  const roomCat = isSurgery ? "semi_private" : "opd";

  // Seed pop-out policy pills from server-detected comparison or linked member policies
  useEffect(() => {
    if (!open || !result) return;
    const fromApi = result?.hospital_comparison?.selected_plan_ids;
    if (Array.isArray(fromApi) && fromApi.length > 0) {
      setSelectedPolicies(fromApi.filter((id) => id && id !== "abha_id"));
    } else if (Array.isArray(selectedMember?.policies) && selectedMember.policies.length > 0) {
      setSelectedPolicies(
        Array.from(
          new Set(selectedMember.policies.map((p) => p.planId).filter((id) => id && id !== "abha_id"))
        )
      );
    } else {
      setSelectedPolicies([]);
    }
  }, [open, result]);

  useEffect(() => {
    if (!open || !result || result.is_emergency) {
      setHospCompare(null);
      return;
    }
    let cancelled = false;
    setHospCmpLoading(true);
    const payload = {
      specialty,
      treatment_type: txType,
      room_category: roomCat,
      plan_ids: selectedPolicies,
      preference: "lowest_net_cost",
      include_addons: true,
      limit: 5,
    };
    if (coords?.enabled && coords.lat !== "" && coords.lng !== "") {
      payload.lat = Number(coords.lat);
      payload.lng = Number(coords.lng);
    }
    apiFetch("/api/ai/compare", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })
      .then((res) => {
        if (!cancelled) setHospCompare(res.data);
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setHospCmpLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [open, result, specialty, txType, roomCat, selectedPolicies, coords?.enabled, coords?.lat, coords?.lng]);

  useEffect(() => {
    if (!open || !result || result.is_emergency) {
      setComparison([]);
      return;
    }
    let cancelled = false;

    setCompLoading(true);
    Promise.all(
      ["govt", "trust", "private", "corporate"].map((cat) =>
        apiFetch("/api/ai/cost/predict", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            city_tier: "tier_2",
            hospital_category: cat,
            specialty,
            treatment_type: txType,
            room_category: roomCat,
            include_addons: true,
          }),
        })
          .then((res) => ({ category: cat, txType, ...res.data }))
          .catch(() => null)
      )
    )
      .then((items) => {
        if (!cancelled) setComparison(items.filter(Boolean));
      })
      .finally(() => {
        if (!cancelled) setCompLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [open, result, specialty, query]);

  if (!open) return null;

  const suggested = Array.isArray(result?.suggested_hospitals)
    ? result.suggested_hospitals
    : [];
  const abhaNote = result?.coverage_summary?.abha_clarification;
  const coverageChecks = Array.isArray(result?.coverage_summary?.checks)
    ? result.coverage_summary.checks.filter(
        (c) => !(abhaNote && c.is_insurance === false && c.plan_id === "abha_id")
      )
    : [];
  const journey = Array.isArray(result?.journey_steps) ? result.journey_steps : [];

  const handleFollowUpSubmit = (e) => {
    e.preventDefault();
    if (!followUp.trim()) return;
    onNewSearch(followUp.trim());
    setFollowUp("");
  };

  return (
    <div
      className="modal-backdrop popout-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="ArogyaNav Search & Voice Results"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="popout-sheet">
        <div className="popout-header">
          <div style={{ minWidth: 0, flex: 1 }}>
            <div className="popout-kicker">
              ArogyaNav Results · {result?.lang === "hi" ? "हिंदी / Hinglish" : "English / Hinglish"}
            </div>
            <h2>{query ? `“${query}”` : "Care & Cost Results"}</h2>
          </div>
          <div className="header-controls">
            <button
              type="button"
              className="btn btn-lime btn-sm"
              onClick={onStartVoice}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
                <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
                <line x1="12" x2="12" y1="19" y2="22" />
              </svg>
              Speak Again
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={onOpenDocuments}
            >
              📎 Upload Report / Rx
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={onClose}
              aria-label="Close results"
            >
              ✕
            </button>
          </div>
        </div>

        <div className="popout-body">
          {loading && (
            <div className="popout-loading">
              <div className="voice-bars" aria-hidden="true">
                <span /><span /><span /><span /><span />
              </div>
              <strong>Analyzing symptoms, nearby Bhopal hospitals, costs &amp; coverage…</strong>
            </div>
          )}

          {error && <div className="alert alert-err">{error}</div>}

          {!loading && result && (
            <>
              {/* EMERGENCY PRIORITY BANNER */}
              {result.is_emergency && (
                <section className="emergency-hero">
                  <div>
                    <div className="emergency-kicker">Emergency Red Flag Detected</div>
                    <h3 style={{ margin: "4px 0 6px", fontSize: "1.25rem" }}>
                      {result.symptom_routing?.red_flag_warning || result.reply_text}
                    </h3>
                  </div>
                  <div className="emergency-cta-group">
                    <a className="btn-emergency-dial" href={`tel:${result.emergency_helpline || "108"}`}>
                      Call {result.emergency_helpline || "108"} Now
                    </a>
                    <button
                      type="button"
                      className="btn-emergency-alt"
                      style={{ cursor: "pointer" }}
                      onClick={() => {
                        onClose();
                        onNavigateTab("emergency");
                      }}
                    >
                      Open Emergency Map →
                    </button>
                  </div>
                </section>
              )}

              {/* SAFE FIRST-STEP REMEDY + REPLY */}
              {!result.is_emergency && (
                <section className="popout-summary-card">
                  <div className="inline-meta" style={{ marginTop: 0, marginBottom: 8 }}>
                    {result.symptom_routing?.recommended_specialty &&
                      (result.symptom_routing?.routing_status === "matched" ||
                        suggested.length > 0) && (
                        <span className="badge badge-ok">
                          Specialty: {result.symptom_routing.recommended_specialty}
                        </span>
                      )}
                    <span className="badge badge-info">
                      Engine: {humanizeLabel(result.llm_engine || "hybrid")}
                    </span>
                  </div>
                  <div style={{ whiteSpace: "pre-line", fontSize: "0.95rem", lineHeight: 1.55 }}>
                    {result.reply_text}
                  </div>
                  {result.myth_warning?.flagged && Array.isArray(result.myth_warning.flags) && (
                    <div className="alert alert-warn" style={{ marginTop: 10, marginBottom: 0 }}>
                      <strong>Safety Check:</strong>{" "}
                      {result.myth_warning.flags.map((f) => f.warning).join(" ")}
                    </div>
                  )}
                </section>
              )}

              {/* POLICY / ABHA COVERAGE */}
              <section className="card" style={{ marginBottom: 16 }}>
                <div className="card-header" style={{ marginBottom: abhaNote || coverageChecks.length > 0 ? 8 : 0 }}>
                  <div>
                    <h3 style={{ margin: 0, fontSize: "1rem" }}>
                      Insurance &amp; ABHA Coverage Check
                    </h3>
                    {!abhaNote && coverageChecks.length === 0 && (
                      <p className="muted" style={{ marginTop: 4 }}>
                        Sign in to automatically check your linked PM-JAY, CGHS, LIC, or private policy — or test any scheme publicly in Cost &amp; Coverage. (Note: ABHA is a health record ID, not insurance.)
                      </p>
                    )}
                  </div>
                  {!abhaNote && coverageChecks.length === 0 && (
                    <div className="header-controls">
                      {!selectedMember && onRequireSignIn && (
                        <button
                          type="button"
                          className="btn btn-lime btn-sm"
                          onClick={() =>
                            onRequireSignIn("Sign in to check your family's linked policies and coverage")
                          }
                        >
                          Sign In to Check My Policies
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => {
                          onClose();
                          onNavigateTab("costs");
                        }}
                      >
                        Check Any Scheme →
                      </button>
                    </div>
                  )}
                </div>
                {abhaNote && (
                  <div className="alert alert-info" style={{ marginBottom: 8 }}>
                    {humanizeReasonText(abhaNote)}
                  </div>
                )}
                {coverageChecks.length > 0 && (
                  <div className="popout-coverage-grid">
                    {coverageChecks.map((c) => (
                      <div className="popout-cov-item" key={c.plan_id}>
                        <div className="inline-meta" style={{ marginTop: 0, justifyContent: "space-between" }}>
                          <strong>{c.plan_name}</strong>
                          <span
                            className={`badge ${
                              c.coverage_status === "likely_covered"
                                ? "badge-ok"
                                : c.coverage_status === "likely_not_covered"
                                ? "badge-err"
                                : "badge-warn"
                            }`}
                          >
                            {humanizeLabel(c.coverage_status)}
                          </span>
                        </div>
                        <div className="muted" style={{ marginTop: 4, fontSize: "0.82rem" }}>
                          {humanizeReasonText(c.reason)}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              {/* COST COMPARISON ACROSS HOSPITAL CATEGORIES */}
              {!result.is_emergency && (compLoading || comparison.length > 0) && (
                <section className="card" style={{ marginBottom: 16 }}>
                  <div className="card-header" style={{ marginBottom: 10 }}>
                    <div>
                      <h2>Cost Comparison — {specialty}</h2>
                      <p className="muted">
                        Indicative ML gross pre-insurance comparison across hospital categories in Bhopal.
                      </p>
                    </div>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => {
                        onClose();
                        onNavigateTab("costs");
                      }}
                    >
                      Open Cost Estimator →
                    </button>
                  </div>
                  {compLoading ? (
                    <div className="muted">Comparing categories…</div>
                  ) : (
                    <div className="popout-cost-strip">
                      {comparison.map((c) => (
                        <div className="popout-cost-box" key={c.category}>
                          <div className="label">{humanizeLabel(c.category)}</div>
                          <div className="value">{formatInr(c.expected_inr)}</div>
                          <div className="muted" style={{ fontSize: "0.75rem" }}>
                            Range {formatInr(c.low_inr)} – {formatInr(c.high_inr)}
                          </div>
                          <div className="muted" style={{ fontSize: "0.72rem", marginTop: 3 }}>
                            {humanizeLabel(c.txType)} · Base {formatInr(c.breakdown?.base_treatment_inr)}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </section>
              )}

              {/* HOSPITAL FEATURES vs COST PLAN vs AFTER-POLICY COMPARISON */}
              {!result.is_emergency && (
                <section className="card" style={{ marginBottom: 16 }}>
                  <div className="card-header" style={{ marginBottom: 8 }}>
                    <div>
                      <h2>Hospitals: Features vs. Cost After Policies ({specialty})</h2>
                      <p className="muted">
                        Toggle 1 or multiple policies below to recalculate estimated out-of-pocket cost live.
                      </p>
                    </div>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => {
                        onClose();
                        onNavigateTab("costs");
                      }}
                    >
                      Full Comparison →
                    </button>
                  </div>

                  <div className="policy-pill-strip" style={{ marginBottom: 12 }}>
                    {POPOUT_POLICIES.map((p) => {
                      const active = selectedPolicies.includes(p.id);
                      return (
                        <button
                          key={p.id}
                          type="button"
                          aria-pressed={active}
                          className={`policy-pill ${active ? "active" : ""} ${p.idOnly ? "id-only" : ""}`}
                          onClick={() =>
                            setSelectedPolicies((prev) =>
                              prev.includes(p.id) ? prev.filter((x) => x !== p.id) : [...prev, p.id]
                            )
                          }
                        >
                          {active ? "✓ " : "+ "}{p.label}
                        </button>
                      );
                    })}
                    {selectedPolicies.length > 0 && (
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => setSelectedPolicies([])}
                      >
                        Clear
                      </button>
                    )}
                  </div>

                  {hospCmpLoading ? (
                    <div className="muted">Calculating post-policy costs…</div>
                  ) : hospCompare?.hospitals?.length > 0 ? (
                    <div className="table-wrap">
                      <table className="popout-compare-table">
                        <thead>
                          <tr>
                            <th>Hospital &amp; Features</th>
                            <th>Gross Cost</th>
                            <th>After Policies ({selectedPolicies.length})</th>
                            <th>Action</th>
                          </tr>
                        </thead>
                        <tbody>
                          {hospCompare.hospitals.map((h) => (
                            <tr key={h.hospital_id}>
                              <td>
                                <strong>{h.name}</strong>
                                <div className="inline-meta" style={{ marginTop: 3 }}>
                                  <span className="badge badge-solid">{humanizeLabel(h.category)}</span>
                                  {h.distance_km != null && <span className="badge">{h.distance_km} km</span>}
                                  {h.emergency_available && <span className="badge badge-err">24×7 ER</span>}
                                  {h.abdm_enabled && <span className="badge badge-ok">ABDM</span>}
                                </div>
                                {(h.facilities || []).length > 0 && (
                                  <div className="muted" style={{ fontSize: "0.72rem", marginTop: 2 }}>
                                    {h.facilities.slice(0, 4).join(" · ")}
                                  </div>
                                )}
                              </td>
                              <td className="nowrap">
                                <strong>{formatInr(h.gross_expected_inr)}</strong>
                                <div className="muted" style={{ fontSize: "0.72rem" }}>
                                  {formatInr(h.gross_low_inr)}–{formatInr(h.gross_high_inr)}
                                </div>
                              </td>
                              <td className="nowrap">
                                <strong style={{ color: "var(--primary)", fontSize: "0.96rem" }}>
                                  {formatInr(h.net_expected_inr)}
                                </strong>
                                {h.total_covered_inr > 0 ? (
                                  <div>
                                    <span className="badge badge-ok">
                                      −{formatInr(h.total_covered_inr)} ({h.coverage_percent}%)
                                    </span>
                                  </div>
                                ) : (
                                  <div className="muted" style={{ fontSize: "0.71rem" }}>
                                    {selectedPolicies.length > 0 ? "No deduction" : "Full bill"}
                                  </div>
                                )}
                              </td>
                              <td className="nowrap">
                                <button
                                  type="button"
                                  className="btn btn-primary btn-sm"
                                  onClick={() => onAddHospitalPlan(h, specialty)}
                                >
                                  + Plan
                                </button>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : null}
                </section>
              )}

              {/* RANKED HOSPITALS */}
              {suggested.length > 0 && (
                <section className="card" style={{ marginBottom: 16 }}>
                  <div className="card-header" style={{ marginBottom: 10 }}>
                    <div>
                      <h2>Recommended Hospitals ({suggested.length})</h2>
                      <p className="muted">
                        Ranked by distance, estimated cost, facilities, and scheme compatibility.
                      </p>
                    </div>
                  </div>
                  <div className="popout-hosp-grid">
                    {suggested.map((h) => {
                      const maps = h.maps_url || buildMapsUrl(h.latitude, h.longitude);
                      const tel = sanitizeTelHref(h.phone);
                      return (
                        <article className="popout-hosp-card" key={h.hospital_id}>
                          <img
                            src={getHospitalImage(h)}
                            alt={h.name}
                            className="popout-hosp-img"
                          />
                          <div style={{ padding: 12, display: "flex", flexDirection: "column", gap: 6, flex: 1 }}>
                            <div className="inline-meta" style={{ marginTop: 0 }}>
                              <span className="badge badge-solid">{humanizeLabel(h.category)}</span>
                              {h.distance_km != null && (
                                <span className="badge">{h.distance_km} km</span>
                              )}
                              {h.expected_cost_inr != null && (
                                <span className="badge badge-ok">~{formatInr(h.expected_cost_inr)}</span>
                              )}
                              {h.confidence_level && (
                                <span className="badge badge-info">
                                  Conf: {humanizeLabel(h.confidence_level)}
                                </span>
                              )}
                            </div>
                            <strong style={{ fontSize: "0.94rem", color: "var(--text)" }}>
                              {h.name}
                            </strong>
                            {(() => {
                              const reasons =
                                result?.lang === "hi" && Array.isArray(h.why_recommended_hi) && h.why_recommended_hi.length > 0
                                  ? h.why_recommended_hi
                                  : h.why_recommended_en || [];
                              return reasons.length > 0 ? (
                                <ul className="muted" style={{ fontSize: "0.76rem", margin: "2px 0 0", paddingLeft: 16 }}>
                                  {reasons.map((r, rIdx) => (
                                    <li key={rIdx}>{r}</li>
                                  ))}
                                </ul>
                              ) : null;
                            })()}
                            <div className="hosp-card-actions">
                              <button
                                type="button"
                                className="btn btn-primary btn-sm"
                                onClick={() => onAddHospitalPlan(h, specialty)}
                              >
                                + Add to Plan
                              </button>
                              <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                onClick={() => {
                                  onClose();
                                  onJumpToHospital(h.hospital_id);
                                }}
                              >
                                View
                              </button>
                              {maps && (
                                <a className="btn btn-secondary btn-sm" href={maps} target="_blank" rel="noreferrer">
                                  Map ↗
                                </a>
                              )}
                              {tel && (
                                <a className="btn btn-secondary btn-sm" href={tel}>
                                  Call
                                </a>
                              )}
                            </div>
                          </div>
                        </article>
                      );
                    })}
                  </div>
                </section>
              )}

              {/* INTERACTIVE MAP */}
              <section className="card" style={{ marginBottom: 16 }}>
                <div className="card-header" style={{ marginBottom: 10 }}>
                  <div>
                    <h2>Nearby Map View</h2>
                    <p className="muted">
                      Hover pins for hospitals, labs, Jan Aushadhi shops, blood banks, and ambulances.
                    </p>
                  </div>
                </div>
                <FacilityMap
                  hospitals={suggested.length > 0 ? suggested : allMapData?.hospitals || []}
                  labs={allMapData?.labs || []}
                  stores={allMapData?.stores || []}
                  bloodBanks={allMapData?.bloodBanks || []}
                  ambulances={allMapData?.ambulances || []}
                  coords={coords}
                  highlightedHospitalId={suggested[0]?.hospital_id || null}
                  height={270}
                  compact
                />
              </section>

              {/* 5-STEP CARE JOURNEY */}
              {journey.length > 0 && (
                <section className="card" style={{ marginBottom: 8 }}>
                  <h3 style={{ margin: "0 0 8px", fontSize: "1rem" }}>
                    5-Step Care &amp; Savings Plan
                  </h3>
                  <div className="journey-list">
                    {journey.map((step, idx) => (
                      <div className="journey-step" key={idx}>
                        <div className="step-num">{step.step || idx + 1}</div>
                        <div>
                          <strong>{step.title || step.action}</strong>
                          {step.detail && <div className="muted">{step.detail}</div>}
                        </div>
                      </div>
                    ))}
                  </div>
                </section>
              )}

              {result.disclaimer && (
                <p className="disclaimer">{result.disclaimer}</p>
              )}
            </>
          )}
        </div>

        <form className="popout-footer" onSubmit={handleFollowUpSubmit}>
          <button
            type="button"
            className="chatbot-mic-btn"
            onClick={onStartVoice}
            title="Speak follow-up"
            aria-label="Speak follow-up query"
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#043b27" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
              <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
              <line x1="12" x2="12" y1="19" y2="22" />
            </svg>
          </button>
          <input
            id="popout-followup-input"
            name="popout_followup"
            type="text"
            value={followUp}
            onChange={(e) => setFollowUp(e.target.value)}
            placeholder="Ask a follow-up in English, Hindi, or Hinglish…"
          />
          <button type="submit" className="btn btn-lime btn-sm">
            Search
          </button>
        </form>
      </div>
    </div>
  );
}
