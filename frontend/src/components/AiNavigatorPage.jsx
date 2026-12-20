import React, { useState } from "react";
import { apiFetch } from "../api/client";

const QUICK_PROMPTS = [
  "I have knee pain, which hospital in Bhopal and what will surgery cost?",
  "मुझे खांसी और बुखार है, क्या करूँ?",
  "Is ABHA ID health insurance? Can I use it at AIIMS Bhopal?",
  "I have skin rash and itching",
];

export default function AiNavigatorPage({ coords, onNavigateTab }) {
  const [chatMsg, setChatMsg] = useState(QUICK_PROMPTS[0]);
  const [preference, setPreference] = useState("balanced");
  const [chatLoading, setChatLoading] = useState(false);
  const [chatError, setChatError] = useState("");
  const [chatResult, setChatResult] = useState(null);

  const [symMsg, setSymMsg] = useState("mujhe khasi ho rhi hai");
  const [symLang, setSymLang] = useState("");
  const [symLoading, setSymLoading] = useState(false);
  const [symError, setSymError] = useState("");
  const [symResult, setSymResult] = useState(null);

  const handleChatSubmit = async (e) => {
    e.preventDefault();
    if (!chatMsg.trim()) return;
    setChatLoading(true);
    setChatError("");
    try {
      const payload = {
        message: chatMsg.trim(),
        preference,
      };
      if (coords.enabled && coords.lat && coords.lng) {
        payload.lat = Number(coords.lat);
        payload.lng = Number(coords.lng);
      }
      const res = await apiFetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      setChatResult(res.data);
    } catch (err) {
      setChatError(err.message);
    } finally {
      setChatLoading(false);
    }
  };

  const handleSymptomSubmit = async (e) => {
    e.preventDefault();
    if (!symMsg.trim()) return;
    setSymLoading(true);
    setSymError("");
    try {
      const payload = { message: symMsg.trim() };
      if (symLang) payload.lang = symLang;
      const res = await apiFetch("/api/ai/symptoms/route", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      setSymResult(res.data);
    } catch (err) {
      setSymError(err.message);
    } finally {
      setSymLoading(false);
    }
  };

  return (
    <div className="grid-2">
      <section className="card">
        <div className="card-header">
          <div>
            <h2>AI Health Navigator &amp; Care Journey</h2>
            <p className="muted">
              Ask in English, Hindi, or Hinglish for specialty routing, hospital suggestions, and a 5-step care plan.
            </p>
          </div>
          <span className="badge badge-info">POST /api/chat</span>
        </div>

        <form onSubmit={handleChatSubmit}>
          <div className="form-grid">
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              Your Question or Symptoms
              <textarea
                rows={3}
                value={chatMsg}
                onChange={(e) => setChatMsg(e.target.value)}
                placeholder="Describe symptoms, ask about ABHA/PM-JAY, or request hospital & cost guidance..."
              />
            </label>
            <label className="field">
              Care Priority
              <select
                value={preference}
                onChange={(e) => setPreference(e.target.value)}
              >
                <option value="balanced">Balanced</option>
                <option value="lowest_cost">Lowest Cost</option>
                <option value="nearest">Nearest Facility</option>
                <option value="best_facilities">Best Facilities</option>
                <option value="insurance_friendly">Insurance Friendly</option>
              </select>
            </label>
          </div>

          <div className="actions">
            <button type="submit" className="btn btn-primary" disabled={chatLoading}>
              {chatLoading ? "Analyzing..." : "Ask Navigator"}
            </button>
            {QUICK_PROMPTS.map((q, idx) => (
              <button
                key={idx}
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setChatMsg(q)}
              >
                Sample {idx + 1}
              </button>
            ))}
          </div>
        </form>

        {chatError && <div className="alert alert-err" style={{ marginTop: 14 }}>{chatError}</div>}

        {chatResult && (
          <div style={{ marginTop: 16 }}>
            {chatResult.is_emergency && (
              <div className="alert alert-err">
                <strong>Emergency Red Flag Detected!</strong> Call{" "}
                <strong>{chatResult.emergency_helpline || "108 / 112"}</strong>{" "}
                immediately.{" "}
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => onNavigateTab("emergency")}
                >
                  Open Emergency Directory
                </button>
              </div>
            )}

            {chatResult.myth_warning && (
              <div className="alert alert-warn">
                <strong>Safety Notice:</strong> {chatResult.myth_warning.warning || JSON.stringify(chatResult.myth_warning)}
              </div>
            )}

            <div className="alert alert-info" style={{ whiteSpace: "pre-line" }}>
              {chatResult.reply_text}
            </div>

            {Array.isArray(chatResult.suggested_hospitals) &&
              chatResult.suggested_hospitals.length > 0 && (
                <div style={{ marginTop: 12 }}>
                  <h3 style={{ fontSize: "0.92rem", marginBottom: 8 }}>
                    Suggested Hospitals
                  </h3>
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>Hospital</th>
                          <th>Category</th>
                          <th>Distance</th>
                          <th>Schemes</th>
                        </tr>
                      </thead>
                      <tbody>
                        {chatResult.suggested_hospitals.map((h) => (
                          <tr key={h.hospital_id}>
                            <td><strong>{h.name}</strong></td>
                            <td><span className="badge">{h.category}</span></td>
                            <td>{h.distance_km != null ? `${h.distance_km} km` : "—"}</td>
                            <td>{(h.cashless_schemes || []).join(", ") || "—"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

            {Array.isArray(chatResult.journey_steps) &&
              chatResult.journey_steps.length > 0 && (
                <div className="journey-list">
                  <h3 style={{ fontSize: "0.92rem", margin: "8px 0 0" }}>
                    Care Journey Steps
                  </h3>
                  {chatResult.journey_steps.map((step, i) => (
                    <div className="journey-step" key={i}>
                      <div className="step-num">{step.step || i + 1}</div>
                      <div>
                        <strong>{step.title || step.action}</strong>
                        {step.detail && (
                          <div className="muted">{step.detail}</div>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}

            {chatResult.disclaimer && (
              <p className="disclaimer">{chatResult.disclaimer}</p>
            )}
          </div>
        )}
      </section>

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Symptom Triage &amp; Safe Home Care</h2>
            <p className="muted">
              Fuzzy EN / HI / Hinglish matcher with red-flag prioritization.
            </p>
          </div>
          <span className="badge badge-info">POST /api/ai/symptoms/route</span>
        </div>

        <form onSubmit={handleSymptomSubmit}>
          <div className="form-grid">
            <label className="field">
              Symptom Query
              <input
                type="text"
                value={symMsg}
                onChange={(e) => setSymMsg(e.target.value)}
                placeholder="e.g. cough and chest pain, घुटने में दर्द"
              />
            </label>
            <label className="field">
              Language Override
              <select value={symLang} onChange={(e) => setSymLang(e.target.value)}>
                <option value="">Auto-detect</option>
                <option value="en">English (en)</option>
                <option value="hi">Hindi (hi)</option>
              </select>
            </label>
          </div>
          <div className="actions">
            <button type="submit" className="btn btn-primary" disabled={symLoading}>
              {symLoading ? "Routing..." : "Check Symptoms"}
            </button>
          </div>
        </form>

        {symError && <div className="alert alert-err" style={{ marginTop: 14 }}>{symError}</div>}

        {symResult && (
          <div style={{ marginTop: 16 }}>
            <div className="stat-row">
              <div className="stat-box">
                <div className="label">Specialty</div>
                <div className="value">{symResult.recommended_specialty || "General Medicine"}</div>
              </div>
              <div className="stat-box">
                <div className="label">Red Flag</div>
                <div className="value">
                  <span className={`badge ${symResult.is_emergency_red_flag ? "badge-err" : "badge-ok"}`}>
                    {symResult.is_emergency_red_flag ? "EMERGENCY" : "Routine / Non-Urgent"}
                  </span>
                </div>
              </div>
              <div className="stat-box">
                <div className="label">Detected Language</div>
                <div className="value">{(symResult.lang || "en").toUpperCase()}</div>
              </div>
            </div>

            {symResult.red_flag_warning && (
              <div className={`alert ${symResult.is_emergency_red_flag ? "alert-err" : "alert-warn"}`}>
                <strong>When to seek urgent care:</strong> {symResult.red_flag_warning}
              </div>
            )}

            {symResult.safe_home_remedy && (
              <div className="alert alert-ok">
                <strong>Safe Home Care:</strong> {symResult.safe_home_remedy}
              </div>
            )}

            {symResult.disclaimer && (
              <p className="disclaimer">{symResult.disclaimer}</p>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
