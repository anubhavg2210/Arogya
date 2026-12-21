import React, { useEffect, useState } from "react";
import {
  apiFetch,
  buildMapsUrl,
  formatInr,
  formatPercent,
  humanizeLabel,
  sanitizeTelHref,
} from "../api/client";
import FacilityMap from "./FacilityMap";

export default function DiagnosticLabsPage({ coords, allMapData = {} }) {
  const [testName, setTestName] = useState("");
  const [testCategory, setTestCategory] = useState("");
  const [nablOnly, setNablOnly] = useState(false);
  const [labs, setLabs] = useState([]);
  const [labsLoading, setLabsLoading] = useState(false);
  const [labsError, setLabsError] = useState("");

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
    fetchLabs();
  }, [coords.enabled, coords.lat, coords.lng]);

  return (
    <div>
      <FacilityMap
        hospitals={allMapData.hospitals || []}
        labs={labs}
        stores={allMapData.stores || []}
        bloodBanks={allMapData.bloodBanks || []}
        ambulances={allMapData.ambulances || []}
        coords={coords}
        defaultLayers={{
          hospitals: false,
          labs: true,
          stores: false,
          bloodBanks: false,
          ambulances: false,
        }}
        height={340}
        title="Diagnostic & Imaging Labs Map"
        subtitle="Hover any blue lab pin for accreditation and home-collection info. Toggle other layers to compare against nearby hospitals and Jan Aushadhi Kendras."
      />

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Save on Tests: Nearest Diagnostic &amp; Imaging Labs ({labs.length})</h2>
            <p className="muted">
              Hospital tests are often costlier than independent labs (Dr. Lal PathLabs, X-Ray, Ultrasound, MRI centers). Compare rates before you pay.
            </p>
          </div>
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

        {labsError && (
          <div className="alert alert-err" style={{ marginTop: 12 }}>
            {labsError}
          </div>
        )}

        <div style={{ marginTop: 14 }}>
          {labs.length === 0 && !labsLoading ? (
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
                                <td>
                                  <span className="badge">{humanizeLabel(t.category)}</span>
                                </td>
                                <td className="nowrap">
                                  <strong>{formatInr(t.lab_price_inr)}</strong>
                                </td>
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
