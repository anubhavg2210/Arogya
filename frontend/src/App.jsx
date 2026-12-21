import React, { useEffect, useMemo, useState } from "react";
import { apiFetch } from "./api/client";
import Layout from "./components/Layout";
import HospitalsDiscoveryPage from "./components/HospitalsDiscoveryPage";
import FamilyPlansPage from "./components/FamilyPlansPage";
import CostCoveragePage from "./components/CostCoveragePage";
import MedicinesOcrPage from "./components/MedicinesOcrPage";
import EmergencyPage from "./components/EmergencyPage";
import AdminPage from "./components/AdminPage";
import FloatingChatbot from "./components/FloatingChatbot";
import AuthModal from "./components/AuthModal";
import {
  loadHealthState,
  makeId,
  saveHealthState,
  todayDateString,
} from "./state/healthStore";

import HeroAndNavigation from "./sections/hero-and-navigation/App.jsx";
import "./sections/hero-and-navigation/style.css";
import YouVeoutgrownGoodEnough from "./sections/you-veoutgrown-good-enough/App.jsx";
import "./sections/you-veoutgrown-good-enough/style.css";
import MasterYourMoney from "./sections/master-your-money/App.jsx";
import "./sections/master-your-money/style.css";
import PayablesThatStayOnTrack from "./sections/payables-that-stay-on-track/App.jsx";
import "./sections/payables-that-stay-on-track/style.css";
import PressRecognition from "./sections/press-recognition/App.jsx";
import "./sections/press-recognition/style.css";
import WhyOwnersChooseRelay from "./sections/why-owners-choose-relay/App.jsx";
import "./sections/why-owners-choose-relay/style.css";
import FooterAndDisclosures from "./sections/footer-and-disclosures/App.jsx";
import "./sections/footer-and-disclosures/style.css";

const parseHash = (hash) => {
  if (hash === "#admin" || (typeof window !== "undefined" && window.location.pathname === "/admin")) {
    return { view: "admin", tab: null };
  }
  if (hash === "#app/emergency") return { view: "app", tab: "emergency" };
  if (hash === "#app/hospitals") return { view: "app", tab: "hospitals" };
  if (hash === "#app/plans") return { view: "app", tab: "plans" };
  if (hash === "#app/costs") return { view: "app", tab: "costs" };
  if (hash === "#app/ocr") return { view: "app", tab: "ocr" };
  if (hash.startsWith("#app")) return { view: "app", tab: null };
  return { view: "landing", tab: null };
};

