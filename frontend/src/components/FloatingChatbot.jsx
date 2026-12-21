import React, { useEffect, useRef, useState } from "react";
import {
  apiFetch,
  buildMapsUrl,
  formatInr,
  humanizeLabel,
  humanizeReasonText,
} from "../api/client";

const QUICK_PROMPTS = {
  auto: [
    "I have cough",
    "mujhe ghutne me dard hai hospital batao",
    "Does my ABHA card cover surgery?",
    "Chest pain and breathlessness",
  ],
  en: [
    "I have cough",
    "I have knee pain, compare hospitals & cost",
    "Does my ABHA card cover surgery?",
    "Chest pain and breathlessness",
  ],
  hi: [
    "मुझे खांसी है",
    "मेरे घुटने में दर्द है, सबसे अच्छा अस्पताल बताएं",
    "क्या मेरा ABHA कार्ड इलाज कवर करता है?",
  ],
  hinglish: [
    "mujhe bukhar aur khasi hai",
    "knee pain hai sasta hospital batao bhopal me",
    "kya pmjay surgery cover karta hai?",
  ],
};

function MicSvg({ size = 20 }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.1"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
      <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
      <line x1="12" x2="12" y1="19" y2="22" />
    </svg>
  );
}

function getSpeechLang(mode) {
  if (mode === "hi") return "hi-IN";
  return "en-IN";
}

function normSpeech(text) {
  return String(text || "")
    .toLowerCase()
    .replace(/[^\p{L}\p{M}\p{N}\s]+/gu, "")
    .replace(/\s+/g, " ")
    .trim();
}

function mergeTranscriptPair(prev, next) {
  const a = String(prev || "").trim();
  const b = String(next || "").trim();
  if (!a) return b;
  if (!b) return a;
  const na = normSpeech(a);
  const nb = normSpeech(b);
  if (!nb || na === nb) return a;
  // Cumulative progressive emission from Chromium Web Speech API
  if (nb.startsWith(na)) return b;
  if (na.startsWith(nb)) return a;
  // Check word-level suffix/prefix overlap (e.g. "knee pain" + "pain in bhopal")
  const aWords = a.split(/\s+/);
  const bWords = b.split(/\s+/);
  const maxOverlap = Math.min(aWords.length, bWords.length);
  for (let k = maxOverlap; k >= 1; k -= 1) {
    const tail = normSpeech(aWords.slice(-k).join(" "));
    const head = normSpeech(bWords.slice(0, k).join(" "));
    if (tail && tail === head) {
      return [...aWords, ...bWords.slice(k)].join(" ");
    }
  }
  return `${a} ${b}`;
}

function mergeSpeechResults(results) {
  let finalText = "";
  let interimText = "";
  for (let i = 0; i < results.length; i += 1) {
    const res = results[i];
    const chunk = String(res?.[0]?.transcript || "").trim();
    if (!chunk) continue;
    if (res.isFinal) {
      finalText = mergeTranscriptPair(finalText, chunk);
    } else {
      interimText = mergeTranscriptPair(interimText, chunk);
    }
  }
  return mergeTranscriptPair(finalText, interimText).trim();
}

