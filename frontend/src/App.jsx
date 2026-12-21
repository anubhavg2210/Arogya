import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { apiFetch, setAuthTokenProvider } from "./api/client";
import {
  firebaseSignOut,
  getFirebaseIdToken,
  isFirebaseConfigured,
  subscribeFirebaseAuth,
} from "./lib/firebase";
import {
  clearDirectGoogleToken,
  decodeJwtPayloadForDisplay,
  getDirectGoogleToken,
} from "./lib/googleOAuth";
import Layout from "./components/Layout";
import HospitalsDiscoveryPage from "./components/HospitalsDiscoveryPage";
import DiagnosticLabsPage from "./components/DiagnosticLabsPage";
import FamilyPlansPage from "./components/FamilyPlansPage";
import CostCoveragePage from "./components/CostCoveragePage";
import MedicinesOcrPage from "./components/MedicinesOcrPage";
import EmergencyPage from "./components/EmergencyPage";
import AdminPage from "./components/AdminPage";
import FloatingChatbot from "./components/FloatingChatbot";
import ResultsPopout from "./components/ResultsPopout";
import AuthModal from "./components/AuthModal";
import {
  isDemoMember,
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
  if (hash === "#app/labs") return { view: "app", tab: "labs" };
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
  const [authGateReason, setAuthGateReason] = useState("");
  const [autoVoiceTrigger, setAutoVoiceTrigger] = useState(0);
  const [toast, setToast] = useState("");
  const [popoutState, setPopoutState] = useState({
    open: false,
    query: "",
    loading: false,
    result: null,
    error: "",
  });

  const [store, setStore] = useState(() => loadHealthState());
  const storeRef = useRef(store);
  storeRef.current = store;
  const pendingActionRef = useRef(null);
  const toastTimerRef = useRef(null);

  const [hospitalsMap, setHospitalsMap] = useState({});
  const [allMapData, setAllMapData] = useState({
    hospitals: [],
    labs: [],
    stores: [],
    bloodBanks: [],
    ambulances: [],
  });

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

  // Provide the active Firebase JWT or direct Google OAuth ID token to apiFetch
  // for protected backend endpoints (/api/family, /api/plans, /api/reminders, /api/admin).
  useEffect(() => {
    setAuthTokenProvider(async () => {
      if (isFirebaseConfigured) {
        const fbToken = await getFirebaseIdToken();
        if (fbToken) return fbToken;
      }
      return getDirectGoogleToken();
    });
    return () => setAuthTokenProvider(null);
  }, []);

  // Keep auth state synchronized with Firebase Auth session (email/password JWT or Firebase Google).
  useEffect(() => {
    if (!isFirebaseConfigured) {
      // Restore non-expired direct Google OAuth session on page reload if present.
      const existingGoogleToken = getDirectGoogleToken();
      if (existingGoogleToken) {
        const payload = decodeJwtPayloadForDisplay(existingGoogleToken);
        if (payload?.email || payload?.sub) {
          setStore((prev) => ({
            ...prev,
            auth: {
              ...prev.auth,
              signedIn: true,
              mode: "google",
              provider: "google.com",
              name: payload.name || payload.email?.split("@")[0] || "Google User",
              email: payload.email || "",
              avatarUrl: payload.picture || null,
              emailVerified: Boolean(payload.email_verified),
              uid: payload.sub || null,
            },
          }));
        }
      }
      return undefined;
    }

    return subscribeFirebaseAuth((fbUser) => {
      if (fbUser) {
        clearDirectGoogleToken();
        setStore((prev) => ({
          ...prev,
          auth: {
            ...prev.auth,
            signedIn: true,
            mode: "firebase",
            provider: fbUser.provider,
            name: fbUser.name,
            email: fbUser.email,
            avatarUrl: fbUser.avatarUrl,
            emailVerified: fbUser.emailVerified,
            uid: fbUser.uid,
          },
        }));
      } else {
        const googleToken = getDirectGoogleToken();
        if (googleToken) {
          const payload = decodeJwtPayloadForDisplay(googleToken);
          if (payload?.email || payload?.sub) {
            setStore((prev) => ({
              ...prev,
              auth: {
                ...prev.auth,
                signedIn: true,
                mode: "google",
                provider: "google.com",
                name: payload.name || payload.email?.split("@")[0] || "Google User",
                email: payload.email || "",
                avatarUrl: payload.picture || null,
                emailVerified: Boolean(payload.email_verified),
                uid: payload.sub || null,
              },
            }));
            return;
          }
        }
        setStore((prev) =>
          prev.auth?.mode === "firebase" || prev.auth?.mode === "google"
            ? {
                ...prev,
                auth: {
                  ...prev.auth,
                  signedIn: false,
                  provider: null,
                  avatarUrl: null,
                  emailVerified: false,
                  uid: null,
                },
              }
            : prev
        );
      }
    });
  }, []);

  const handleFirebaseAuthSuccess = useCallback((fbUser, _idToken, consentOverride, options = {}) => {
    clearDirectGoogleToken();
    setStore((prev) => {
      const consentVal =
        typeof consentOverride === "boolean"
          ? consentOverride
          : Boolean(prev.auth?.privacyConsent);
      let nextMembers = prev.members;
      let nextSelectedMemberId = prev.selectedMemberId;
      if (options?.isNewAccount) {
        const realMembers = prev.members.filter((m) => !isDemoMember(m));
        const newOwner = {
          id: makeId("mem"),
          name: fbUser.name || fbUser.email?.split("@")[0] || "Account Owner",
          relation: "Self",
          age: "",
          bloodGroup: "",
          knownConditions: "",
          abhaNumberMasked: "",
          abhaAddress: "",
          abhaConsent: consentVal,
          policies: [],
          medications: [],
          reports: [],
          plans: [],
          reminders: [],
        };
        nextMembers = realMembers.length > 0 ? realMembers : [newOwner];
        nextSelectedMemberId = nextMembers[0].id;
      }
      return {
        ...prev,
        selectedMemberId: nextSelectedMemberId,
        members: nextMembers,
        auth: {
          ...prev.auth,
          signedIn: true,
          mode: "firebase",
          provider: fbUser.provider,
          name: fbUser.name,
          email: fbUser.email,
          avatarUrl: fbUser.avatarUrl,
          emailVerified: fbUser.emailVerified,
          uid: fbUser.uid,
          privacyConsent: consentVal,
        },
      };
    });
  }, []);

  const handleDirectGoogleSuccess = useCallback((gUser, consentOverride) => {
    setStore((prev) => ({
      ...prev,
      auth: {
        ...prev.auth,
        signedIn: true,
        mode: "google",
        provider: "google.com",
        name: gUser.name,
        email: gUser.email,
        avatarUrl: gUser.avatarUrl,
        emailVerified: gUser.emailVerified,
        uid: gUser.sub,
        privacyConsent:
          typeof consentOverride === "boolean"
            ? consentOverride
            : Boolean(prev.auth?.privacyConsent),
      },
    }));
  }, []);

  const handleSignOut = useCallback(async () => {
    clearDirectGoogleToken();
    try {
      await firebaseSignOut();
    } catch {
      // Ignore sign-out errors if Firebase isn't configured
    }
    setStore((prev) => ({
      ...prev,
      auth: {
        ...prev.auth,
        signedIn: false,
        mode: "demo",
        provider: null,
        avatarUrl: null,
        emailVerified: false,
        uid: null,
      },
    }));
  }, []);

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
  }, []);

  useEffect(() => {
    const p = new URLSearchParams({ limit: "50" });
    if (coords.enabled && coords.lat !== "" && coords.lng !== "") {
      p.set("lat", coords.lat);
      p.set("lng", coords.lng);
    }
    const qs = p.toString();
    Promise.all([
      apiFetch(`/api/hospitals?${qs}`).catch(() => ({ data: [] })),
      apiFetch(`/api/labs/nearby?${qs}`).catch(() => ({ data: [] })),
      apiFetch(`/api/medicines/jan-aushadhi/stores?${qs}`).catch(() => ({ data: [] })),
      apiFetch(`/api/emergency/blood-banks?${qs}`).catch(() => ({ data: [] })),
      apiFetch(`/api/emergency/ambulances?${qs}`).catch(() => ({ data: [] })),
    ]).then(([hRes, lRes, sRes, bbRes, aRes]) => {
      const hospitals = hRes?.data || [];
      const map = {};
      for (const h of hospitals) map[h.hospital_id] = h;
      setHospitalsMap(map);
      setAllMapData({
        hospitals,
        labs: lRes?.data || [],
        stores: sRes?.data || [],
        bloodBanks: bbRes?.data || [],
        ambulances: aRes?.data || [],
      });
    });
  }, [coords.enabled, coords.lat, coords.lng]);

  const showToast = useCallback((msg) => {
    setToast(msg);
    if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    toastTimerRef.current = setTimeout(() => setToast(""), 3200);
  }, []);

  const isRealAuth = Boolean(
    store.auth?.signedIn && (store.auth?.mode === "firebase" || store.auth?.mode === "google")
  );

  const requireRealAuth = useCallback(
    (reason, actionFn) => {
      const currentAuth = storeRef.current.auth;
      const signedInReal = Boolean(
        currentAuth?.signedIn && (currentAuth?.mode === "firebase" || currentAuth?.mode === "google")
      );
      if (signedInReal) {
        actionFn?.();
        return true;
      }
      pendingActionRef.current = actionFn || null;
      setAuthGateReason(reason || "Sign in to continue");
      setAuthModalOpen(true);
      return false;
    },
    []
  );

  const handleAuthComplete = useCallback(() => {
    setAuthGateReason("");
    const fn = pendingActionRef.current;
    pendingActionRef.current = null;
    if (fn) {
      setTimeout(() => fn(), 0);
    }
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

  const saveHospitalPlan = (hospital, specialtyOverride = null) => {
    const current = storeRef.current;
    const member =
      current.members.find((m) => m.id === current.selectedMemberId) || current.members[0];
    if (!member || !hospital) return false;
    if (!current.auth?.privacyConsent) {
      showToast("Grant storage consent in Family & Plans to save plans.");
      return false;
    }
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
    updateMember(member.id, (m) => ({
      ...m,
      plans: [plan, ...(m.plans || [])],
    }));
    showToast(`Added ${hospital.name} to ${member.name.split(" ")[0]}'s care plan.`);
    return true;
  };

  const handleAddHospitalPlan = (hospital, specialtyOverride = null) => {
    return requireRealAuth(
      "Sign in to save hospital visits and manage family expense plans",
      () => saveHospitalPlan(hospital, specialtyOverride)
    );
  };

  const handleAddCostPlan = (planInput) => {
    return requireRealAuth("Sign in to save cost estimates to your expense plan", () => {
      const current = storeRef.current;
      const member =
        current.members.find((m) => m.id === current.selectedMemberId) || current.members[0];
      if (!member) return;
      if (!current.auth?.privacyConsent) {
        showToast("Grant storage consent in Family & Plans to save plans.");
        return;
      }
      const plan = {
        id: makeId("plan"),
        ...planInput,
        status: "planned",
        registeredDate: todayDateString(),
        source: "ml_cost_estimate_demo",
      };
      updateMember(member.id, (m) => ({
        ...m,
        plans: [plan, ...(m.plans || [])],
      }));
      showToast(`Saved "${planInput.treatmentName}" to ${member.name.split(" ")[0]}'s plan.`);
    });
  };

  const runGlobalSearch = useCallback(
    async (rawQuery) => {
      const msg = String(rawQuery || "").trim();
      if (!msg) return;
      if (window.location.hash !== "#app") {
        window.location.hash = "#app";
      }
      setView("app");
      setPopoutState({
        open: true,
        query: msg,
        loading: true,
        result: null,
        error: "",
      });
      try {
        const current = storeRef.current;
        const member =
          current.members.find((m) => m.id === current.selectedMemberId) || current.members[0];
        const signedInReal = Boolean(
          current.auth?.signedIn &&
            (current.auth?.mode === "firebase" || current.auth?.mode === "google")
        );
        const payload = {
          message: msg,
          member_id: signedInReal ? member?.id || null : null,
          member_policies: signedInReal ? (member?.policies || []).map((p) => p.planId) : [],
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
        setPopoutState({
          open: true,
          query: msg,
          loading: false,
          result: res.data,
          error: "",
        });
      } catch (err) {
        setPopoutState({
          open: true,
          query: msg,
          loading: false,
          result: null,
          error: err.message,
        });
      }
    },
    [coords.enabled, coords.lat, coords.lng]
  );

  const openDocumentsGated = useCallback(() => {
    requireRealAuth(
      "Sign in to upload and analyze medical documents, prescriptions, or reports",
      () => {
        setPopoutState((prev) => ({ ...prev, open: false }));
        setActiveTab("ocr");
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
    );
  }, [requireRealAuth]);

  const handleSyncOcrToMember = (memberId, ocrResult, fileName) => {
    if (!store.auth?.privacyConsent) return false;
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
    return true;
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

  const renderAuthModal = (wrapScope = false) => {
    if (!authModalOpen) return null;
    const modal = (
      <AuthModal
        auth={store.auth}
        gateReason={authGateReason}
        onClose={() => {
          setAuthModalOpen(false);
          setAuthGateReason("");
          pendingActionRef.current = null;
        }}
        onFirebaseAuthSuccess={handleFirebaseAuthSuccess}
        onDirectGoogleSuccess={handleDirectGoogleSuccess}
        onAuthComplete={handleAuthComplete}
        onDemoSignIn={({ name, email }) => {
          clearDirectGoogleToken();
          setStore((prev) => ({
            ...prev,
            auth: {
              ...prev.auth,
              signedIn: true,
              mode: "demo",
              provider: null,
              avatarUrl: null,
              emailVerified: false,
              uid: null,
              name,
              email,
            },
          }));
        }}
        onSignOut={handleSignOut}
        onToggleConsent={(val) =>
          setStore((prev) => ({
            ...prev,
            auth: { ...prev.auth, privacyConsent: val },
          }))
        }
      />
    );
    return wrapScope ? (
      <div className="arogyanav-app" style={{ minHeight: 0, position: "relative", zIndex: 10000 }}>
        {modal}
      </div>
    ) : (
      modal
    );
  };

  if (view === "admin") {
    return (
      <div className="arogyanav-app">
        <AdminPage
          onBack={() => {
            window.location.hash = "#app";
            setView("app");
            window.scrollTo({ top: 0 });
          }}
        />
      </div>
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
          members={isRealAuth ? store.members : []}
          selectedMember={isRealAuth ? selectedMember : null}
          onSelectMember={(id) =>
            setStore((prev) => ({ ...prev, selectedMemberId: id }))
          }
          auth={store.auth}
          isRealAuth={isRealAuth}
          onOpenAuth={() => {
            setAuthGateReason("");
            pendingActionRef.current = null;
            setAuthModalOpen(true);
          }}
          onGlobalSearch={runGlobalSearch}
          onGlobalVoice={() => setAutoVoiceTrigger((c) => c + 1)}
        >
          {activeTab === "hospitals" && (
            <HospitalsDiscoveryPage
              coords={coords}
              selectedMember={isRealAuth ? selectedMember : null}
              allMapData={allMapData}
              highlightedHospitalId={highlightedHospitalId}
              onClearHighlight={() => setHighlightedHospitalId(null)}
              onAddHospitalPlan={handleAddHospitalPlan}
              onNavigateTab={setActiveTab}
            />
          )}
          {activeTab === "labs" && (
            <DiagnosticLabsPage coords={coords} allMapData={allMapData} />
          )}
          {activeTab === "plans" && (
            <FamilyPlansPage
              members={store.members}
              selectedMember={selectedMember}
              hospitalsById={hospitalsMap}
              isRealAuth={isRealAuth}
              onRequireSignIn={(reason) => requireRealAuth(reason)}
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
                setStore((prev) => {
                  const nonDemoMembers = prev.members.filter((m) => !isDemoMember(m));
                  return {
                    ...prev,
                    selectedMemberId: newMem.id,
                    members: [...nonDemoMembers, newMem],
                  };
                })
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
              coords={coords}
              selectedMember={isRealAuth ? selectedMember : null}
              onAddCostPlan={handleAddCostPlan}
              onNavigateTab={setActiveTab}
            />
          )}
          {activeTab === "ocr" && (
            <MedicinesOcrPage
              coords={coords}
              selectedMember={isRealAuth ? selectedMember : null}
              isRealAuth={isRealAuth}
              onRequireSignIn={(reason) => requireRealAuth(reason)}
              onSyncOcrToMember={handleSyncOcrToMember}
              onNavigateTab={setActiveTab}
            />
          )}
          {activeTab === "emergency" && (
            <EmergencyPage coords={coords} allMapData={allMapData} />
          )}
        </Layout>

        <FloatingChatbot
          coords={coords}
          selectedMember={isRealAuth ? selectedMember : null}
          onJumpToHospital={handleJumpToHospital}
          onAddHospitalPlan={handleAddHospitalPlan}
          onNavigateTab={setActiveTab}
          onOpenPopout={(state) => setPopoutState({ open: true, ...state })}
          onAttachDocument={openDocumentsGated}
          initialPrompt={initialChatPrompt}
          onConsumeInitialPrompt={() => setInitialChatPrompt("")}
          autoVoiceTrigger={autoVoiceTrigger}
          onConsumeAutoVoice={() => setAutoVoiceTrigger(0)}
        />

        <ResultsPopout
          open={popoutState.open}
          query={popoutState.query}
          result={popoutState.result}
          loading={popoutState.loading}
          error={popoutState.error}
          coords={coords}
          selectedMember={isRealAuth ? selectedMember : null}
          allMapData={allMapData}
          onClose={() => setPopoutState((prev) => ({ ...prev, open: false }))}
          onNewSearch={runGlobalSearch}
          onStartVoice={() => {
            setPopoutState((prev) => ({ ...prev, open: false }));
            setAutoVoiceTrigger((c) => c + 1);
          }}
          onJumpToHospital={handleJumpToHospital}
          onAddHospitalPlan={handleAddHospitalPlan}
          onOpenDocuments={openDocumentsGated}
          onRequireSignIn={(reason) => requireRealAuth(reason)}
          onNavigateTab={setActiveTab}
        />

        {toast && (
          <div className="app-toast" role="status" aria-live="polite">
            {toast}
          </div>
        )}

        {renderAuthModal(false)}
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
          background: "#043b27",
          color: "#f9f8f1",
          padding: "8px 12px",
          borderRadius: 999,
          boxShadow: "0 10px 25px rgba(4,59,39,0.28)",
          fontFamily: "system-ui, sans-serif",
          fontSize: "0.84rem",
        }}
      >
        <span
          style={{
            width: 8,
            height: 8,
            borderRadius: "50%",
            background: healthStatus.ok ? "#dce875" : "#ef4444",
            flexShrink: 0,
          }}
        />
        <span>{healthStatus.label}</span>
        <button
          type="button"
          onClick={openApp}
          style={{
            background: "#dce875",
            color: "#043b27",
            border: "none",
            borderRadius: 999,
            padding: "6px 14px",
            fontWeight: 700,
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
          auth={store.auth}
          onOpenAuth={() => {
            setAuthGateReason("");
            pendingActionRef.current = null;
            setAuthModalOpen(true);
          }}
          onHeroSubmit={(text) => {
            setActiveTab("hospitals");
            runGlobalSearch(text);
          }}
        />
      </div>
      <div className="you-veoutgrown-good-enough-root"><YouVeoutgrownGoodEnough /></div>
      <div className="master-your-money-root"><MasterYourMoney /></div>
      <div className="payables-that-stay-on-track-root"><PayablesThatStayOnTrack /></div>
      <div className="press-recognition-root"><PressRecognition /></div>
      <div className="why-owners-choose-relay-root"><WhyOwnersChooseRelay /></div>
      <div className="footer-and-disclosures-root"><FooterAndDisclosures /></div>
      {renderAuthModal(true)}
    </div>
  );
}
