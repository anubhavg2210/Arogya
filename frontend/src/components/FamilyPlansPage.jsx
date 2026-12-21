import React, { useMemo, useState } from "react";
import { buildMapsUrl, formatInr, humanizeLabel } from "../api/client";
import {
  AVAILABLE_POLICIES,
  computeMemberTotals,
  computePlanTotals,
  getPolicyLabel,
  isDemoMember,
  makeId,
  todayDateString,
} from "../state/healthStore";

function SimulatedQr({ seed }) {
  const cells = useMemo(() => {
    const str = String(seed || "ABHA");
    let hash = 2166136261;
    for (let i = 0; i < str.length; i += 1) {
      hash ^= str.charCodeAt(i);
      hash = Math.imul(hash, 16777619);
    }
    const grid = [];
    for (let r = 0; r < 9; r += 1) {
      for (let c = 0; c < 9; c += 1) {
        const corner = (r < 3 && c < 3) || (r < 3 && c > 5) || (r > 5 && c < 3);
        const bit = corner
          ? !(r === 1 && c === 1) && !(r === 1 && c === 7) && !(r === 7 && c === 1)
          : ((hash >> ((r * 9 + c) % 31)) ^ (r * 7 + c * 3)) & 1;
        if (bit) grid.push({ r, c });
      }
    }
    return grid;
  }, [seed]);

  return (
    <svg
      width="76"
      height="76"
      viewBox="0 0 9 9"
      role="img"
      aria-label="Simulated ABHA QR preview"
      style={{ background: "#fff", padding: 5, borderRadius: 8, border: "1px solid var(--border)", flexShrink: 0 }}
    >
      {cells.map((cell) => (
        <rect
          key={`${cell.r}-${cell.c}`}
          x={cell.c}
          y={cell.r}
          width="0.92"
          height="0.92"
          rx="0.12"
          fill="#0f172a"
        />
      ))}
    </svg>
  );
}

