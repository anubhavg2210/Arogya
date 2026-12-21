import React, { useEffect, useState } from "react";
import {
  apiFetch,
  buildMapsUrl,
  formatInr,
  formatPercent,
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
}) {
  const [hospSpecialty, setHospSpecialty] = useState("");
  const [hospCategory, setHospCategory] = useState("");
  const [emergencyOnly, setEmergencyOnly] = useState(false);
  const [abdmOnly, setAbdmOnly] = useState(false);
  const [hospitals, setHospitals] = useState([]);
  const [hospLoading, setHospLoading] = useState(false);
  const [hospError, setHospError] = useState("");
  const [expandedDoctorsId, setExpandedDoctorsId] = useState(null);
  const [addedFeedbackId, setAddedFeedbackId] = useState(null);

  const [testName, setTestName] = useState("");
  const [testCategory, setTestCategory] = useState("");
  const [nablOnly, setNablOnly] = useState(false);
  const [labs, setLabs] = useState([]);
  const [labsLoading, setLabsLoading] = useState(false);
  const [labsError, setLabsError] = useState("");

  const fetchHospitals = async () => {
    setHospLoading(true);
    setHospError("");
    try {
      const p = new URLSearchParams({ limit: "30" });
      if (hospSpecialty.trim()) p.set("specialty", hospSpecialty.trim());
      if (hospCategory) p.set("category", hospCategory);
      if (emergencyOnly) p.set("emergency", "true");
      if (abdmOnly) p.set("abdm_enabled", "true");
      if (coords.enabled && coords.lat !== "" && coords.lng !== "") {
        p.set("lat", coords.lat);
        p.set("lng", coords.lng);
      }
      const res = await apiFetch(`/api/hospitals?${p.toString()}`);
      setHospitals(res.data || []);
    } catch (err) {
      setHospError(err.message);
    } finally {
      setHospLoading(false);
    }
  };

  const fetchLabs = async () => {
    setLabsLoading(true);
    setLabsError("");
    try {
      const p = new URLSearchParams({ limit: "30" });
      if (testName.trim()) p.set("test_name", testName.trim());
      if (testCategory) p.set("category", testCategory);
      if (nablOnly) p.set("nabl_accredited", "true");
      if (coords.enabled && coords.lat !== "" && coords.lng !== "") {
        p.set("lat", coords.lat);
        p.set("lng", coords.lng);
      }
      const res = await apiFetch(`/api/labs/nearby?${p.toString()}`);
      setLabs(res.data || []);
    } catch (err) {
      setLabsError(err.message);
    } finally {
      setLabsLoading(false);
    }
  };

  useEffect(() => {
    fetchHospitals();
    fetchLabs();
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
        labs={labs}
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
          <span className="badge badge-info">GET /api/hospitals</span>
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

      {/* SECTION 2: NEAREST DIAGNOSTIC & IMAGING LABS ON FRONT TAB */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2>Save on Tests: Nearest Diagnostic &amp; Imaging Labs</h2>
            <p className="muted">
              Hospital tests are often costlier than independent labs (Dr. Lal PathLabs, X-Ray, Ultrasound, MRI centers). Compare rates before you pay.
            </p>
          </div>
          <span className="badge badge-info">GET /api/labs/nearby</span>
        </div>

        <div className="lab-hero-strip">
          <img src="/images/hosp_lab.jpg" alt="Diagnostic and imaging laboratory interior" />
          <div>
            <strong>Why check independent labs first?</strong>
            <p className="muted" style={{ margin: "4px 0 0" }}>
              Bhopal diagnostic centers in our dataset show <strong>38%–50% lower</strong> indicative rates on routine blood panels, X-Rays, ultrasounds, and MRIs compared to average hospital rates.
            </p>
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            fetchLabs();
          }}
          style={{ marginTop: 14 }}
        >
          <div className="form-grid">
            <label className="field" htmlFor="lab-test-name">
              Test / Scan Name
              <input
                id="lab-test-name"
                name="test_name"
                type="text"
                value={testName}
                onChange={(e) => setTestName(e.target.value)}
                placeholder="e.g. X-Ray, Ultrasound, MRI, CBC, LFT"
              />
            </label>
            <label className="field" htmlFor="lab-test-category">
              Category
              <select
                id="lab-test-category"
                name="test_category"
                value={testCategory}
                onChange={(e) => setTestCategory(e.target.value)}
              >
                <option value="">All Categories</option>
                <option value="xray">X-Ray</option>
                <option value="ultrasound">Ultrasound</option>
                <option value="mri">MRI</option>
                <option value="ct_scan">CT Scan</option>
                <option value="blood_panel">Blood Panel</option>
                <option value="biochemistry">Biochemistry</option>
                <option value="diabetes">Diabetes</option>
                <option value="hormone">Hormone</option>
                <option value="urine">Urine</option>
                <option value="vitamin">Vitamin</option>
                <option value="infectious">Infectious</option>
                <option value="inflammation">Inflammation</option>
              </select>
            </label>
            <label className="check-row" htmlFor="lab-nabl-only">
              <input
                id="lab-nabl-only"
                name="nabl_accredited"
                type="checkbox"
                checked={nablOnly}
                onChange={(e) => setNablOnly(e.target.checked)}
              />
              <span>NABL Accredited Only</span>
            </label>
            <div className="actions actions-end">
              <button type="submit" className="btn btn-primary" disabled={labsLoading}>
                {labsLoading ? "Searching..." : "Search Labs & Tests"}
              </button>
            </div>
          </div>
        </form>

        {labsError && <div className="alert alert-err" style={{ marginTop: 12 }}>{labsError}</div>}

        <div style={{ marginTop: 14 }}>
          {labs.length === 0 ? (
            <p className="muted">No diagnostic labs matched your filters.</p>
          ) : (
            labs.map((lab) => {
              const tel = sanitizeTelHref(lab.phone);
              const maps = buildMapsUrl(lab.latitude, lab.longitude);
              return (
                <div className="lab-card" key={lab.lab_id}>
                  <div className="lab-card-head">
                    <div>
                      <div className="inline-meta" style={{ marginTop: 0 }}>
                        <strong>{lab.name}</strong>
                        <span className="badge">{humanizeLabel(lab.lab_type)}</span>
                        {lab.nabl_accredited && <span className="badge badge-ok">NABL</span>}
                        {lab.home_collection && (
                          <span className="badge badge-info">Home Collection</span>
                        )}
                      </div>
                      <div className="muted">{lab.address}</div>
                      {(tel || maps) && (
                        <div className="meta-links">
                          {tel && (
                            <a className="contact-link" href={tel}>
                              {lab.phone}
                            </a>
                          )}
                          {maps && (
                            <a className="map-link" href={maps} target="_blank" rel="noreferrer">
                              Directions ↗
                            </a>
                          )}
                        </div>
                      )}
                    </div>
                    <div className="muted nowrap">
                      {lab.distance_km != null ? `${lab.distance_km} km away` : "Location off"} · TAT:{" "}
                      {lab.report_turnaround_hrs != null ? `${lab.report_turnaround_hrs}h` : "—"}
                    </div>
                  </div>

                  {Array.isArray(lab.tests) && lab.tests.length > 0 && (
                    <>
                      <p className="mobile-scroll-hint" style={{ marginTop: 8 }}>
                        Swipe table horizontally to view savings →
                      </p>
                      <div className="table-wrap" style={{ marginTop: 10 }}>
                        <table>
                          <thead>
                            <tr>
                              <th>Test</th>
                              <th>Category</th>
                              <th>Lab Price</th>
                              <th>Hospital Avg</th>
                              <th>Savings</th>
                              <th>Fasting Required</th>
                            </tr>
                          </thead>
                          <tbody>
                            {lab.tests.map((t) => (
                              <tr key={t.test_id}>
                                <td>{t.test_name}</td>
                                <td><span className="badge">{humanizeLabel(t.category)}</span></td>
                                <td className="nowrap"><strong>{formatInr(t.lab_price_inr)}</strong></td>
                                <td className="nowrap">{formatInr(t.avg_hospital_price_inr)}</td>
                                <td className="nowrap">
                                  {t.savings_inr != null ? (
                                    <span className="badge badge-ok">
                                      Save {formatInr(t.savings_inr)} ({formatPercent(t.savings_percent)})
                                    </span>
                                  ) : (
                                    "—"
                                  )}
                                </td>
                                <td>
                                  {t.fasting_required === true ? (
                                    <span className="badge">Yes</span>
                                  ) : t.fasting_required === false ? (
                                    <span className="badge badge-ok">No</span>
                                  ) : (
                                    <span className="badge badge-warn">Confirm with lab</span>
                                  )}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </>
                  )}
                </div>
              );
            })
          )}
        </div>
      </section>
    </div>
  );
}
