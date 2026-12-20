import React, { useState } from "react";
import { apiFetch, formatInr } from "../api/client";

export default function MedicinesOcrPage({ coords }) {
  // Medicine search
  const [medQuery, setMedQuery] = useState("Crocin");
  const [medResults, setMedResults] = useState([]);
  const [medLoading, setMedLoading] = useState(false);
  const [medError, setMedError] = useState("");

  // Jan Aushadhi stores
  const [stores, setStores] = useState([]);
  const [storesLoading, setStoresLoading] = useState(false);
  const [storesError, setStoresError] = useState("");

  // OCR analyzer
  const [recordType, setRecordType] = useState("prescription");
  const [ocrLang, setOcrLang] = useState("en");
  const [file, setFile] = useState(null);
  const [ocrLoading, setOcrLoading] = useState(false);
  const [ocrError, setOcrError] = useState("");
  const [ocrResult, setOcrResult] = useState(null);

  const handleMedSearch = async (e) => {
    e.preventDefault();
    if (!medQuery.trim()) return;
    setMedLoading(true);
    setMedError("");
    try {
      const res = await apiFetch(
        `/api/medicines/search?q=${encodeURIComponent(medQuery.trim())}`
      );
      setMedResults(res.data || []);
    } catch (err) {
      setMedError(err.message);
    } finally {
      setMedLoading(false);
    }
  };

  const handleLoadStores = async () => {
    setStoresLoading(true);
    setStoresError("");
    try {
      const p = new URLSearchParams({ limit: "20" });
      if (coords.enabled && coords.lat && coords.lng) {
        p.set("lat", coords.lat);
        p.set("lng", coords.lng);
      }
      const res = await apiFetch(`/api/medicines/jan-aushadhi/stores?${p.toString()}`);
      setStores(res.data || []);
    } catch (err) {
      setStoresError(err.message);
    } finally {
      setStoresLoading(false);
    }
  };

  const handleOcrSubmit = async (e) => {
    e.preventDefault();
    if (!file) {
      setOcrError("Please select a PNG or JPG prescription, lab report, or bill image.");
      return;
    }
    setOcrLoading(true);
    setOcrError("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("record_type", recordType);
      fd.append("lang", ocrLang);
      if (coords.enabled && coords.lat && coords.lng) {
        fd.append("lat", coords.lat);
        fd.append("lng", coords.lng);
      }
      const res = await apiFetch("/api/ai/records/analyze", {
        method: "POST",
        body: fd,
      });
      setOcrResult(res.data);
    } catch (err) {
      setOcrError(err.message);
    } finally {
      setOcrLoading(false);
    }
  };

  return (
    <div className="grid-2">
      <section className="card">
        <div className="card-header">
          <div>
            <h2>Jan Aushadhi Medicine &amp; Store Finder</h2>
            <p className="muted">
              Match branded medicines to generic Jan Aushadhi salts and view indicative retail savings.
            </p>
          </div>
          <span className="badge badge-info">/api/medicines/*</span>
        </div>

        <form onSubmit={handleMedSearch}>
          <div className="form-grid">
            <label className="field">
              Brand, Salt, or Jan Aushadhi Code
              <input
                type="text"
                value={medQuery}
                onChange={(e) => setMedQuery(e.target.value)}
                placeholder="e.g. Crocin, Paracetamol, Metformin"
              />
            </label>
          </div>
          <div className="actions">
            <button type="submit" className="btn btn-primary" disabled={medLoading}>
              {medLoading ? "Searching..." : "Search Medicines"}
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={handleLoadStores}
              disabled={storesLoading}
            >
              {storesLoading ? "Loading Stores..." : "Load Jan Aushadhi Kendras"}
            </button>
          </div>
        </form>

        {medError && <div className="alert alert-err" style={{ marginTop: 12 }}>{medError}</div>}

        {medResults.length > 0 && (
          <div className="table-wrap" style={{ marginTop: 14 }}>
            <table>
              <thead>
                <tr>
                  <th>Generic Salt</th>
                  <th>Common Brands</th>
                  <th>Jan Aushadhi</th>
                  <th>Retail Avg</th>
                  <th>Savings</th>
                </tr>
              </thead>
              <tbody>
                {medResults.map((m) => (
                  <tr key={m.med_id}>
                    <td>
                      <strong>{m.generic_salt}</strong>
                      <div className="muted">
                        {m.dosage_form} · {m.pack_size} · match:{" "}
                        <span className="badge">{m.match_confidence}</span>
                      </div>
                    </td>
                    <td>{(m.common_brands || []).join(", ") || "—"}</td>
                    <td><strong>{formatInr(m.jan_aushadhi_price_inr)}</strong></td>
                    <td>{formatInr(m.avg_retail_brand_price_inr)}</td>
                    <td>
                      {m.savings_inr != null ? (
                        <span className="badge badge-ok">
                          Save {formatInr(m.savings_inr)} ({m.savings_percent}%)
                        </span>
                      ) : (
                        "—"
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {storesError && <div className="alert alert-err" style={{ marginTop: 12 }}>{storesError}</div>}

        {stores.length > 0 && (
          <div style={{ marginTop: 16 }}>
            <h3 style={{ fontSize: "0.94rem", marginBottom: 8 }}>
              Jan Aushadhi Kendra Directory
            </h3>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Kendra Name</th>
                    <th>Phone</th>
                    <th>Hours</th>
                    <th>Distance</th>
                  </tr>
                </thead>
                <tbody>
                  {stores.map((s) => (
                    <tr key={s.store_id}>
                      <td>
                        <strong>{s.kendra_name}</strong>
                        <div className="muted">{s.address}</div>
                      </td>
                      <td>{s.phone || "—"}</td>
                      <td>{s.operating_hours || "—"}</td>
                      <td>{s.distance_km != null ? `${s.distance_km} km` : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Prescription, Lab Report &amp; Bill OCR</h2>
            <p className="muted">
              Runs local RapidOCR to extract medicines, lab markers, and bill overcharge checks.
            </p>
          </div>
          <span className="badge badge-info">POST /api/ai/records/analyze</span>
        </div>

        <form onSubmit={handleOcrSubmit}>
          <div className="form-grid">
            <label className="field">
              Document Type
              <select
                value={recordType}
                onChange={(e) => setRecordType(e.target.value)}
              >
                <option value="prescription">Prescription</option>
                <option value="lab_report">Lab Report</option>
                <option value="bill">Hospital / Pharmacy Bill</option>
              </select>
            </label>
            <label className="field">
              Summary Language
              <select value={ocrLang} onChange={(e) => setOcrLang(e.target.value)}>
                <option value="en">English</option>
                <option value="hi">Hindi</option>
              </select>
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              Upload Image (PNG / JPG)
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
              />
            </label>
          </div>
          <div className="actions">
            <button type="submit" className="btn btn-primary" disabled={ocrLoading}>
              {ocrLoading ? "Running OCR..." : "Analyze Document"}
            </button>
          </div>
        </form>

        {ocrError && <div className="alert alert-err" style={{ marginTop: 12 }}>{ocrError}</div>}

        {ocrResult && (
          <div style={{ marginTop: 16 }}>
            <div className="stat-row">
              <div className="stat-box">
                <div className="label">OCR Engine</div>
                <div className="value">{ocrResult.ocr_engine_used || "rapidocr"}</div>
              </div>
              <div className="stat-box">
                <div className="label">Med Matches</div>
                <div className="value">{ocrResult.jan_aushadhi?.matches?.length ?? 0}</div>
              </div>
              <div className="stat-box">
                <div className="label">Est. Med Savings</div>
                <div className="value">
                  {formatInr(ocrResult.jan_aushadhi?.total_potential_savings_inr)}
                </div>
              </div>
            </div>

            {ocrResult.extracted_text && (
              <div style={{ marginTop: 10 }}>
                <h3 style={{ fontSize: "0.9rem", marginBottom: 4 }}>Extracted Text</h3>
                <pre
                  style={{
                    background: "var(--surface-alt)",
                    border: "1px solid var(--border)",
                    borderRadius: 8,
                    padding: 10,
                    fontSize: "0.8rem",
                    whiteSpace: "pre-wrap",
                    maxHeight: 180,
                    overflowY: "auto",
                  }}
                >
                  {ocrResult.extracted_text}
                </pre>
              </div>
            )}

            {ocrResult.report_summary?.bullets?.length > 0 && (
              <div className="alert alert-info" style={{ marginTop: 10 }}>
                <strong>Report Summary:</strong>
                <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>
                  {ocrResult.report_summary.bullets.map((b, i) => (
                    <li key={i}>{b}</li>
                  ))}
                </ul>
              </div>
            )}

            {ocrResult.disclaimer && (
              <p className="disclaimer">{ocrResult.disclaimer}</p>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
