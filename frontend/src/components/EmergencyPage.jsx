import React, { useEffect, useState } from "react";
import { apiFetch, formatInr } from "../api/client";

const BLOOD_GROUPS = ["", "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"];

export default function EmergencyPage({ coords }) {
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
      if (coords.enabled && coords.lat && coords.lng) {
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

  return (
    <div>
      <div className="alert alert-err">
        <strong>Medical Emergency?</strong> Call{" "}
        <strong>108</strong> (Govt Ambulance) or <strong>112</strong> (National
        Emergency Helpline) immediately. This directory lists contact numbers and
        non-live stock snapshots (no live dispatch).
      </div>

      {error && <div className="alert alert-err">{error}</div>}

      <div className="grid-2">
        <section className="card">
          <div className="card-header">
            <div>
              <h2>Ambulance Directory</h2>
              <p className="muted">24x7 &amp; local ambulance contacts.</p>
            </div>
            <span className="badge badge-info">GET /api/emergency/ambulances</span>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Service</th>
                  <th>Phone</th>
                  <th>Type</th>
                  <th>Est. Rate/km</th>
                  <th>Distance</th>
                </tr>
              </thead>
              <tbody>
                {ambulances.map((a) => (
                  <tr key={a.ambulance_id}>
                    <td>
                      <strong>{a.service_name}</strong>
                      <div className="muted">{a.service_area}</div>
                    </td>
                    <td><strong>{a.phone || "—"}</strong></td>
                    <td><span className="badge">{a.vehicle_type}</span></td>
                    <td>{a.est_charge_per_km_inr != null ? formatInr(a.est_charge_per_km_inr) : "—"}</td>
                    <td>{a.distance_km != null ? `${a.distance_km} km` : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h2>Emergency Hospitals</h2>
              <p className="muted">Hospitals with emergency services available.</p>
            </div>
            <span className="badge badge-info">GET /api/emergency/hospitals</span>
          </div>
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
                {emergHospitals.map((h) => (
                  <tr key={h.hospital_id}>
                    <td>
                      <strong>{h.name}</strong>
                      <div className="muted">{h.address}</div>
                    </td>
                    <td>{h.phone || "—"}</td>
                    <td><span className="badge">{h.category}</span></td>
                    <td>{h.distance_km != null ? `${h.distance_km} km` : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Blood Banks (Snapshot Inventory)</h2>
            <p className="muted">Filter by blood group. Always confirm live unit availability by phone.</p>
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <select
              value={bloodGroup}
              onChange={(e) => {
                setBloodGroup(e.target.value);
                loadEmergencyData(e.target.value);
              }}
              aria-label="Filter by blood group"
            >
              {BLOOD_GROUPS.map((bg) => (
                <option key={bg || "all"} value={bg}>
                  {bg || "All Blood Groups"}
                </option>
              ))}
            </select>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => loadEmergencyData()}
              disabled={loading}
            >
              Refresh
            </button>
          </div>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Blood Bank</th>
                <th>Phone</th>
                <th>Govt</th>
                <th>24x7</th>
                <th>O+</th>
                <th>O-</th>
                <th>A+</th>
                <th>B+</th>
                <th>Distance</th>
              </tr>
            </thead>
            <tbody>
              {bloodBanks.map((b) => (
                <tr key={b.blood_bank_id}>
                  <td>
                    <strong>{b.name}</strong>
                    <div className="muted">{b.address}</div>
                  </td>
                  <td>{b.phone || "—"}</td>
                  <td>{b.is_govt ? "Yes" : "No"}</td>
                  <td>{b.open_24x7 ? "Yes" : "No"}</td>
                  <td><span className="badge">{b.stock_o_pos || "—"}</span></td>
                  <td><span className="badge">{b.stock_o_neg || "—"}</span></td>
                  <td><span className="badge">{b.stock_a_pos || "—"}</span></td>
                  <td><span className="badge">{b.stock_b_pos || "—"}</span></td>
                  <td>{b.distance_km != null ? `${b.distance_km} km` : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
