import React, { useEffect, useState } from "react";
import {
  apiFetch,
  buildMapsUrl,
  formatInr,
  humanizeLabel,
  sanitizeTelHref,
} from "../api/client";
import { getHospitalImage } from "../state/healthStore";
import FacilityMap from "./FacilityMap";

export default function HospitalsDiscoveryPage({
  coords,
  selectedMember,
  allMapData = {},
  highlightedHospitalId,
  onClearHighlight,
  onAddHospitalPlan,
  onNavigateTab,
}) {
  const [hospSpecialty, setHospSpecialty] = useState("");
  const [hospCategory, setHospCategory] = useState("");
  const [maxDistanceKm, setMaxDistanceKm] = useState("");
  const [maxFeeInr, setMaxFeeInr] = useState("");
  const [facilityFilter, setFacilityFilter] = useState("");
  const [schemeFilter, setSchemeFilter] = useState("");
  const [availableDay, setAvailableDay] = useState("");
  const [emergencyOnly, setEmergencyOnly] = useState(false);
  const [abdmOnly, setAbdmOnly] = useState(false);
  const [hospitals, setHospitals] = useState([]);
  const [hospLoading, setHospLoading] = useState(false);
  const [hospError, setHospError] = useState("");
  const [expandedDoctorsId, setExpandedDoctorsId] = useState(null);
  const [addedFeedbackId, setAddedFeedbackId] = useState(null);
  const [compareIds, setCompareIds] = useState([]);
  const [compareResult, setCompareResult] = useState(null);
  const [compareError, setCompareError] = useState("");
  const [compareLoading, setCompareLoading] = useState(false);

  const fetchHospitals = async () => {
    setHospLoading(true);
    setHospError("");
    try {
      const p = new URLSearchParams({ limit: "30" });
      if (hospSpecialty.trim()) p.set("specialty", hospSpecialty.trim());
      if (hospCategory) p.set("category", hospCategory);
      if (facilityFilter.trim()) p.set("facility", facilityFilter.trim());
      if (schemeFilter.trim()) p.set("cashless_scheme", schemeFilter.trim());
      if (maxFeeInr !== "") p.set("max_fee_inr", maxFeeInr);
      if (availableDay) p.set("available_day", availableDay);
      if (emergencyOnly) p.set("emergency", "true");
      if (abdmOnly) p.set("abdm_enabled", "true");
      if (coords.enabled && coords.lat !== "" && coords.lng !== "") {
        p.set("lat", coords.lat);
        p.set("lng", coords.lng);
        if (maxDistanceKm !== "" && Number(maxDistanceKm) > 0) {
          p.set("max_distance_km", maxDistanceKm);
        }
      }
      const res = await apiFetch(`/api/hospitals?${p.toString()}`);
      setHospitals(res.data || []);
    } catch (err) {
      setHospError(err.message);
    } finally {
      setHospLoading(false);
    }
  };

  const handleCompareSelected = async () => {
    if (compareIds.length < 2) {
      setCompareError("Select 2 to 4 hospitals to compare.");
      return;
    }
    setCompareLoading(true);
    setCompareError("");
    try {
      const body = {
        hospital_ids: compareIds,
        preferences: {
          specialty: hospSpecialty.trim() || null,
          budget_priority: "medium",
          distance_priority: coords.enabled ? "medium" : "low",
          emergency_required: emergencyOnly,
          abdm_preferred: abdmOnly,
        },
      };
      if (coords.enabled && coords.lat !== "" && coords.lng !== "") {
        body.lat = Number(coords.lat);
        body.lng = Number(coords.lng);
      }
      const res = await apiFetch("/api/hospitals/compare", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      setCompareResult(res.data);
    } catch (err) {
      setCompareError(err.message);
    } finally {
      setCompareLoading(false);
    }
  };

  useEffect(() => {
    fetchHospitals();
  }, [coords.enabled, coords.lat, coords.lng]);

  useEffect(() => {
    if (!highlightedHospitalId || hospitals.length === 0) return;
    const el = document.getElementById(`hosp-card-${highlightedHospitalId}`);
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [highlightedHospitalId, hospitals]);

  const handleSelectPlan = (h) => {
    const added = onAddHospitalPlan(h);
    if (added === false) return;
    setAddedFeedbackId(h.hospital_id);
    setTimeout(() => setAddedFeedbackId(null), 2200);
  };

  return (
    <div>
      {highlightedHospitalId && (
        <div className="alert alert-info" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
          <span>
            Showing highlighted hospital <strong>{highlightedHospitalId}</strong> linked from your AI assistant / plan.
          </span>
          <button type="button" className="btn btn-secondary btn-sm" onClick={onClearHighlight}>
            Dismiss
          </button>
        </div>
      )}

      {/* INTERACTIVE MULTI-LAYER HEALTHCARE MAP */}
      <FacilityMap
        hospitals={hospitals}
        labs={allMapData.labs || []}
        stores={allMapData.stores || []}
        bloodBanks={allMapData.bloodBanks || []}
        ambulances={allMapData.ambulances || []}
        coords={coords}
        highlightedHospitalId={highlightedHospitalId}
      />

      {/* SECTION 1: REGISTERED HOSPITALS WITH PHOTOS */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2>Registered Hospitals in Bhopal ({hospitals.length})</h2>
            <p className="muted">
              Browse facilities, doctors, cashless schemes, directions, and add directly to{" "}
              <strong>{selectedMember?.name ? `${selectedMember.name}'s` : "your"}</strong> care plan.
            </p>
          </div>
          <div className="header-controls">
            {onNavigateTab && (
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => onNavigateTab("labs")}
              >
                Save on Lab Tests →
              </button>
            )}
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            fetchHospitals();
          }}
        >
          <div className="form-grid">
            <label className="field" htmlFor="hosp-specialty">
              Specialty
              <input
                id="hosp-specialty"
                name="specialty"
                type="text"
                value={hospSpecialty}
                onChange={(e) => setHospSpecialty(e.target.value)}
                placeholder="e.g. Cardiology, Orthopedics, ENT"
              />
            </label>
            <label className="field" htmlFor="hosp-category">
              Ownership Category
              <select
                id="hosp-category"
                name="hospital_category"
                value={hospCategory}
                onChange={(e) => setHospCategory(e.target.value)}
              >
                <option value="">All Categories</option>
                <option value="govt">Government</option>
                <option value="trust">Trust</option>
                <option value="private">Private</option>
                <option value="corporate">Corporate</option>
              </select>
            </label>
            <label className="field" htmlFor="hosp-max-dist">
              Max Distance (km)
              <input
                id="hosp-max-dist"
                type="number"
                min="1"
                max="100"
                value={maxDistanceKm}
                onChange={(e) => setMaxDistanceKm(e.target.value)}
                placeholder="Requires location"
              />
            </label>
            <label className="field" htmlFor="hosp-max-fee">
              Max Doctor Fee (INR)
              <input
                id="hosp-max-fee"
                type="number"
                min="0"
                value={maxFeeInr}
                onChange={(e) => setMaxFeeInr(e.target.value)}
                placeholder="e.g. 500"
              />
            </label>
            <label className="field" htmlFor="hosp-facility">
              Service / Facility
              <input
                id="hosp-facility"
                type="text"
                value={facilityFilter}
                onChange={(e) => setFacilityFilter(e.target.value)}
                placeholder="e.g. ICU, MRI, Dialysis"
              />
            </label>
            <label className="field" htmlFor="hosp-scheme">
              Cashless Scheme
              <input
                id="hosp-scheme"
                type="text"
                value={schemeFilter}
                onChange={(e) => setSchemeFilter(e.target.value)}
                placeholder="e.g. PM-JAY, CGHS, LIC"
              />
            </label>
            <label className="field" htmlFor="hosp-day">
              Doctor Availability
              <select
                id="hosp-day"
                value={availableDay}
                onChange={(e) => setAvailableDay(e.target.value)}
              >
                <option value="">Any Day</option>
                <option value="Mon">Monday</option>
                <option value="Tue">Tuesday</option>
                <option value="Wed">Wednesday</option>
                <option value="Thu">Thursday</option>
                <option value="Fri">Friday</option>
                <option value="Sat">Saturday</option>
                <option value="Sun">Sunday</option>
              </select>
            </label>
            <label className="check-row" htmlFor="hosp-er-only">
              <input
                id="hosp-er-only"
                name="emergency_only"
                type="checkbox"
                checked={emergencyOnly}
                onChange={(e) => setEmergencyOnly(e.target.checked)}
              />
              <span>24x7 Emergency Only</span>
            </label>
            <label className="check-row" htmlFor="hosp-abdm-only">
              <input
                id="hosp-abdm-only"
                name="abdm_only"
                type="checkbox"
                checked={abdmOnly}
                onChange={(e) => setAbdmOnly(e.target.checked)}
              />
              <span>ABDM Scan &amp; Share</span>
            </label>
            <div className="actions actions-end">
              <button type="submit" className="btn btn-primary" disabled={hospLoading}>
                {hospLoading ? "Filtering..." : "Filter Hospitals"}
              </button>
            </div>
          </div>
        </form>

        {hospError && <div className="alert alert-err" style={{ marginTop: 12 }}>{hospError}</div>}

        {compareIds.length > 0 && (
          <div className="alert alert-info" style={{ marginTop: 12, display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <span>
              <strong>{compareIds.length}</strong> hospital(s) selected for side-by-side comparison (2–4 max).
            </span>
            <div style={{ display: "flex", gap: 8 }}>
              <button
                type="button"
                className="btn btn-primary btn-sm"
                disabled={compareLoading || compareIds.length < 2}
                onClick={handleCompareSelected}
              >
                {compareLoading ? "Comparing..." : "Compare Selected"}
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => {
                  setCompareIds([]);
                  setCompareResult(null);
                  setCompareError("");
                }}
              >
                Clear
              </button>
            </div>
          </div>
        )}
        {compareError && <div className="alert alert-err" style={{ marginTop: 10 }}>{compareError}</div>}

        {compareResult && (
          <div className="subpanel" style={{ marginTop: 12 }}>
            <div className="card-header" style={{ marginBottom: 8 }}>
              <div>
                <h3 style={{ fontSize: "0.96rem", margin: 0 }}>
                  Side-by-Side Comparison ({compareResult.hospitals?.length || 0} hospitals)
                </h3>
                {compareResult.recommendation?.explanation && (
                  <p className="muted" style={{ fontSize: "0.82rem", margin: "4px 0 0" }}>
                    {compareResult.recommendation.explanation}
                  </p>
                )}
              </div>
              <span className="badge badge-info">
                {compareResult.recommendation?.label || "best match for selected preferences"}
              </span>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Hospital</th>
                    <th>Category</th>
                    <th>Distance</th>
                    <th>Consult Fee</th>
                    <th>ER / ABDM</th>
                    <th>Score</th>
                  </tr>
                </thead>
                <tbody>
                  {(() => {
                    const scoresById = {};
                    for (const sb of compareResult.recommendation?.score_breakdown || []) {
                      scoresById[sb.hospital_id] = sb.total_score;
                    }
                    return (compareResult.hospitals || []).map((ch) => (
                      <tr key={ch.hospital_id}>
                        <td>
                          <strong>{ch.name}</strong>
                          {compareResult.recommendation?.hospital_id === ch.hospital_id && (
                            <span className="badge badge-ok" style={{ marginLeft: 6 }}>Top Match</span>
                          )}
                        </td>
                        <td>{humanizeLabel(ch.category)}</td>
                        <td className="nowrap">{ch.distance_km != null ? `${ch.distance_km} km` : "—"}</td>
                        <td className="nowrap">{ch.min_consultation_fee_inr != null ? formatInr(ch.min_consultation_fee_inr) : "—"}</td>
                        <td className="nowrap">
                          {ch.emergency_available ? "24x7 ER" : "No ER"} · {ch.abdm_enabled ? "ABDM" : "—"}
                        </td>
                        <td className="nowrap">
                          <strong>{scoresById[ch.hospital_id] != null ? Number(scoresById[ch.hospital_id]).toFixed(1) : "—"}</strong>
                        </td>
                      </tr>
                    ));
                  })()}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {hospitals.length === 0 && !hospLoading ? (
          <p className="muted" style={{ marginTop: 14 }}>No hospitals matched your filters.</p>
        ) : (
          <div className="hosp-photo-grid" style={{ marginTop: 16 }}>
            {hospitals.map((h) => {
              const tel = sanitizeTelHref(h.phone);
              const maps = buildMapsUrl(h.latitude, h.longitude);
              const isHighlighted = highlightedHospitalId === h.hospital_id;
              const isDocsOpen = expandedDoctorsId === h.hospital_id;
              const justAdded = addedFeedbackId === h.hospital_id;
              return (
                <article
                  key={h.hospital_id}
                  id={`hosp-card-${h.hospital_id}`}
                  className={`hosp-card ${isHighlighted ? "highlighted" : ""}`}
                >
                  <div className="hosp-card-media">
                    <img
                      src={getHospitalImage(h)}
                      alt={`${h.name} illustrative facility photo`}
                      loading="lazy"
                    />
                    <div className="hosp-media-badges">
                      <span className="badge badge-solid">{humanizeLabel(h.category)}</span>
                      {h.emergency_available && (
                        <span className="badge badge-err">24x7 ER</span>
                      )}
                      {h.abdm_enabled && (
                        <span className="badge badge-ok">ABDM Ready</span>
                      )}
                    </div>
                    {h.distance_km != null && (
                      <div className="hosp-distance-pill">{h.distance_km} km</div>
                    )}
                  </div>

                  <div className="hosp-card-body">
                    <div className="hosp-card-title-row">
                      <h3>{h.name}</h3>
                      {h.rating != null && (
                        <span className="rating-pill" title="Illustrative rating">
                          ★ {Number(h.rating).toFixed(1)}
                        </span>
                      )}
                    </div>
                    <p className="hosp-address">{h.address || "Address unavailable"}</p>

                    {(h.operating_hours || (h.room_tiers || []).length > 0) && (
                      <div className="hosp-meta-line">
                        {h.operating_hours && <span>Hours: {h.operating_hours}</span>}
                        {(h.room_tiers || []).length > 0 && (
                          <span>Rooms: {h.room_tiers.join(", ")}</span>
                        )}
                      </div>
                    )}

                    {(h.specialties || []).length > 0 && (
                      <div className="hosp-group">
                        <div className="hosp-group-label">Specialties</div>
                        <div className="chip-list">
                          {h.specialties.slice(0, 6).map((s) => (
                            <span className="badge" key={s}>{s}</span>
                          ))}
                          {h.specialties.length > 6 && (
                            <span className="badge">+{h.specialties.length - 6}</span>
                          )}
                        </div>
                      </div>
                    )}

                    {(h.facilities || []).length > 0 && (
                      <div className="hosp-group">
                        <div className="hosp-group-label">Facilities</div>
                        <div className="chip-list">
                          {h.facilities.slice(0, 6).map((f) => (
                            <span className="badge badge-soft" key={f}>{f}</span>
                          ))}
                        </div>
                      </div>
                    )}

                    {(h.cashless_schemes || []).length > 0 && (
                      <div className="hosp-group">
                        <div className="hosp-group-label">Cashless / Schemes</div>
                        <div className="chip-list">
                          {h.cashless_schemes.map((s) => (
                            <span className="badge badge-info" key={s}>{s}</span>
                          ))}
                        </div>
                      </div>
                    )}

                    <div className="hosp-card-actions">
                      <label className="check-row" style={{ fontSize: "0.78rem", margin: 0 }}>
                        <input
                          type="checkbox"
                          checked={compareIds.includes(h.hospital_id)}
                          disabled={!compareIds.includes(h.hospital_id) && compareIds.length >= 4}
                          onChange={(e) => {
                            setCompareIds((prev) =>
                              e.target.checked
                                ? [...prev, h.hospital_id].slice(0, 4)
                                : prev.filter((id) => id !== h.hospital_id)
                            );
                          }}
                        />
                        <span>Compare</span>
                      </label>
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        onClick={() => handleSelectPlan(h)}
                      >
                        {justAdded
                          ? "✓ Added to Plan"
                          : `Add to ${selectedMember?.name?.split(" ")[0] || "Plan"}`}
                      </button>
                      {maps && (
                        <a
                          className="btn btn-secondary btn-sm"
                          href={maps}
                          target="_blank"
                          rel="noreferrer"
                        >
                          Follow Map ↗
                        </a>
                      )}
                      {tel && (
                        <a className="btn btn-secondary btn-sm" href={tel}>
                          Call
                        </a>
                      )}
                      {Array.isArray(h.doctors) && h.doctors.length > 0 && (
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() =>
                            setExpandedDoctorsId(isDocsOpen ? null : h.hospital_id)
                          }
                        >
                          {isDocsOpen ? "Hide Doctors" : `Doctors (${h.doctors.length})`}
                        </button>
                      )}
                    </div>

                    {isDocsOpen && Array.isArray(h.doctors) && h.doctors.length > 0 && (
                      <div className="hosp-doctors-box">
                        {h.doctors.map((d) => (
                          <div className="doctor-row" key={d.doctor_id}>
                            <div>
                              <strong>{d.name}</strong>
                              <div className="muted">
                                {d.specialty} · {d.qualification || "—"}
                                {d.experience_years != null ? ` · ${d.experience_years} yrs` : ""}
                              </div>
                              <div className="muted">
                                {(d.availability_days || []).join(", ")}
                                {d.timing_slot ? ` · ${d.timing_slot}` : ""}
                              </div>
                            </div>
                            <span className="badge badge-info nowrap">
                              {d.consultation_fee_inr != null
                                ? formatInr(d.consultation_fee_inr)
                                : "Fee N/A"}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        )}
        <p className="disclaimer">
          Hospital photos are illustrative category images for demonstration. Confirm live facilities, timings, cashless empanelment, and ABDM Scan &amp; Share availability with the hospital directly.
        </p>
      </section>
    </div>
  );
}