export default function FamilyPlansPage({
  members,
  selectedMember,
  hospitalsById,
  isRealAuth = false,
  isDemoMode = false,
  syncStatus = "",
  syncError = "",
  onRequireSignIn,
  privacyConsent = false,
  onGrantConsent,
  onRevokeAndClearConsent,
  onSelectMember,
  onAddMember,
  onUpdateMember,
  onRemoveMember,
  onAddPolicy,
  onRemovePolicy,
  onRemovePlan,
  onToggleReminder,
  onAddReminder,
  onDeleteReminder,
  onJumpToHospital,
  onNavigateTab,
}) {
  const canAccess = isRealAuth || isDemoMode;
  const [showAddMember, setShowAddMember] = useState(false);
  const [mName, setMName] = useState("");
  const [mRelation, setMRelation] = useState("Spouse");
  const [mAge, setMAge] = useState("34");
  const [mBlood, setMBlood] = useState("B+");
  const [mConditions, setMConditions] = useState("");
  const [mAbha, setMAbha] = useState("91-XXXX-XXXX-0000");
  const [mAbhaAddr, setMAbhaAddr] = useState("");

  const [polPlanId, setPolPlanId] = useState("pmjay_demo");
  const [polNumber, setPolNumber] = useState("");
  const [polDate, setPolDate] = useState(todayDateString());

  const [remTitle, setRemTitle] = useState("");
  const [remDate, setRemDate] = useState(todayDateString());
  const [remType, setRemType] = useState("appointment");
  const [notifMsg, setNotifMsg] = useState("");

  const handleExportJson = () => {
    const payload = {
      exported_at: new Date().toISOString(),
      mode: isRealAuth ? "postgresql_account" : "local_demo_sandbox",
      members,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `arogyanav-family-data-${todayDateString()}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleCheckNotifications = async () => {
    if (typeof window === "undefined" || !("Notification" in window)) {
      setNotifMsg("Browser notifications are not supported on this device.");
      return;
    }
    const perm = Notification.permission === "granted"
      ? "granted"
      : await Notification.requestPermission();
    if (perm !== "granted") {
      setNotifMsg("Notification permission denied.");
      return;
    }
    const today = todayDateString();
    const due = (selectedMember?.reminders || []).filter(
      (r) => !r.completed && r.dueDate && r.dueDate <= today
    );
    if (due.length === 0) {
      setNotifMsg("No overdue or due-today reminders for this member.");
      return;
    }
    new Notification("ArogyaNav Reminder Alert", {
      body: `${due.length} reminder(s) due: ${due.map((d) => d.title).slice(0, 2).join(", ")}`,
    });
    setNotifMsg(`Sent alert for ${due.length} due reminder(s).`);
  };

  const totals = computeMemberTotals(selectedMember);
  const costSum = Math.max(totals.total, 1);

  const handleCreateMember = (e) => {
    e.preventDefault();
    if (!mName.trim()) return;
    const handle =
      mAbhaAddr.trim() ||
      `${mName.trim().toLowerCase().replace(/[^a-z0-9]+/g, ".")}@abdm`;
    onAddMember({
      id: makeId("mem"),
      name: mName.trim(),
      relation: mRelation,
      age: Number(mAge) || 0,
      bloodGroup: mBlood,
      knownConditions: mConditions.trim(),
      abhaNumberMasked: mAbha.trim() || "",
      abhaAddress: handle,
      abhaConsent: Boolean(mAbha.trim() || handle),
      policies: [],
      medications: [],
      reports: [],
      plans: [],
      reminders: [],
    });
    setMName("");
    setMConditions("");
    setMAbhaAddr("");
    setShowAddMember(false);
  };

  const handleAttachPolicy = (e) => {
    e.preventDefault();
    if (!selectedMember) return;
    onAddPolicy(selectedMember.id, {
      planId: polPlanId,
      policyNumber: polNumber.trim() || "DEMO-LINKED",
      registeredDate: polDate || todayDateString(),
    });
    setPolNumber("");
  };

  const handleCreateReminder = (e) => {
    e.preventDefault();
    if (!selectedMember || !remTitle.trim()) return;
    onAddReminder(selectedMember.id, {
      id: makeId("rem"),
      title: remTitle.trim(),
      dueDate: remDate || todayDateString(),
      type: remType,
      completed: false,
    });
    setRemTitle("");
  };

  if (!canAccess) {
    return (
      <section className="signin-gate-card">
        <div className="signin-gate-kicker">Sign In Required · Family &amp; Expense Planning</div>
        <h2>Manage your family&apos;s ABHA cards, care plans &amp; live expenses</h2>
        <p className="muted" style={{ maxWidth: 620, margin: "0 auto 18px" }}>
          Browsing Bhopal hospitals, multi-layer maps, cost comparisons, Jan Aushadhi medicines, emergency contacts, and voice triage are <strong>100% open without signing in</strong>. Sign in with Google or Email (Firebase JWT) only when saving family profiles, tracking expenses, or uploading medical documents.
        </p>
        <div className="signin-gate-actions">
          <button
            type="button"
            className="btn btn-lime"
            onClick={() =>
              onRequireSignIn?.("Sign in to access family health planning and expense tracking")
            }
          >
            Sign In with Google / Email
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => onNavigateTab?.("hospitals")}
          >
            Browse Hospitals &amp; Map
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => onNavigateTab?.("costs")}
          >
            Compare Costs
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => onNavigateTab?.("emergency")}
          >
            Emergency &amp; Blood Banks
          </button>
        </div>
      </section>
    );
  }

  if (!selectedMember) {
    return (
      <section className="card">
        <h2>Family &amp; Care Plans</h2>
        <p className="muted">
          {syncStatus === "loading"
            ? "Loading your family profiles from PostgreSQL..."
            : "No family members found yet. Add one below to get started."}
        </p>
        {syncError && <div className="alert alert-err" style={{ marginTop: 10 }}>{syncError}</div>}
        <form onSubmit={handleCreateMember} className="subpanel" style={{ marginTop: 12 }}>
          <h3 style={{ fontSize: "0.95rem", marginBottom: 10 }}>Create First Family Member</h3>
          <div className="form-grid-2">
            <label className="field" htmlFor="first-mem-name">
              Full Name
              <input
                id="first-mem-name"
                type="text"
                required
                value={mName}
                onChange={(e) => setMName(e.target.value)}
                placeholder="e.g. Meera Verma"
              />
            </label>
            <label className="field" htmlFor="first-mem-rel">
              Relation
              <select id="first-mem-rel" value={mRelation} onChange={(e) => setMRelation(e.target.value)}>
                <option value="Self">Self</option>
                <option value="Spouse">Spouse</option>
                <option value="Father">Father</option>
                <option value="Mother">Mother</option>
                <option value="Child">Child</option>
                <option value="Other">Other</option>
              </select>
            </label>
          </div>
          <div className="actions">
            <button type="submit" className="btn btn-primary btn-sm">+ Create Member</button>
          </div>
        </form>
      </section>
    );
  }

  return (
    <div>
      {/* PRIVACY CONSENT & DATA CONTROL */}
      <section className="card" style={{ marginBottom: 14 }}>
        <div className="card-header" style={{ marginBottom: 6 }}>
          <div>
            <h2 style={{ fontSize: "1rem" }}>Health Data Privacy &amp; Consent</h2>
            <p className="muted" style={{ fontSize: "0.82rem" }}>
              {isRealAuth
                ? "Family members, care plans, and reminders sync with PostgreSQL (owner-scoped by user_id). Policies, medications, and report logs remain stored locally per account. Signing in alone does not grant storage consent."
                : "Demo Mode stores all sandbox profiles, care plans, medications, and reports strictly in your browser localStorage. Signing in alone does not grant storage consent."}
            </p>
          </div>
          <div className="header-controls">
            <span className={`badge ${isRealAuth ? "badge-info" : "badge-warn"}`}>
              {isRealAuth ? "PostgreSQL Account Sync" : "Local Demo Sandbox"}
            </span>
            <span className={`badge ${privacyConsent ? "badge-ok" : "badge-warn"}`}>
              {privacyConsent ? "Consent Granted" : "Consent Required"}
            </span>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={handleExportJson}
            >
              Export JSON
            </button>
            {privacyConsent ? (
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => {
                  if (
                    window.confirm(
                      "Revoke consent and clear ALL stored personal details (name, age, conditions, masked ABHA, policies, medications, reports, plans, and reminders)?"
                    )
                  ) {
                    onRevokeAndClearConsent?.();
                  }
                }}
              >
                Revoke &amp; Wipe Data
              </button>
            ) : (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => onGrantConsent?.()}
              >
                Grant Storage Consent
              </button>
            )}
          </div>
        </div>
        {syncError && <div className="alert alert-err" style={{ marginTop: 8 }}>{syncError}</div>}
      </section>

      {/* FAMILY MEMBER STRIP */}
      <section className="card">
        <div className="card-header">
          <div>
            <h2>Family Members &amp; Health Cards</h2>
            <p className="muted">
              Select a family member to view their ABHA ID, insurance cards, registered dates, active hospital plans, and live itemized cost split.
            </p>
          </div>
          <div className="header-controls">
            {members.some(isDemoMember) && (
              <span className="badge badge-warn">Demo Profile Mode (localStorage)</span>
            )}
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => setShowAddMember((s) => !s)}
            >
              {showAddMember ? "Close Form" : "+ Add Family Member"}
            </button>
          </div>
        </div>

        <div className="member-strip">
          {members.map((m) => {
            const active = m.id === selectedMember.id;
            const mTot = computeMemberTotals(m);
            return (
              <button
                key={m.id}
                type="button"
                className={`member-card ${active ? "active" : ""}`}
                onClick={() => onSelectMember(m.id)}
              >
                <div className="member-avatar">
                  {m.name.slice(0, 1).toUpperCase()}
                </div>
                <div style={{ textAlign: "left", minWidth: 0 }}>
                  <div className="member-name">{m.name}</div>
                  <div className="muted">
                    {m.relation}
                    {m.age ? ` · Age ${m.age}` : ""}
                    {m.bloodGroup ? ` · ${m.bloodGroup}` : ""}
                  </div>
                  <div className="inline-meta" style={{ marginTop: 4 }}>
                    <span className="badge">
                      {m.policies?.length || 0} {(m.policies?.length || 0) === 1 ? "card" : "cards"}
                    </span>
                    <span className="badge badge-info">
                      {m.plans?.length || 0} {(m.plans?.length || 0) === 1 ? "plan" : "plans"}
                    </span>
                    {mTot.total > 0 && (
                      <span className="badge badge-ok">{formatInr(mTot.total)}</span>
                    )}
                  </div>
                </div>
              </button>
            );
          })}
        </div>

        {showAddMember && (
          <form onSubmit={handleCreateMember} className="subpanel">
            <h3 style={{ fontSize: "0.95rem", marginBottom: 10 }}>Add New Family Member</h3>
            <div className="form-grid">
              <label className="field" htmlFor="new-mem-name">
                Full Name
                <input
                  id="new-mem-name"
                  name="member_name"
                  type="text"
                  required
                  value={mName}
                  onChange={(e) => setMName(e.target.value)}
                  placeholder="e.g. Sunita Verma"
                />
              </label>
              <label className="field" htmlFor="new-mem-rel">
                Relation
                <select
                  id="new-mem-rel"
                  name="member_relation"
                  value={mRelation}
                  onChange={(e) => setMRelation(e.target.value)}
                >
                  <option value="Self">Self</option>
                  <option value="Father">Father</option>
                  <option value="Mother">Mother</option>
                  <option value="Spouse">Spouse</option>
                  <option value="Child">Child</option>
                  <option value="Other">Other</option>
                </select>
              </label>
              <label className="field" htmlFor="new-mem-age">
                Age
                <input
                  id="new-mem-age"
                  name="member_age"
                  type="number"
                  min="0"
                  max="120"
                  value={mAge}
                  onChange={(e) => setMAge(e.target.value)}
                />
              </label>
              <label className="field" htmlFor="new-mem-bg">
                Blood Group
                <select
                  id="new-mem-bg"
                  name="member_blood_group"
                  value={mBlood}
                  onChange={(e) => setMBlood(e.target.value)}
                >
                  {["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"].map((g) => (
                    <option key={g} value={g}>{g}</option>
                  ))}
                </select>
              </label>
              <label className="field" htmlFor="new-mem-abha">
                Masked ABHA Number
                <input
                  id="new-mem-abha"
                  name="member_abha"
                  type="text"
                  value={mAbha}
                  onChange={(e) => setMAbha(e.target.value)}
                  placeholder="91-XXXX-XXXX-1234"
                />
              </label>
              <label className="field" htmlFor="new-mem-abha-addr">
                ABHA Address
                <input
                  id="new-mem-abha-addr"
                  name="member_abha_addr"
                  type="text"
                  value={mAbhaAddr}
                  onChange={(e) => setMAbhaAddr(e.target.value)}
                  placeholder="name@abdm"
                />
              </label>
              <label className="field span-all" htmlFor="new-mem-cond">
                Known Conditions (optional)
                <input
                  id="new-mem-cond"
                  name="member_conditions"
                  type="text"
                  value={mConditions}
                  onChange={(e) => setMConditions(e.target.value)}
                  placeholder="e.g. Diabetes, Hypertension"
                />
              </label>
            </div>
            <div className="actions">
              <button type="submit" className="btn btn-primary">Save Family Member</button>
            </div>
          </form>
        )}
      </section>

      {/* LIVE COST TRACKER & ITEMIZED SPLIT */}
      <div className="grid-2">
        <section className="card">
          <div className="card-header">
            <div>
              <h2>{selectedMember.name}&apos;s Live Cost Summary</h2>
              <p className="muted">
                Updates automatically whenever you pick a hospital, run cost estimation, or scan a prescription/report.
              </p>
            </div>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => onNavigateTab("ocr")}
            >
              + Scan Report
            </button>
          </div>

          <div className="stat-row-2">
            <div className="stat-box">
              <div className="label">Approx. Total Plan Cost</div>
              <div className="value" style={{ fontSize: "1.4rem", color: "var(--primary-dark)" }}>
                {formatInr(totals.total)}
              </div>
            </div>
            <div className="stat-box">
              <div className="label">Est. Generic + Lab Savings</div>
              <div className="value" style={{ fontSize: "1.4rem", color: "var(--ok-text)" }}>
                {formatInr(totals.savings)}
              </div>
            </div>
          </div>

          {/* Stacked visual division bar */}
          <div className="cost-split-bar" aria-label="Itemized cost split">
            <div
              className="seg-base"
              style={{ width: `${(totals.base / costSum) * 100}%` }}
              title={`Consultation / Base: ${formatInr(totals.base)}`}
            />
            <div
              className="seg-diag"
              style={{ width: `${(totals.diag / costSum) * 100}%` }}
              title={`Diagnostics: ${formatInr(totals.diag)}`}
            />
            <div
              className="seg-meds"
              style={{ width: `${(totals.meds / costSum) * 100}%` }}
              title={`Medicines: ${formatInr(totals.meds)}`}
            />
            <div
              className="seg-fup"
              style={{ width: `${(totals.followup / costSum) * 100}%` }}
              title={`Follow-up: ${formatInr(totals.followup)}`}
            />
          </div>

          <div className="cost-legend">
            <div><span className="dot seg-base" /> Base / Consult: <strong>{formatInr(totals.base)}</strong></div>
            <div><span className="dot seg-diag" /> Diagnostics: <strong>{formatInr(totals.diag)}</strong></div>
            <div><span className="dot seg-meds" /> Medicines: <strong>{formatInr(totals.meds)}</strong></div>
            <div><span className="dot seg-fup" /> Follow-up: <strong>{formatInr(totals.followup)}</strong></div>
          </div>

          <div style={{ marginTop: 14 }}>
            <h3 style={{ fontSize: "0.92rem", marginBottom: 8 }}>
              Selected Plans &amp; Registered Dates ({selectedMember.plans?.length || 0})
            </h3>
            {(!selectedMember.plans || selectedMember.plans.length === 0) ? (
              <div className="empty-guide">
                No plans added yet for {selectedMember.name}. Go to{" "}
                <button
                  type="button"
                  className="inline-link-btn"
                  onClick={() => onNavigateTab("hospitals")}
                >
                  Hospitals
                </button>{" "}
                or{" "}
                <button
                  type="button"
                  className="inline-link-btn"
                  onClick={() => onNavigateTab("labs")}
                >
                  Diagnostic Labs
                </button>{" "}
                or ask the floating AI chatbot to add one.
              </div>
            ) : (
              <div className="plan-list">
                {selectedMember.plans.map((p) => {
                  const pt = computePlanTotals(p);
                  const hosp = p.hospitalId ? hospitalsById[p.hospitalId] : null;
                  const maps = hosp ? buildMapsUrl(hosp.latitude, hosp.longitude) : null;
                  return (
                    <div className="plan-item" key={p.id}>
                      <div className="plan-item-head">
                        <div>
                          <strong>{p.treatmentName}</strong>
                          <div className="muted">
                            {p.hospitalName || "Hospital not selected"} · Registered:{" "}
                            <strong>{p.registeredDate}</strong>
                          </div>
                        </div>
                        <div className="inline-meta" style={{ marginTop: 0 }}>
                          <span className="badge badge-info">{humanizeLabel(p.status)}</span>
                          <span className="badge badge-ok">{formatInr(pt.total)}</span>
                        </div>
                      </div>
                      <div className="muted" style={{ marginTop: 4, fontSize: "0.8rem" }}>
                        Base {formatInr(pt.base)} · Diagnostics {formatInr(pt.diag)} · Meds{" "}
                        {formatInr(pt.meds)} · Follow-up {formatInr(pt.followup)}
                        {pt.savings > 0 ? ` · Saving ~${formatInr(pt.savings)}` : ""}
                      </div>
                      <div className="meta-links" style={{ marginTop: 8 }}>
                        {p.hospitalId && (
                          <button
                            type="button"
                            className="inline-link-btn"
                            onClick={() => onJumpToHospital(p.hospitalId)}
                          >
                            View in Hospitals Tab →
                          </button>
                        )}
                        {maps && (
                          <a className="map-link" href={maps} target="_blank" rel="noreferrer">
                            Google Maps ↗
                          </a>
                        )}
                        <button
                          type="button"
                          className="inline-link-btn danger"
                          onClick={() => onRemovePlan(selectedMember.id, p.id)}
                        >
                          Remove
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </section>

        {/* ABHA CARD + POLICIES */}
        <section className="card">
          <div className="card-header">
            <div>
              <h2>ABHA Digital Health Card &amp; Policies</h2>
              <p className="muted">
                ABHA stores &amp; shares records digitally — it is <strong>NOT</strong> health insurance.
              </p>
            </div>
            {members.length > 1 && (
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => onRemoveMember(selectedMember.id)}
              >
                Delete Member
              </button>
            )}
          </div>

          <div className="abha-card">
            <div style={{ minWidth: 0, flex: 1 }}>
              <div className="abha-kicker">ABDM Sandbox Health ID (Simulated)</div>
              <div className="abha-name">{selectedMember.name}</div>
              <div className="abha-meta">
                ABHA No: <strong>{selectedMember.abhaNumberMasked || "Not linked"}</strong>
              </div>
              <div className="abha-meta">
                Address: <strong>{selectedMember.abhaAddress || "Not linked"}</strong>
              </div>
              <label className="loc-toggle" htmlFor="abha-consent-toggle" style={{ marginTop: 8, fontSize: "0.8rem" }}>
                <input
                  id="abha-consent-toggle"
                  name="abha_consent"
                  type="checkbox"
                  checked={Boolean(selectedMember.abhaConsent)}
                  onChange={(e) =>
                    onUpdateMember(selectedMember.id, { abhaConsent: e.target.checked })
                  }
                />
                <span>Consent granted for record sharing</span>
              </label>
            </div>
            {selectedMember.abhaAddress && <SimulatedQr seed={selectedMember.abhaAddress} />}
          </div>

          <div style={{ marginTop: 14 }}>
            <h3 style={{ fontSize: "0.92rem", marginBottom: 8 }}>
              Linked Insurance Policies &amp; Schemes ({selectedMember.policies?.length || 0})
            </h3>
            <div className="policy-list">
              {(selectedMember.policies || []).map((pol, idx) => (
                <div className="policy-row" key={`${pol.planId}-${idx}`}>
                  <div>
                    <strong>{getPolicyLabel(pol.planId)}</strong>
                    <div className="muted">
                      Policy No: {pol.policyNumber} · Registered: {pol.registeredDate}
                    </div>
                  </div>
                  <div className="inline-meta" style={{ marginTop: 0 }}>
                    <span className="badge badge-ok">Insurance / Scheme</span>
                    <button
                      type="button"
                      className="inline-link-btn danger"
                      onClick={() => onRemovePolicy(selectedMember.id, idx)}
                    >
                      Remove
                    </button>
                  </div>
                </div>
              ))}
            </div>

            <form onSubmit={handleAttachPolicy} className="subpanel" style={{ marginTop: 12 }}>
              <div className="form-grid-2">
                <label className="field span-all" htmlFor="add-pol-plan">
                  Add Insurance Policy / Scheme
                  <select
                    id="add-pol-plan"
                    name="policy_plan"
                    value={polPlanId}
                    onChange={(e) => setPolPlanId(e.target.value)}
                  >
                    {AVAILABLE_POLICIES.map((p) => (
                      <option key={p.id} value={p.id}>{p.label}</option>
                    ))}
                  </select>
                </label>
                <label className="field" htmlFor="add-pol-num">
                  Masked Policy / Scheme No.
                  <input
                    id="add-pol-num"
                    name="policy_number"
                    type="text"
                    value={polNumber}
                    onChange={(e) => setPolNumber(e.target.value)}
                    placeholder="e.g. LIC-XXXX-1234"
                  />
                </label>
                <label className="field" htmlFor="add-pol-date">
                  Registered Date
                  <input
                    id="add-pol-date"
                    name="policy_date"
                    type="date"
                    value={polDate}
                    onChange={(e) => setPolDate(e.target.value)}
                  />
                </label>
              </div>
              <div className="actions">
                <button type="submit" className="btn btn-primary btn-sm">
                  + Link Policy
                </button>
              </div>
            </form>
          </div>
        </section>
      </div>

      {/* REPORTS, MEDICATIONS & REMINDERS */}
      <div className="grid-2">
        <section className="card">
          <div className="card-header">
            <div>
              <h2>Reports &amp; Medications Timeline</h2>
              <p className="muted">
                {selectedMember.knownConditions
                  ? `Conditions: ${selectedMember.knownConditions}`
                  : "Upload prescriptions or lab reports to auto-populate this locker."}
              </p>
            </div>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => onNavigateTab("ocr")}
            >
              Upload New
            </button>
          </div>

          <h3 style={{ fontSize: "0.9rem", marginBottom: 6 }}>
            Current Medications ({selectedMember.medications?.length || 0})
          </h3>
          {(!selectedMember.medications || selectedMember.medications.length === 0) ? (
            <p className="muted">No active medications logged yet.</p>
          ) : (
            <ul className="clean-list">
              {selectedMember.medications.map((med, i) => (
                <li key={`${med.name}-${i}`}>
                  <strong>{med.name}</strong> — {med.dosage || "Confirm with doctor"}{" "}
                  <span className="badge">{med.source || "History"}</span>
                </li>
              ))}
            </ul>
          )}

          <h3 style={{ fontSize: "0.9rem", margin: "14px 0 6px" }}>
            Uploaded / Synced Reports ({selectedMember.reports?.length || 0})
          </h3>
          {(!selectedMember.reports || selectedMember.reports.length === 0) ? (
            <p className="muted">No reports synced yet.</p>
          ) : (
            <div className="plan-list">
              {selectedMember.reports.map((rep) => (
                <div className="plan-item" key={rep.id}>
                  <div className="plan-item-head">
                    <strong>{rep.title}</strong>
                    <div className="inline-meta" style={{ marginTop: 0 }}>
                      <span className="badge">{humanizeLabel(rep.type)}</span>
                      <span className="badge badge-info">
                        {rep.syncedToAbha ? "ABHA Linked" : "Sandbox Locker (Local)"}
                      </span>
                    </div>
                  </div>
                  <div className="muted">{rep.date} · {rep.source}</div>
                  {rep.summary && <p style={{ margin: "4px 0 0", fontSize: "0.84rem" }}>{rep.summary}</p>}
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h2>Appointments &amp; Follow-up Reminders</h2>
              <p className="muted">Track check-ins, lab tests, and medication reminders.</p>
            </div>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={handleCheckNotifications}
            >
              Enable Due Alerts
            </button>
          </div>
          {notifMsg && <div className="alert alert-info" style={{ marginBottom: 8 }}>{notifMsg}</div>}

          <div className="policy-list">
            {(selectedMember.reminders || []).length === 0 ? (
              <p className="muted">No reminders yet.</p>
            ) : (
              selectedMember.reminders.map((rem) => {
                const today = todayDateString();
                const isOverdue = !rem.completed && rem.dueDate && rem.dueDate < today;
                const isDueToday = !rem.completed && rem.dueDate === today;
                return (
                  <div className={`reminder-row ${rem.completed ? "done" : ""}`} key={rem.id}>
                    <input
                      type="checkbox"
                      aria-label={`Mark ${rem.title} complete`}
                      checked={Boolean(rem.completed)}
                      onChange={() => onToggleReminder(selectedMember.id, rem.id)}
                    />
                    <div style={{ flex: 1 }}>
                      <strong>{rem.title}</strong>
                      <div className="muted">
                        Due: {rem.dueDate} · {humanizeLabel(rem.type)}{" "}
                        {isOverdue && <span className="badge badge-err">Overdue</span>}
                        {isDueToday && <span className="badge badge-warn">Due Today</span>}
                      </div>
                    </div>
                    {onDeleteReminder && (
                      <button
                        type="button"
                        className="inline-link-btn danger"
                        onClick={() => onDeleteReminder(selectedMember.id, rem.id)}
                      >
                        Delete
                      </button>
                    )}
                  </div>
                );
              })
            )}
          </div>

          <form onSubmit={handleCreateReminder} className="subpanel" style={{ marginTop: 12 }}>
            <div className="form-grid-2">
              <label className="field span-all" htmlFor="rem-title">
                New Reminder
                <input
                  id="rem-title"
                  name="reminder_title"
                  type="text"
                  value={remTitle}
                  onChange={(e) => setRemTitle(e.target.value)}
                  placeholder="e.g. Follow-up X-ray at Bhopal Imaging"
                />
              </label>
              <label className="field" htmlFor="rem-date">
                Due Date
                <input
                  id="rem-date"
                  name="reminder_date"
                  type="date"
                  value={remDate}
                  onChange={(e) => setRemDate(e.target.value)}
                />
              </label>
              <label className="field" htmlFor="rem-type">
                Type
                <select
                  id="rem-type"
                  name="reminder_type"
                  value={remType}
                  onChange={(e) => setRemType(e.target.value)}
                >
                  <option value="followup">Follow-up</option>
                  <option value="appointment">Appointment</option>
                  <option value="test">Lab Test</option>
                  <option value="medication">Medication</option>
                </select>
              </label>
            </div>
            <div className="actions">
              <button type="submit" className="btn btn-primary btn-sm">
                + Add Reminder
              </button>
            </div>
          </form>
        </section>
      </div>
    </div>
  );
}