export default function FloatingChatbot({
  coords,
  selectedMember,
  onJumpToHospital,
  onAddHospitalPlan,
  onNavigateTab,
  onOpenPopout,
  onAttachDocument,
  initialPrompt,
  onConsumeInitialPrompt,
  autoVoiceTrigger,
  onConsumeAutoVoice,
}) {
  const [open, setOpen] = useState(false);
  const [langMode, setLangMode] = useState("auto"); // auto | en | hi | hinglish
  const [chatVisible, setChatVisible] = useState(false); // Voice-first! Chat optional
  const [input, setInput] = useState("");
  const [interimText, setInterimText] = useState("");
  const [listening, setListening] = useState(false);
  const [handsFree, setHandsFree] = useState(false);
  const [speakReplies, setSpeakReplies] = useState(true);
  const [loading, setLoading] = useState(false);
  const [voiceError, setVoiceError] = useState("");
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      text:
        "Namaste! Tap the mic for Wispr-Flow voice mode (English, हिंदी, or Hinglish) — or switch on Chat to type. Upload a prescription anytime with 📎.",
    },
  ]);

  const endRef = useRef(null);
  const recognitionRef = useRef(null);
  const listeningRef = useRef(false);
  const autoVoiceTimerRef = useRef(null);
  const handsFreeRef = useRef(false);
  handsFreeRef.current = handsFree;

  useEffect(() => {
    return () => {
      if (autoVoiceTimerRef.current) clearTimeout(autoVoiceTimerRef.current);
      if (recognitionRef.current) {
        recognitionRef.current.onresult = null;
        recognitionRef.current.onerror = null;
        recognitionRef.current.onend = null;
        try {
          recognitionRef.current.abort();
        } catch {
          // ignore
        }
        recognitionRef.current = null;
      }
      listeningRef.current = false;
    };
  }, []);

  useEffect(() => {
    if (open && chatVisible) endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, open, chatVisible, loading]);

  useEffect(() => {
    if (initialPrompt && initialPrompt.trim()) {
      setOpen(true);
      setChatVisible(true);
      sendMessage(initialPrompt.trim(), { popout: true });
      onConsumeInitialPrompt?.();
    }
  }, [initialPrompt]);

  useEffect(() => {
    if (autoVoiceTrigger) {
      setOpen(true);
      if (autoVoiceTimerRef.current) clearTimeout(autoVoiceTimerRef.current);
      autoVoiceTimerRef.current = setTimeout(() => {
        autoVoiceTimerRef.current = null;
        if (!listeningRef.current) startVoice();
      }, 120);
      onConsumeAutoVoice?.();
    }
  }, [autoVoiceTrigger]);

  const speakText = (text, targetLang, onAfterSpeak) => {
    if (!speakReplies || typeof window === "undefined" || !("speechSynthesis" in window)) {
      onAfterSpeak?.();
      return;
    }
    try {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(String(text).slice(0, 320));
      utter.lang = targetLang === "hi" ? "hi-IN" : "en-IN";
      utter.onend = () => onAfterSpeak?.();
      utter.onerror = () => onAfterSpeak?.();
      window.speechSynthesis.speak(utter);
    } catch {
      onAfterSpeak?.();
    }
  };

  const stopVoice = () => {
    const active = recognitionRef.current;
    if (active) {
      try {
        active.stop();
      } catch {
        // ignore
      }
    }
    listeningRef.current = false;
    setListening(false);
    setInterimText("");
  };

  const startVoice = () => {
    const SpeechRec =
      typeof window !== "undefined" &&
      (window.SpeechRecognition || window.webkitSpeechRecognition);
    if (!SpeechRec) {
      setVoiceError("Voice input isn't supported in this browser. Switch on Chat to type (or use Chrome/Edge).");
      setChatVisible(true);
      return;
    }
    if (listeningRef.current || recognitionRef.current) {
      stopVoice();
      return;
    }
    try {
      window.speechSynthesis?.cancel();
    } catch {
      // ignore
    }
    const rec = new SpeechRec();
    recognitionRef.current = rec;
    listeningRef.current = true;
    rec.lang = getSpeechLang(langMode);
    rec.interimResults = true;
    rec.continuous = false;
    rec.maxAlternatives = 1;
    let latestTranscript = "";
    let finalized = false;

    rec.onresult = (event) => {
      if (recognitionRef.current !== rec) return;
      const merged = mergeSpeechResults(event.results);
      if (merged) {
        latestTranscript = merged;
        setInterimText(merged);
      }
    };

    rec.onerror = (ev) => {
      if (recognitionRef.current !== rec) return;
      if (ev.error !== "no-speech" && ev.error !== "aborted") {
        setVoiceError(`Mic error (${ev.error}). Check microphone permission or use Chat.`);
      }
      listeningRef.current = false;
      setListening(false);
      setInterimText("");
    };

    rec.onend = () => {
      if (finalized || recognitionRef.current !== rec) return;
      finalized = true;
      rec.onresult = null;
      rec.onerror = null;
      rec.onend = null;
      recognitionRef.current = null;
      listeningRef.current = false;
      setListening(false);
      const clean = latestTranscript.trim();
      setInterimText("");
      if (clean) {
        setInput("");
        sendMessage(clean, { fromVoice: true, popout: true });
      }
    };

    setVoiceError("");
    setListening(true);
    setInterimText("");
    try {
      rec.start();
    } catch {
      rec.onresult = null;
      rec.onerror = null;
      rec.onend = null;
      recognitionRef.current = null;
      listeningRef.current = false;
      setListening(false);
      setVoiceError("Could not start microphone. Please allow mic access.");
    }
  };

  const sendMessage = async (textToSend, { fromVoice = false, popout = false } = {}) => {
    const msg = String(textToSend ?? input).trim();
    if (!msg || loading) return;
    setInput("");
    setVoiceError("");
    setMessages((prev) => [...prev, { role: "user", text: msg }]);
    setLoading(true);
    if (popout && onOpenPopout) {
      onOpenPopout({ query: msg, loading: true, result: null, error: "" });
    }
    try {
      const apiLang = langMode === "hi" ? "hi" : langMode === "en" ? "en" : null;
      const payload = {
        message: msg,
        member_id: selectedMember?.id || null,
        member_policies: (selectedMember?.policies || []).map((p) => p.planId),
      };
      if (apiLang) payload.lang = apiLang;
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
      if (popout && onOpenPopout) {
        onOpenPopout({ query: msg, loading: false, result: data, error: "" });
      }
      speakText(data.reply_text, data.lang || apiLang || "en", () => {
        if (fromVoice && handsFreeRef.current) {
          setTimeout(() => startVoice(), 350);
        }
      });
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", text: `Sorry, I couldn't reach the assistant: ${err.message}` },
      ]);
      if (popout && onOpenPopout) {
        onOpenPopout({ query: msg, loading: false, result: null, error: err.message });
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => {
      if (e.key === "Escape") {
        stopVoice();
        setOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  useEffect(() => {
    document.documentElement.lang = langMode === "hi" ? "hi" : "en";
  }, [langMode]);

  const handleSubmit = (e) => {
    e.preventDefault();
    sendMessage(input, { popout: true });
  };

  const lastAssistant = [...messages].reverse().find((m) => m.role === "assistant");

  return (
    <div className="chatbot-dock">
      {open && (
        <div className="chatbot-panel" role="dialog" aria-label="ArogyaNav Voice & Chat Assistant">
          <div className="chatbot-header">
            <div>
              <strong>ArogyaNav Voice Assistant</strong>
              <div className="chatbot-sub">
                Wispr-Flow Voice · EN / हिंदी / Hinglish
              </div>
            </div>
            <div className="chatbot-head-controls">
              <button
                type="button"
                className="chatbot-icon-btn"
                onClick={() => setSpeakReplies((s) => !s)}
                title={speakReplies ? "Spoken reply ON" : "Spoken reply OFF"}
                aria-label="Toggle spoken reply"
              >
                {speakReplies ? "🔊" : "🔇"}
              </button>
              <button
                type="button"
                className="chatbot-icon-btn"
                onClick={() => {
                  stopVoice();
                  setOpen(false);
                }}
                aria-label="Close assistant"
              >
                ✕
              </button>
            </div>
          </div>

          {/* LANGUAGE & MODE BAR */}
          <div className="voice-lang-bar">
            <div className="voice-lang-pills" role="group" aria-label="Language mode">
              {[
                { id: "auto", label: "Auto" },
                { id: "en", label: "EN" },
                { id: "hi", label: "हिंदी" },
                { id: "hinglish", label: "Hinglish" },
              ].map((l) => (
                <button
                  key={l.id}
                  type="button"
                  className={`voice-pill ${langMode === l.id ? "active" : ""}`}
                  onClick={() => setLangMode(l.id)}
                >
                  {l.label}
                </button>
              ))}
            </div>
            <button
              type="button"
              className={`voice-pill ${chatVisible ? "active" : ""}`}
              onClick={() => setChatVisible((v) => !v)}
            >
              {chatVisible ? "Voice View" : "Chat"}
            </button>
          </div>

          {!chatVisible ? (
            /* VOICE-FIRST (WISPR-FLOW STYLE) SURFACE */
            <div className="voice-stage">
              <button
                type="button"
                className={`voice-orb ${listening ? "listening" : loading ? "thinking" : ""}`}
                onClick={startVoice}
                aria-label={listening ? "Stop listening" : "Tap to speak"}
              >
                <span className="voice-orb-icon">
                  {listening ? "⏹" : loading ? "…" : <MicSvg size={36} />}
                </span>
              </button>

              {listening ? (
                <div className="voice-bars" aria-hidden="true">
                  <span /><span /><span /><span /><span /><span /><span />
                </div>
              ) : null}

              <div className="voice-caption">
                {listening
                  ? interimText || "Listening in real time… speak now"
                  : loading
                  ? "Thinking & preparing results pop-out…"
                  : "Tap the mic and speak in Hindi, English, or Hinglish"}
              </div>

              <label className="loc-toggle" htmlFor="hands-free-toggle" style={{ fontSize: "0.78rem" }}>
                <input
                  id="hands-free-toggle"
                  name="hands_free"
                  type="checkbox"
                  checked={handsFree}
                  onChange={(e) => setHandsFree(e.target.checked)}
                />
                <span>Continuous hands-free conversation</span>
              </label>

              {voiceError && <div className="alert alert-warn" style={{ width: "100%", margin: "8px 0 0", fontSize: "0.78rem" }}>{voiceError}</div>}

              {lastAssistant?.payload && (
                <div className="voice-last-card">
                  {lastAssistant.payload?.symptom_routing?.recommended_specialty && !lastAssistant.payload?.is_emergency && (
                    <div className="inline-meta" style={{ marginBottom: 6 }}>
                      <span className="badge badge-info">
                        Specialty: {lastAssistant.payload.symptom_routing.recommended_specialty}
                      </span>
                    </div>
                  )}
                  <div style={{ fontSize: "0.8rem", lineHeight: 1.4 }}>
                    {String(lastAssistant.text || "").slice(0, 180)}
                    {String(lastAssistant.text || "").length > 180 ? "…" : ""}
                  </div>
                  <div className="meta-links" style={{ marginTop: 8 }}>
                    {onOpenPopout && (
                      <button
                        type="button"
                        className="inline-link-btn"
                        onClick={() =>
                          onOpenPopout({
                            query: [...messages].reverse().find((m) => m.role === "user")?.text || "",
                            loading: false,
                            result: lastAssistant.payload,
                            error: "",
                          })
                        }
                      >
                        Open Full Formatted Results ↗
                      </button>
                    )}
                  </div>
                </div>
              )}

              <div className="chat-disclaimer" style={{ textAlign: "center", width: "100%" }}>
                {lastAssistant?.payload?.disclaimer ||
                  "Navigation guidance only — not a medical diagnosis. In an emergency, call 108/112."}
              </div>

              <div className="voice-doc-strip">
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => {
                    setOpen(false);
                    onAttachDocument?.();
                  }}
                >
                  📎 Upload Prescription / Report
                </button>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => setChatVisible(true)}
                >
                  Type Instead
                </button>
              </div>
            </div>
          ) : (
            /* OPTIONAL TYPED CHAT STREAM */
            <div className="chatbot-messages">
              {messages.map((m, idx) => (
                <div key={idx} className={`chat-bubble ${m.role}`}>
                  <div style={{ whiteSpace: "pre-line" }}>{m.text}</div>

                  {m.payload?.symptom_routing?.recommended_specialty && !m.payload?.is_emergency && (
                    <div className="inline-meta" style={{ marginTop: 6 }}>
                      <span className="badge badge-info">
                        Suggested Specialty: {m.payload.symptom_routing.recommended_specialty}
                      </span>
                    </div>
                  )}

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
                        Open Emergency →
                      </button>
                    </div>
                  )}

                  {m.payload?.coverage_summary && (
                    <div className="chat-remedy-box" style={{ background: "#eef5e6", borderColor: "#c8dbb5" }}>
                      <strong>Policy Check:</strong>
                      {m.payload.coverage_summary.abha_clarification && (
                        <div style={{ marginTop: 3 }}>
                          {humanizeReasonText(m.payload.coverage_summary.abha_clarification)}
                        </div>
                      )}
                      {(m.payload.coverage_summary.checks || [])
                        .filter((c) => !(m.payload.coverage_summary.abha_clarification && c.plan_id === "abha_id"))
                        .map((c) => (
                          <div key={c.plan_id} style={{ marginTop: 4, fontSize: "0.78rem" }}>
                            <strong>{c.plan_name}:</strong>{" "}
                            <span className="badge">{humanizeLabel(c.coverage_status)}</span>
                          </div>
                        ))}
                    </div>
                  )}

                  {Array.isArray(m.payload?.suggested_hospitals) &&
                    m.payload.suggested_hospitals.length > 0 && (
                      <div className="chat-hosp-list">
                        {m.payload.suggested_hospitals.map((h) => {
                          const maps = h.maps_url || buildMapsUrl(h.latitude, h.longitude);
                          const hasPolicyDiff =
                            h.net_expected_inr != null &&
                            h.gross_expected_inr != null &&
                            h.net_expected_inr < h.gross_expected_inr;
                          return (
                            <div className="chat-hosp-card" key={h.hospital_id}>
                              <div style={{ fontWeight: 700, fontSize: "0.82rem" }}>{h.name}</div>
                              <div className="muted" style={{ fontSize: "0.75rem" }}>
                                {humanizeLabel(h.category)}
                                {h.distance_km != null ? ` · ${h.distance_km} km` : ""}
                                {hasPolicyDiff
                                  ? ` · Gross ${formatInr(h.gross_expected_inr)} → Net ${formatInr(h.net_expected_inr)}`
                                  : h.expected_cost_inr != null
                                  ? ` · ~${formatInr(h.expected_cost_inr)}`
                                  : ""}
                              </div>
                              <div className="inline-meta" style={{ marginTop: 3 }}>
                                {h.emergency_available && <span className="badge badge-err">24×7 ER</span>}
                                {h.abdm_enabled && <span className="badge badge-ok">ABDM</span>}
                                {(h.facilities || []).slice(0, 2).map((f) => (
                                  <span className="badge badge-soft" key={f}>{f}</span>
                                ))}
                                {hasPolicyDiff && (
                                  <span className="badge badge-ok">Save {formatInr(h.total_covered_inr)}</span>
                                )}
                              </div>
                              <div className="meta-links" style={{ marginTop: 5, fontSize: "0.75rem" }}>
                                <button
                                  type="button"
                                  className="inline-link-btn"
                                  onClick={() => onAddHospitalPlan(h, m.payload?.symptom_routing?.recommended_specialty)}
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
                                  Open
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

                  {Array.isArray(m.payload?.journey_steps) && m.payload.journey_steps.length > 0 && (
                    <div className="chat-remedy-box" style={{ background: "#f8fafc", borderColor: "#d5e0d9" }}>
                      <strong>Care Journey ({m.payload.journey_steps.length} steps):</strong>
                      <ol style={{ margin: "4px 0 0", paddingLeft: 18, fontSize: "0.77rem", lineHeight: 1.4 }}>
                        {m.payload.journey_steps.map((step, sIdx) => (
                          <li key={step.step || sIdx}>
                            <strong>{step.title || `Step ${step.step || sIdx + 1}`}:</strong>{" "}
                            {step.detail || step.description || ""}
                          </li>
                        ))}
                      </ol>
                    </div>
                  )}

                  {m.payload && (
                    <div className="chat-disclaimer">
                      {m.payload.disclaimer ||
                        "Navigation guidance only — not a medical diagnosis. Always consult a qualified doctor."}
                    </div>
                  )}

                  {m.payload && onOpenPopout && (
                    <div className="meta-links" style={{ marginTop: 6 }}>
                      <button
                        type="button"
                        className="inline-link-btn"
                        onClick={() =>
                          onOpenPopout({
                            query: messages[idx - 1]?.text || "",
                            loading: false,
                            result: m.payload,
                            error: "",
                          })
                        }
                      >
                        Pop Out Full Results ↗
                      </button>
                    </div>
                  )}
                </div>
              ))}
              {loading && <div className="chat-bubble assistant muted">Analyzing…</div>}
              <div ref={endRef} />
            </div>
          )}

          <div className="chat-quick-chips">
            {(QUICK_PROMPTS[langMode] || QUICK_PROMPTS.auto).map((q) => (
              <button
                key={q}
                type="button"
                className="chat-chip"
                onClick={() => sendMessage(q, { popout: true })}
              >
                {q}
              </button>
            ))}
          </div>

          <form className="chatbot-input-row" onSubmit={handleSubmit}>
            <button
              type="button"
              className="chatbot-mic-btn"
              onClick={() => {
                setOpen(false);
                onAttachDocument?.();
              }}
              title="Upload Prescription / Report"
              aria-label="Upload document"
            >
              📎
            </button>
            <button
              type="button"
              className={`chatbot-mic-btn ${listening ? "listening" : ""}`}
              onClick={startVoice}
              title={listening ? "Stop voice input" : "Speak (Voice Input)"}
              aria-label="Voice input"
            >
              {listening ? "●" : <MicSvg size={16} />}
            </button>
            <input
              id="chatbot-input"
              name="chatbot_message"
              type="text"
              value={listening ? interimText : input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={
                langMode === "hi"
                  ? "बोलें या लिखें..."
                  : langMode === "hinglish"
                  ? "Bolein ya type karein..."
                  : "Speak or type symptom / cost…"
              }
            />
            <button type="submit" className="btn btn-lime btn-sm" disabled={loading}>
              Go
            </button>
          </form>
        </div>
      )}

      <button
        type="button"
        className={`chatbot-fab ${listening ? "listening" : ""}`}
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-label="Toggle Voice & Chat Assistant"
      >
        <span>{open ? "✕" : <MicSvg size={18} />}</span>
        <span className="fab-label">{open ? "Close" : "Voice AI (EN/HI)"}</span>
      </button>
    </div>
  );
}
