import React, { useEffect, useRef, useState } from "react";
import {
  apiFetch,
  buildMapsUrl,
  formatInr,
  humanizeLabel,
  humanizeReasonText,
} from "../api/client";

const QUICK_PROMPTS = {
  en: [
    "I have cough",
    "I have knee/bone pain, suggest hospital & cost",
    "Does my ABHA card cover surgery?",
    "Chest pain and breathlessness",
  ],
  hi: [
    "मुझे खांसी है",
    "मेरे घुटने में दर्द है, सबसे अच्छा अस्पताल बताएं",
    "क्या मेरा ABHA कार्ड इलाज कवर करता है?",
  ],
};

export default function FloatingChatbot({
  coords,
  selectedMember,
  onJumpToHospital,
  onAddHospitalPlan,
  onNavigateTab,
  initialPrompt,
  onConsumeInitialPrompt,
}) {
  const [open, setOpen] = useState(false);
  const [lang, setLang] = useState("en");
  const [input, setInput] = useState("");
  const [listening, setListening] = useState(false);
  const [speakReplies, setSpeakReplies] = useState(false);
  const [loading, setLoading] = useState(false);
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      text:
        "Namaste! Ask me by voice or text in English or Hindi (e.g., 'I have cough' or 'knee pain'). I give safe comfort advice first, then compare nearby Bhopal hospitals, costs, and your linked insurance plans.",
    },
  ]);

  const endRef = useRef(null);
  const recognitionRef = useRef(null);

  useEffect(() => {
    if (open) endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, open, loading]);

  useEffect(() => {
    if (initialPrompt && initialPrompt.trim()) {
      setOpen(true);
      sendMessage(initialPrompt.trim());
      onConsumeInitialPrompt?.();
    }
  }, [initialPrompt]);

  const speakText = (text, targetLang) => {
    if (!speakReplies || typeof window === "undefined" || !("speechSynthesis" in window)) return;
    try {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(String(text).slice(0, 320));
      utter.lang = targetLang === "hi" ? "hi-IN" : "en-IN";
      window.speechSynthesis.speak(utter);
    } catch {
      // Ignore browser speech errors
    }
  };

  const toggleVoice = () => {
    const SpeechRec =
      typeof window !== "undefined" &&
      (window.SpeechRecognition || window.webkitSpeechRecognition);
    if (!SpeechRec) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: "Voice input isn't supported in this browser. Please type your message or use Chrome/Edge.",
        },
      ]);
      return;
    }
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }
    const rec = new SpeechRec();
    recognitionRef.current = rec;
    rec.lang = lang === "hi" ? "hi-IN" : "en-IN";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.onresult = (event) => {
      const transcript = event.results?.[0]?.[0]?.transcript || "";
      setInput(transcript);
      setListening(false);
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    setListening(true);
    rec.start();
  };

  const sendMessage = async (textToSend) => {
    const msg = String(textToSend ?? input).trim();
    if (!msg || loading) return;
    setInput("");
    setMessages((prev) => [...prev, { role: "user", text: msg }]);
    setLoading(true);
    try {
      const payload = {
        message: msg,
        lang,
        member_id: selectedMember?.id || null,
        member_policies: (selectedMember?.policies || []).map((p) => p.planId),
      };
      if (coords.enabled && coords.lat !== "" && coords.lng !== "") {
        payload.lat = Number(coords.lat);
        payload.lng = Number(coords.lng);
      }
      const res = await apiFetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = res.data;
      setMessages((prev) => [...prev, { role: "assistant", text: data.reply_text, payload: data }]);
      speakText(data.reply_text, data.lang || lang);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", text: `Sorry, I couldn't reach the assistant: ${err.message}` },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    sendMessage(input);
  };

  return (
    <div className="chatbot-dock">
      {open && (
        <div className="chatbot-panel" role="dialog" aria-label="ArogyaNav Multilingual AI Assistant">
          <div className="chatbot-header">
            <div>
              <strong>ArogyaNav AI Assistant</strong>
              <div className="chatbot-sub">
                EN + HI · Voice &amp; Text · Member: {selectedMember?.name?.split(" ")[0] || "Demo"}
              </div>
            </div>
            <div className="chatbot-head-controls">
              <select
                id="chat-widget-lang"
                name="chat_widget_lang"
                value={lang}
                onChange={(e) => setLang(e.target.value)}
                aria-label="Assistant language"
              >
                <option value="en">EN</option>
                <option value="hi">हिंदी</option>
              </select>
              <button
                type="button"
                className="chatbot-icon-btn"
                onClick={() => setSpeakReplies((s) => !s)}
                title={speakReplies ? "Voice reply ON" : "Voice reply OFF"}
                aria-label="Toggle voice reply"
              >
                {speakReplies ? "🔊" : "🔇"}
              </button>
              <button
                type="button"
                className="chatbot-icon-btn"
                onClick={() => setOpen(false)}
                aria-label="Close assistant"
              >
                ✕
              </button>
            </div>
          </div>

          <div className="chatbot-messages">
            {messages.map((m, idx) => (
              <div key={idx} className={`chat-bubble ${m.role}`}>
                <div style={{ whiteSpace: "pre-line" }}>{m.text}</div>

                {m.payload?.is_emergency && (
                  <div className="alert alert-err" style={{ margin: "8px 0 0", padding: "8px 10px" }}>
                    <strong>Emergency:</strong> Call{" "}
                    <a className="contact-link" href={`tel:${m.payload.emergency_helpline || "108"}`}>
                      {m.payload.emergency_helpline || "108"}
                    </a>{" "}
                    or{" "}
                    <button
                      type="button"
                      className="inline-link-btn"
                      onClick={() => {
                        setOpen(false);
                        onNavigateTab("emergency");
                      }}
                    >
                      Open Emergency Tab →
                    </button>
                  </div>
                )}

                {m.payload?.symptom_routing?.routing_status === "matched" &&
                  m.payload?.symptom_routing?.safe_home_remedy &&
                  !m.payload.is_emergency && (
                  <div className="chat-remedy-box">
                    <strong>Safe Remedy First:</strong> {m.payload.symptom_routing.safe_home_remedy}
                    {m.payload.symptom_routing.recommended_specialty && (
                      <div className="muted" style={{ marginTop: 4 }}>
                        Recommended Specialty:{" "}
                        <strong>{m.payload.symptom_routing.recommended_specialty}</strong>
                      </div>
                    )}
                  </div>
                )}

                {m.payload?.coverage_summary && (
                  <div className="chat-remedy-box" style={{ background: "#f0fdf4", borderColor: "#bbf7d0" }}>
                    <strong>Policy Check:</strong>
                    {m.payload.coverage_summary.abha_clarification && (
                      <div style={{ marginTop: 3 }}>
                        {humanizeReasonText(m.payload.coverage_summary.abha_clarification)}
                      </div>
                    )}
                    {(m.payload.coverage_summary.checks || [])
                      .filter(
                        (c) =>
                          !(
                            m.payload.coverage_summary.abha_clarification &&
                            c.plan_id === "abha_id"
                          )
                      )
                      .map((c) => (
                        <div key={c.plan_id} style={{ marginTop: 4, fontSize: "0.78rem" }}>
                          <strong>{c.plan_name}:</strong>{" "}
                          <span className="badge">{humanizeLabel(c.coverage_status)}</span>{" "}
                          {humanizeReasonText(c.reason)}
                        </div>
                      ))}
                  </div>
                )}

                {Array.isArray(m.payload?.suggested_hospitals) &&
                  m.payload.suggested_hospitals.length > 0 && (
                    <div className="chat-hosp-list">
                      {m.payload.suggested_hospitals.map((h) => {
                        const maps = h.maps_url || buildMapsUrl(h.latitude, h.longitude);
                        return (
                          <div className="chat-hosp-card" key={h.hospital_id}>
                            <div style={{ fontWeight: 700, fontSize: "0.82rem" }}>{h.name}</div>
                            <div className="muted" style={{ fontSize: "0.75rem" }}>
                              {humanizeLabel(h.category)}
                              {h.distance_km != null ? ` · ${h.distance_km} km` : ""}
                              {h.expected_cost_inr != null
                                ? ` · ~${formatInr(h.expected_cost_inr)}`
                                : ""}
                            </div>
                            <div className="meta-links" style={{ marginTop: 5, fontSize: "0.75rem" }}>
                              <button
                                type="button"
                                className="inline-link-btn"
                                onClick={() => {
                                  onAddHospitalPlan(h, m.payload?.symptom_routing?.recommended_specialty);
                                  onNavigateTab("plans");
                                  setOpen(false);
                                }}
                              >
                                + Add to Plan
                              </button>
                              <button
                                type="button"
                                className="inline-link-btn"
                                onClick={() => {
                                  onJumpToHospital(h.hospital_id);
                                  setOpen(false);
                                }}
                              >
                                Open Hospital
                              </button>
                              {maps && (
                                <a className="map-link" href={maps} target="_blank" rel="noreferrer">
                                  Map ↗
                                </a>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}

                {m.payload?.disclaimer && (
                  <div className="chat-disclaimer">{m.payload.disclaimer}</div>
                )}
              </div>
            ))}
            {loading && <div className="chat-bubble assistant muted">Thinking…</div>}
            <div ref={endRef} />
          </div>

          <div className="chat-quick-chips">
            {QUICK_PROMPTS[lang].map((q) => (
              <button
                key={q}
                type="button"
                className="chat-chip"
                onClick={() => sendMessage(q)}
              >
                {q}
              </button>
            ))}
          </div>

          <form className="chatbot-input-row" onSubmit={handleSubmit}>
            <button
              type="button"
              className={`chatbot-mic-btn ${listening ? "listening" : ""}`}
              onClick={toggleVoice}
              title={listening ? "Stop voice input" : "Speak (Voice Input)"}
              aria-label="Voice input"
            >
              {listening ? "●" : "🎤"}
            </button>
            <input
              id="chatbot-input"
              name="chatbot_message"
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={
                lang === "hi"
                  ? "लक्षण या सवाल पूछें..."
                  : "Ask symptom, cost, or policy..."
              }
            />
            <button type="submit" className="btn btn-primary btn-sm" disabled={loading}>
              Send
            </button>
          </form>
        </div>
      )}

      <button
        type="button"
        className="chatbot-fab"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-label="Toggle AI Health Assistant"
      >
        <span>{open ? "✕" : "💬"}</span>
        <span className="fab-label">{open ? "Close AI" : "AI Assistant (EN/HI)"}</span>
      </button>
    </div>
  );
}