export default function App() {
  const initialRoute = parseHash(window.location.hash);
  const [view, setView] = useState(initialRoute.view);
  const [activeTab, setActiveTab] = useState(initialRoute.tab || "hospitals");
  const [highlightedHospitalId, setHighlightedHospitalId] = useState(null);
  const [initialChatPrompt, setInitialChatPrompt] = useState("");
  const [authModalOpen, setAuthModalOpen] = useState(false);

  const [store, setStore] = useState(() => loadHealthState());
  const [hospitalsMap, setHospitalsMap] = useState({});

  const [coords, setCoords] = useState({
    enabled: true,
    lat: "23.2338",
    lng: "77.4195",
  });
  const [healthStatus, setHealthStatus] = useState({
    ok: false,
    label: "Checking API...",
  });
  const [aiHealthStatus, setAiHealthStatus] = useState({
    ok: false,
    label: "Checking AI...",
  });

  useEffect(() => {
    saveHealthState(store);
  }, [store]);

  useEffect(() => {
    const onHash = () => {
      const route = parseHash(window.location.hash);
      setView(route.view);
      if (route.tab) {
        setActiveTab(route.tab);
      }
      window.scrollTo({ top: 0 });
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  useEffect(() => {
    apiFetch("/health")
      .then((res) => {
        const backend = res.data?.repository_backend || "ok";
        setHealthStatus({ ok: true, label: `API Online (${backend})` });
      })
      .catch(() => {
        setHealthStatus({ ok: false, label: "API Offline" });
      });

    apiFetch("/api/ai/health")
      .then((res) => {
        const loaded = res.data?.cost_model_loaded;
        const r2 = res.data?.cost_model_metrics?.selected_metrics?.total_r2;
        setAiHealthStatus({
          ok: Boolean(loaded),
          label: loaded ? `AI Ready (R² ${r2 ?? "ok"})` : "AI Degraded",
        });
      })
      .catch(() => {
        setAiHealthStatus({ ok: false, label: "AI Offline" });
      });

    apiFetch("/api/hospitals?limit=50")
      .then((res) => {
        const map = {};
        for (const h of res.data || []) map[h.hospital_id] = h;
        setHospitalsMap(map);
      })
      .catch(() => {});
  }, []);

  const selectedMember = useMemo(
    () => store.members.find((m) => m.id === store.selectedMemberId) || store.members[0] || null,
    [store]
  );

  const updateMember = (memberId, updater) => {
    setStore((prev) => ({
      ...prev,
      members: prev.members.map((m) => {
        if (m.id !== memberId) return m;
        return typeof updater === "function" ? updater(m) : { ...m, ...updater };
      }),
    }));
  };

  const handleAddHospitalPlan = (hospital, specialtyOverride = null) => {
    if (!selectedMember || !hospital || !store.auth?.privacyConsent) return;
    const estCost = Number(hospital.expected_cost_inr || 0);
    const defaultConsult =
      hospital.category === "govt" ? 20 : hospital.category === "trust" ? 150 : 600;
    const baseCost = estCost > 0 ? estCost : defaultConsult;
    const spec =
      specialtyOverride || (hospital.specialties && hospital.specialties[0]) || "General Medicine";
    const plan = {
      id: makeId("plan"),
      hospitalId: hospital.hospital_id,
      hospitalName: hospital.name,
      treatmentName: `${spec} Consultation`,
      specialty: spec,
      roomCategory: "opd",
      status: "active",
      registeredDate: todayDateString(),
      baseCostInr: baseCost,
      diagnosticsCostInr: 0,
      medicinesCostInr: 0,
      followupCostInr: hospital.category === "govt" ? 20 : 250,
      savingsInr: 0,
      source: "user_selected_demo",
    };
    updateMember(selectedMember.id, (m) => ({
      ...m,
      plans: [plan, ...(m.plans || [])],
    }));
  };

  const handleAddCostPlan = (planInput) => {
    if (!selectedMember) return;
    const plan = {
      id: makeId("plan"),
      ...planInput,
      status: "planned",
      registeredDate: todayDateString(),
      source: "ml_cost_estimate_demo",
    };
    updateMember(selectedMember.id, (m) => ({
      ...m,
      plans: [plan, ...(m.plans || [])],
    }));
  };

  const handleSyncOcrToMember = (memberId, ocrResult, fileName) => {
    const medMatches = ocrResult?.jan_aushadhi?.matches || [];
    const labMatches = ocrResult?.lab_savings?.matches || [];
    const addMeds = Number(ocrResult?.plan_cost_delta?.add_medicines_inr || 0);
    const addDiag = Number(ocrResult?.plan_cost_delta?.add_diagnostics_inr || 0);
    const savings = Number(ocrResult?.plan_cost_delta?.estimated_total_savings_inr || 0);
    const summaryText =
      ocrResult?.report_summary?.summary_bullets?.join(" ") ||
      `${medMatches.length} medicine(s) and ${labMatches.length} lab test(s) extracted via ${ocrResult?.ocr_engine_used || "RapidOCR"}.`;

    updateMember(memberId, (m) => {
      const nextReports = [
        {
          id: makeId("rep"),
          title: fileName,
          date: todayDateString(),
          type: ocrResult?.record_type || "prescription",
          summary: summaryText,
          source: ocrResult?.ocr_engine_used || "rapidocr_local",
          syncedToAbha: true,
        },
        ...(m.reports || []),
      ];

      const newMeds = medMatches.map((med) => ({
        name: med.matched_term || med.generic_salt,
        dosage: med.pack_size || "Verify dosage with doctor",
        source: "OCR + Jan Aushadhi",
      }));

      // Live-update latest active plan OR create a new plan from OCR delta
      const existingPlans = [...(m.plans || [])];
      if (existingPlans.length > 0 && (addMeds > 0 || addDiag > 0 || savings > 0)) {
        const top = { ...existingPlans[0] };
        top.medicinesCostInr = Number(top.medicinesCostInr || 0) + addMeds;
        top.diagnosticsCostInr = Number(top.diagnosticsCostInr || 0) + addDiag;
        top.savingsInr = Number(top.savingsInr || 0) + savings;
        existingPlans[0] = top;
      } else if (addMeds > 0 || addDiag > 0) {
        existingPlans.unshift({
          id: makeId("plan"),
          hospitalId: null,
          hospitalName: "From scanned prescription/report",
          treatmentName: `Care update (${fileName})`,
          specialty: "General Medicine",
          roomCategory: "opd",
          status: "active",
          registeredDate: todayDateString(),
          baseCostInr: 0,
          diagnosticsCostInr: addDiag,
          medicinesCostInr: addMeds,
          followupCostInr: 0,
          savingsInr: savings,
          source: "ocr_scan_demo",
        });
      }

      return {
        ...m,
        reports: nextReports,
        medications: [...newMeds, ...(m.medications || [])],
        plans: existingPlans,
      };
    });
  };

  const handleJumpToHospital = (hospitalId) => {
    setHighlightedHospitalId(hospitalId);
    setActiveTab("hospitals");
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const openApp = () => {
    window.location.hash = "#app";
    setView("app");
    window.scrollTo({ top: 0 });
  };

  const openLanding = () => {
    window.location.hash = "";
    setView("landing");
    window.scrollTo({ top: 0 });
  };

  if (view === "admin") {
    return (
      <AdminPage
        onBack={() => {
          window.location.hash = "#app";
          setView("app");
          window.scrollTo({ top: 0 });
        }}
      />
    );
  }

  if (view === "app") {
    return (
      <div className="arogyanav-app">
        <div className="workspace-strip">
          <span>ArogyaNav Live Workspace — Bhopal Demo &amp; Curated Public Data</span>
          <button
            type="button"
            className="workspace-strip-btn"
            onClick={openLanding}
          >
            Back to Landing Page
          </button>
        </div>

        <Layout
          activeTab={activeTab}
          onSelectTab={setActiveTab}
          healthStatus={healthStatus}
          aiHealthStatus={aiHealthStatus}
          coords={coords}
          onCoordsChange={setCoords}
          members={store.members}
          selectedMember={selectedMember}
          onSelectMember={(id) =>
            setStore((prev) => ({ ...prev, selectedMemberId: id }))
          }
          auth={store.auth}
          onOpenAuth={() => setAuthModalOpen(true)}
        >
          {activeTab === "hospitals" && (
            <HospitalsDiscoveryPage
              coords={coords}
              selectedMember={selectedMember}
              highlightedHospitalId={highlightedHospitalId}
              onClearHighlight={() => setHighlightedHospitalId(null)}
              onAddHospitalPlan={handleAddHospitalPlan}
            />
          )}
          {activeTab === "plans" && (
            <FamilyPlansPage
              members={store.members}
              selectedMember={selectedMember}
              hospitalsById={hospitalsMap}
              privacyConsent={Boolean(store.auth?.privacyConsent)}
              onGrantConsent={() =>
                setStore((prev) => ({
                  ...prev,
                  auth: { ...prev.auth, privacyConsent: true },
                }))
              }
              onRevokeAndClearConsent={() =>
                setStore((prev) => ({
                  ...prev,
                  auth: { ...prev.auth, privacyConsent: false },
                  members: prev.members.map((m) => ({
                    ...m,
                    medications: [],
                    reports: [],
                    plans: [],
                    reminders: [],
                  })),
                }))
              }
              onSelectMember={(id) =>
                setStore((prev) => ({ ...prev, selectedMemberId: id }))
              }
              onAddMember={(newMem) =>
                setStore((prev) => ({
                  ...prev,
                  selectedMemberId: newMem.id,
                  members: [...prev.members, newMem],
                }))
              }
              onUpdateMember={updateMember}
              onRemoveMember={(id) =>
                setStore((prev) => {
                  const next = prev.members.filter((m) => m.id !== id);
                  return {
                    ...prev,
                    members: next,
                    selectedMemberId: next[0]?.id || "",
                  };
                })
              }
              onAddPolicy={(memId, pol) =>
                updateMember(memId, (m) => ({
                  ...m,
                  policies: [...(m.policies || []), pol],
                }))
              }
              onRemovePolicy={(memId, idx) =>
                updateMember(memId, (m) => ({
                  ...m,
                  policies: (m.policies || []).filter((_, i) => i !== idx),
                }))
              }
              onRemovePlan={(memId, planId) =>
                updateMember(memId, (m) => ({
                  ...m,
                  plans: (m.plans || []).filter((p) => p.id !== planId),
                }))
              }
              onToggleReminder={(memId, remId) =>
                updateMember(memId, (m) => ({
                  ...m,
                  reminders: (m.reminders || []).map((r) =>
                    r.id === remId ? { ...r, completed: !r.completed } : r
                  ),
                }))
              }
              onAddReminder={(memId, rem) =>
                updateMember(memId, (m) => ({
                  ...m,
                  reminders: [rem, ...(m.reminders || [])],
                }))
              }
              onJumpToHospital={handleJumpToHospital}
              onNavigateTab={setActiveTab}
            />
          )}
          {activeTab === "costs" && (
            <CostCoveragePage
              selectedMember={selectedMember}
              onAddCostPlan={handleAddCostPlan}
              onNavigateTab={setActiveTab}
            />
          )}
          {activeTab === "ocr" && (
            <MedicinesOcrPage
              coords={coords}
              selectedMember={selectedMember}
              onSyncOcrToMember={handleSyncOcrToMember}
              onNavigateTab={setActiveTab}
            />
          )}
          {activeTab === "emergency" && <EmergencyPage coords={coords} />}
        </Layout>

        <FloatingChatbot
          coords={coords}
          selectedMember={selectedMember}
          onJumpToHospital={handleJumpToHospital}
          onAddHospitalPlan={handleAddHospitalPlan}
          onNavigateTab={setActiveTab}
          initialPrompt={initialChatPrompt}
          onConsumeInitialPrompt={() => setInitialChatPrompt("")}
        />

        {authModalOpen && (
          <AuthModal
            auth={store.auth}
            onClose={() => setAuthModalOpen(false)}
            onDemoSignIn={({ name, email }) =>
              setStore((prev) => ({
                ...prev,
                auth: { ...prev.auth, signedIn: true, mode: "demo", name, email },
              }))
            }
            onSignOut={() =>
              setStore((prev) => ({
                ...prev,
                auth: { ...prev.auth, signedIn: false },
              }))
            }
            onToggleConsent={(val) =>
              setStore((prev) => ({
                ...prev,
                auth: { ...prev.auth, privacyConsent: val },
              }))
            }
          />
        )}
      </div>
    );
  }

  return (
    <div className="arogyanav-landing">
      <div
        style={{
          position: "fixed",
          bottom: 20,
          right: 20,
          zIndex: 9999,
          display: "flex",
          gap: 8,
          alignItems: "center",
          background: "#0f172a",
          color: "#fff",
          padding: "8px 12px",
          borderRadius: 999,
          boxShadow: "0 10px 25px rgba(15,23,42,0.28)",
          fontFamily: "system-ui, sans-serif",
          fontSize: "0.84rem",
        }}
      >
        <span
          style={{
            width: 8,
            height: 8,
            borderRadius: "50%",
            background: healthStatus.ok ? "#22c55e" : "#ef4444",
            flexShrink: 0,
          }}
        />
        <span>{healthStatus.label}</span>
        <button
          type="button"
          onClick={openApp}
          style={{
            background: "#0d9488",
            color: "#fff",
            border: "none",
            borderRadius: 999,
            padding: "6px 14px",
            fontWeight: 600,
            cursor: "pointer",
            fontSize: "0.82rem",
            whiteSpace: "nowrap",
          }}
        >
          Open ArogyaNav App
        </button>
      </div>

      <div className="hero-and-navigation-root">
        <HeroAndNavigation
          onHeroSubmit={(text) => {
            setInitialChatPrompt(text);
            setActiveTab("hospitals");
            window.location.hash = "#app";
          }}
        />
      </div>
      <div className="you-veoutgrown-good-enough-root"><YouVeoutgrownGoodEnough /></div>
      <div className="master-your-money-root"><MasterYourMoney /></div>
      <div className="payables-that-stay-on-track-root"><PayablesThatStayOnTrack /></div>
      <div className="press-recognition-root"><PressRecognition /></div>
      <div className="why-owners-choose-relay-root"><WhyOwnersChooseRelay /></div>
      <div className="footer-and-disclosures-root"><FooterAndDisclosures /></div>
    </div>
  );
}
