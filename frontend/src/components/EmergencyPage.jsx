import React, { useEffect, useState } from "react";
import {
  apiFetch,
  buildMapsUrl,
  formatInr,
  humanizeLabel,
  sanitizeTelHref,
} from "../api/client";
import FacilityMap from "./FacilityMap";

const BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"];

function stockBadgeClass(val) {
  if (!val) return "";
  const s = String(val).toLowerCase();
  if (s === "available") return "badge-ok";
  if (s === "low") return "badge-warn";
  if (s === "out_of_stock" || s === "unavailable" || s === "0") return "badge-err";
  return "";
}

export default function EmergencyPage({ coords, allMapData = {} }) {
  const [bloodGroup, setBloodGroup] = useState("");
  const [ambulances, setAmbulances] = useState([]);
  const [bloodBanks, setBloodBanks] = useState([]);
  const [emergHospitals, setEmergHospitals] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const loadEmergencyData = async (bg = bloodGroup) => {
    setLoading(true);
    setError("");
    try {
      const baseParams = new URLSearchParams({ limit: "20" });
      if (coords.enabled && coords.lat !== "" && coords.lng !== "") {
        baseParams.set("lat", coords.lat);
        baseParams.set("lng", coords.lng);
      }
      const bbParams = new URLSearchParams(baseParams);
      if (bg) bbParams.set("blood_group", bg);

      const [ambRes, bbRes, hospRes] = await Promise.all([
        apiFetch(`/api/emergency/ambulances?${baseParams.toString()}`),
        apiFetch(`/api/emergency/blood-banks?${bbParams.toString()}`),
        apiFetch(`/api/emergency/hospitals?${baseParams.toString()}`),
      ]);
      setAmbulances(ambRes.data || []);
      setBloodBanks(bbRes.data || []);
      setEmergHospitals(hospRes.data || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadEmergencyData();
  }, [coords.enabled, coords.lat, coords.lng]);

  const nearestAmb = ambulances[0] || null;

  return (
    <div>
      <section className="emergency-hero">
        <div style={{ minWidth: 0, flex: "1 1 260px" }}>
          <div className="emergency-kicker">24×7 Emergency Assistance</div>
          <h2 style={{ margin: "4px 0 6px", fontSize: "1.35rem" }}>
            Need an Ambulance Right Now?
          </h2>
          <p style={{ margin: 0, fontSize: "0.9rem", opacity: 0.92 }}>
            {nearestAmb
              ? `Nearest listed service: ${nearestAmb.service_name}${nearestAmb.distance_km != null ? ` (${nearestAmb.distance_km} km away)` : ""}. Tap to open your phone dialer directly.`
              : "Tap below to open your phone dialer for official emergency dispatch (108 / 112)."}
          </p>
          <div style={{ fontSize: "0.78rem", opacity: 0.85, marginTop: 6 }}>
            Informational directory only — no live dispatch or booking is performed by this app.
          </div>
        </div>
        <div className="emergency-cta-group">
          <a
            className="btn-emergency-dial"
            href={nearestAmb?.tel_link || "tel:108"}
          >
            🚑 Call Ambulance ({nearestAmb?.phone || "108"})
          </a>
          <a className="btn-emergency-alt" href="tel:108">
            Call 108 (Govt)
          </a>
          <a className="btn-emergency-alt" href="tel:112">
            Call 112
          </a>
        </div>
      </section>

      {error && <div className="alert alert-err">{error}</div>}

      <FacilityMap
        hospitals={emergHospitals}
        labs={allMapData.labs || []}
        stores={allMapData.stores || []}
        bloodBanks={bloodBanks}
        ambulances={ambulances}
        coords={coords}
        defaultLayers={{
          hospitals: true,
          labs: false,
          stores: false,
          bloodBanks: true,
          ambulances: true,
        }}
        height={340}
        title="Emergency Map — Ambulances, ER Hospitals & Blood Banks"
        subtitle="Hover pins for phone numbers, vehicle type, and blood stock snapshot. Toggle layers to also show labs and Jan Aushadhi medical shops."
      />

      <div className="grid-2">
        <section className="card">
          <div className="card-header">
            <div>
              <h2>Ambulance Directory</h2>
              <p className="muted">24x7 &amp; local ambulance contacts.</p>
            </div>
            <span className="badge badge-info">GET /api/emergency/ambulances</span>
          </div>
          <p className="mobile-scroll-hint">Swipe table horizontally for rates &amp; distance →</p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Service</th>
                  <th>Phone</th>
                  <th>Type</th>
                  <th>Rate/km</th>
                  <th>Distance</th>
                </tr>
              </thead>
              <tbody>
                {ambulances.map((a) => {
                  const maps = buildMapsUrl(a.latitude, a.longitude);
                  return (
                    <tr key={a.ambulance_id}>
                      <td>
                        <strong>{a.service_name}</strong>
                        <div className="muted">{a.service_area}</div>
                        {maps && (
                          <div className="meta-links">
                            <a className="map-link" href={maps} target="_blank" rel="noreferrer">
                              Map ↗
                            </a>
                          </div>
                        )}
                      </td>
                      <td className="nowrap">
                        {a.tel_link ? (
                          <a className="contact-link" href={a.tel_link}>
                            {a.phone || a.tel_link}
                          </a>
                        ) : (
                          <strong>{a.phone || "—"}</strong>
                        )}
                      </td>
                      <td><span className="badge">{humanizeLabel(a.vehicle_type)}</span></td>
                      <td className="nowrap">{a.est_charge_per_km_inr != null ? formatInr(a.est_charge_per_km_inr) : "—"}</td>
                      <td className="nowrap">{a.distance_km != null ? `${a.distance_km} km` : "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h2>Emergency Hospitals</h2>
              <p className="muted">Hospitals with 24x7 emergency services listed.</p>
            </div>
            <span className="badge badge-info">GET /api/emergency/hospitals</span>
          </div>
          <p className="mobile-scroll-hint">Swipe table horizontally for distance →</p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Hospital</th>
                  <th>Phone</th>
                  <th>Category</th>
                  <th>Distance</th>
                </tr>
              </thead>
              <tbody>
                {emergHospitals.map((h) => {
                  const tel = sanitizeTelHref(h.phone);
                  const maps = buildMapsUrl(h.latitude, h.longitude);
                  return (
                    <tr key={h.hospital_id}>
                      <td>
                        <strong>{h.name}</strong>
                        <div className="muted">{h.address}</div>
                        {maps && (
                          <div className="meta-links">
                            <a className="map-link" href={maps} target="_blank" rel="noreferrer">
                              Directions ↗
                            </a>
                          </div>
                        )}
                      </td>
                      <td className="nowrap">
                        {tel ? (
                          <a className="contact-link" href={tel}>
                            {h.phone}
                          </a>
                        ) : (
                          h.phone || "—"
                        )}
                      </td>
                      <td><span className="badge">{humanizeLabel(h.category)}</span></td>
                      <td className="nowrap">{h.distance_km != null ? `${h.distance_km} km` : "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Blood Banks (Snapshot Inventory)</h2>
            <p className="muted">All 8 blood groups shown below. Always confirm live unit availability by phone.</p>
          </div>
          <div className="header-controls">
            <select
              id="blood-group-filter"
              name="blood_group"
              value={bloodGroup}
              onChange={(e) => {
                setBloodGroup(e.target.value);
                loadEmergencyData(e.target.value);
              }}
              aria-label="Filter by blood group"
            >
              <option value="">All Blood Groups</option>
              {BLOOD_GROUPS.map((bg) => (
                <option key={bg} value={bg}>
                  {bg}
                </option>
              ))}
            </select>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => loadEmergencyData()}
              disabled={loading}
            >
              {loading ? "Loading..." : "Refresh"}
            </button>
          </div>
        </div>

        <div className="alert alert-warn" style={{ marginBottom: 12 }}>
          <strong>Synthetic Snapshot Notice:</strong> Blood group statuses below are static demo snapshots (<code>source: synthetic_demo</code>), not real-time inventory. Always call the blood bank directly to confirm availability before traveling.
        </div>

        {bloodBanks.length === 0 ? (
          <p className="muted">No blood banks matched the selected blood group.</p>
        ) : (
          <div className="blood-cards">
            {bloodBanks.map((b) => {
              const maps = buildMapsUrl(b.latitude, b.longitude);
              return (
                <div className="blood-card" key={b.blood_bank_id}>
                  <div className="blood-card-head">
                    <div style={{ minWidth: 0, flex: "1 1 180px" }}>
                      <strong>{b.name}</strong>
                      <div className="muted">{b.address}</div>
                      <div className="meta-links">
                        {b.tel_link && (
                          <a className="contact-link" href={b.tel_link}>
                            {b.phone || b.tel_link}
                          </a>
                        )}
                        {maps && (
                          <a className="map-link" href={maps} target="_blank" rel="noreferrer">
                            Directions ↗
                          </a>
                        )}
                      </div>
                    </div>
                    <div className="inline-meta" style={{ marginTop: 0 }}>
                      <span className="badge">{b.is_govt ? "Govt" : "Private / NGO"}</span>
                      {b.open_24x7 && <span className="badge badge-info">24x7</span>}
                      {b.distance_km != null && (
                        <span className="badge nowrap">{b.distance_km} km</span>
                      )}
                    </div>
                  </div>
                  <div className="blood-grid">
                    {BLOOD_GROUPS.map((bg) => {
                      const status = b.stock_by_blood_group?.[bg];
                      return (
                        <div className="blood-slot" key={bg}>
                          <div className="bg-name">{bg}</div>
                          <span className={`badge ${stockBadgeClass(status)}`}>
                            {status ? humanizeLabel(status) : "—"}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
