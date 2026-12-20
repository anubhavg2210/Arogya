import React, { useEffect, useState } from "react";
import { apiFetch, formatInr } from "../api/client";

export default function FacilitiesLabsPage({ coords }) {
  // Hospitals
  const [hospSpecialty, setHospSpecialty] = useState("");
  const [hospCategory, setHospCategory] = useState("");
  const [hospitals, setHospitals] = useState([]);
  const [hospLoading, setHospLoading] = useState(false);
  const [hospError, setHospError] = useState("");

  // Labs & imaging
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
      if (coords.enabled && coords.lat && coords.lng) {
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
      if (coords.enabled && coords.lat && coords.lng) {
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

  return (
    <div>
      <section className="card">
        <div className="card-header">
          <div>
            <h2>Hospital Directory</h2>
            <p className="muted">Filter Bhopal hospitals by specialty, ownership category, and cashless schemes.</p>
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
            <label className="field">
              Specialty
              <input
                type="text"
                value={hospSpecialty}
                onChange={(e) => setHospSpecialty(e.target.value)}
                placeholder="e.g. Cardiology, Orthopedics, ENT"
              />
            </label>
            <label className="field">
              Ownership Category
              <select
                value={hospCategory}
                onChange={(e) => setHospCategory(e.target.value)}
              >
                <option value="">All Categories</option>
                <option value="govt">govt</option>
                <option value="trust">trust</option>
                <option value="private">private</option>
                <option value="corporate">corporate</option>
              </select>
            </label>
            <div className="actions" style={{ alignSelf: "end", marginTop: 0 }}>
              <button type="submit" className="btn btn-primary" disabled={hospLoading}>
                {hospLoading ? "Searching..." : "Search Hospitals"}
              </button>
            </div>
          </div>
        </form>

        {hospError && <div className="alert alert-err" style={{ marginTop: 12 }}>{hospError}</div>}

        <div className="table-wrap" style={{ marginTop: 14 }}>
          <table>
            <thead>
              <tr>
                <th>Hospital</th>
                <th>Category</th>
                <th>Distance</th>
                <th>Specialties</th>
                <th>Cashless Schemes</th>
                <th>ABDM</th>
              </tr>
            </thead>
            <tbody>
              {hospitals.length === 0 ? (
                <tr>
                  <td colSpan={6} className="muted">No hospitals matched your filters.</td>
                </tr>
              ) : (
                hospitals.map((h) => (
                  <tr key={h.hospital_id}>
                    <td>
                      <strong>{h.name}</strong>
                      <div className="muted">{h.address}</div>
                    </td>
                    <td><span className="badge">{h.category}</span></td>
                    <td>{h.distance_km != null ? `${h.distance_km} km` : "—"}</td>
                    <td>{(h.specialties || []).join(", ") || "—"}</td>
                    <td>{(h.cashless_schemes || []).join(", ") || "—"}</td>
                    <td>
                      <span className={`badge ${h.abdm_enabled ? "badge-ok" : ""}`}>
                        {h.abdm_enabled ? "Enabled" : "No / Unknown"}
                      </span>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Diagnostic Labs &amp; Imaging Savings</h2>
            <p className="muted">
              Compare pathology &amp; imaging centers (X-Ray, Ultrasound, MRI, CT Scan) against average hospital prices.
            </p>
          </div>
          <span className="badge badge-info">GET /api/labs/nearby</span>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            fetchLabs();
          }}
        >
          <div className="form-grid">
            <label className="field">
              Test / Scan Name
              <input
                type="text"
                value={testName}
                onChange={(e) => setTestName(e.target.value)}
                placeholder="e.g. X-Ray, Ultrasound, MRI, CBC, LFT"
              />
            </label>
            <label className="field">
              Category
              <select
                value={testCategory}
                onChange={(e) => setTestCategory(e.target.value)}
              >
                <option value="">All Categories</option>
                <option value="xray">xray</option>
                <option value="ultrasound">ultrasound</option>
                <option value="mri">mri</option>
                <option value="ct_scan">ct_scan</option>
                <option value="blood_panel">blood_panel</option>
                <option value="biochemistry">biochemistry</option>
                <option value="diabetes">diabetes</option>
                <option value="hormone">hormone</option>
                <option value="urine">urine</option>
                <option value="vitamin">vitamin</option>
                <option value="infectious">infectious</option>
                <option value="inflammation">inflammation</option>
              </select>
            </label>
            <label className="check-row">
              <input
                type="checkbox"
                checked={nablOnly}
                onChange={(e) => setNablOnly(e.target.checked)}
              />
              NABL Accredited Only
            </label>
            <div className="actions" style={{ alignSelf: "end", marginTop: 0 }}>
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
            labs.map((lab) => (
              <div
                key={lab.lab_id}
                style={{
                  border: "1px solid var(--border)",
                  borderRadius: 10,
                  padding: 14,
                  marginBottom: 12,
                  background: "var(--surface-alt)",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
                  <div>
                    <strong>{lab.name}</strong>{" "}
                    <span className="badge">{lab.lab_type}</span>{" "}
                    {lab.nabl_accredited && <span className="badge badge-ok">NABL</span>}
                    <div className="muted">{lab.address}</div>
                  </div>
                  <div className="muted">
                    {lab.distance_km != null ? `${lab.distance_km} km away` : "Location off"} · TAT:{" "}
                    {lab.report_turnaround_hrs != null ? `${lab.report_turnaround_hrs}h` : "—"}
                  </div>
                </div>

                {Array.isArray(lab.tests) && lab.tests.length > 0 && (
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
                            <td><span className="badge">{t.category}</span></td>
                            <td><strong>{formatInr(t.lab_price_inr)}</strong></td>
                            <td>{formatInr(t.avg_hospital_price_inr)}</td>
                            <td>
                              {t.savings_inr != null ? (
                                <span className="badge badge-ok">
                                  Save {formatInr(t.savings_inr)} ({t.savings_percent}%)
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
                )}
              </div>
            ))
          )}
        </div>
      </section>
    </div>
  );
}
