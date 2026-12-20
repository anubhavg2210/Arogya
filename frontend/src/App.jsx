import React, { useEffect, useState } from "react";
import { apiFetch } from "./api/client";
import Layout from "./components/Layout";
import AiNavigatorPage from "./components/AiNavigatorPage";
import CostCoveragePage from "./components/CostCoveragePage";
import FacilitiesLabsPage from "./components/FacilitiesLabsPage";
import MedicinesOcrPage from "./components/MedicinesOcrPage";
import EmergencyPage from "./components/EmergencyPage";

import HeroAndNavigation from "./sections/hero-and-navigation/App.jsx";
import "./sections/hero-and-navigation/style.css";
import YouVeoutgrownGoodEnough from "./sections/you-veoutgrown-good-enough/App.jsx";
import "./sections/you-veoutgrown-good-enough/style.css";
import AccountsWithClear from "./sections/accounts-with-clear/App.jsx";
import "./sections/accounts-with-clear/style.css";
import Savings from "./sections/savings/App.jsx";
import "./sections/savings/style.css";
import CardsAndSpendingControls from "./sections/cards-and-spending-controls/App.jsx";
import "./sections/cards-and-spending-controls/style.css";
import ExpenseManagement from "./sections/expense-management/App.jsx";
import "./sections/expense-management/style.css";
import MasterYourMoney from "./sections/master-your-money/App.jsx";
import "./sections/master-your-money/style.css";
import PayablesThatStayOnTrack from "./sections/payables-that-stay-on-track/App.jsx";
import "./sections/payables-that-stay-on-track/style.css";
import PressRecognition from "./sections/press-recognition/App.jsx";
import "./sections/press-recognition/style.css";
import WhyOwnersChooseRelay from "./sections/why-owners-choose-relay/App.jsx";
import "./sections/why-owners-choose-relay/style.css";
import CustomerTestimonials from "./sections/customer-testimonials/App.jsx";
import "./sections/customer-testimonials/style.css";
import FooterAndDisclosures from "./sections/footer-and-disclosures/App.jsx";
import "./sections/footer-and-disclosures/style.css";

export default function App() {
  const [view, setView] = useState(() =>
    window.location.hash === "#app" ? "app" : "landing"
  );
  useEffect(() => {
    const onHash = () => {
      setView(window.location.hash === "#app" ? "app" : "landing");
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  const [activeTab, setActiveTab] = useState("navigator");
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

  if (view === "app") {
    return (
      <div className="arogyanav-app">
        <div
          style={{
            background: "#0f172a",
            color: "#f8fafc",
            padding: "6px 24px",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            fontSize: "0.82rem",
          }}
        >
          <span>ArogyaNav Live Backend Workspace</span>
          <button
            type="button"
            onClick={() => {
              window.location.hash = "";
              setView("landing");
            }}
            style={{
              background: "#1e293b",
              color: "#fff",
              border: "1px solid #334155",
              borderRadius: 6,
              padding: "4px 10px",
              cursor: "pointer",
              fontSize: "0.8rem",
            }}
          >
            Back to Landing Showcase
          </button>
        </div>
        <Layout
          activeTab={activeTab}
          onSelectTab={setActiveTab}
          healthStatus={healthStatus}
          aiHealthStatus={aiHealthStatus}
          coords={coords}
          onCoordsChange={setCoords}
        >
          {activeTab === "navigator" && (
            <AiNavigatorPage coords={coords} onNavigateTab={setActiveTab} />
          )}
          {activeTab === "costs" && <CostCoveragePage />}
          {activeTab === "facilities" && <FacilitiesLabsPage coords={coords} />}
          {activeTab === "medicines" && <MedicinesOcrPage coords={coords} />}
          {activeTab === "emergency" && <EmergencyPage coords={coords} />}
        </Layout>
      </div>
    );
  }

  return (
    <>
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
          }}
        />
        <span>{healthStatus.label}</span>
        <button
          type="button"
          onClick={() => {
            window.location.hash = "#app";
            setView("app");
          }}
          style={{
            background: "#0d9488",
            color: "#fff",
            border: "none",
            borderRadius: 999,
            padding: "6px 14px",
            fontWeight: 600,
            cursor: "pointer",
            fontSize: "0.82rem",
          }}
        >
          Open ArogyaNav App
        </button>
      </div>

      <div className="hero-and-navigation-root"><HeroAndNavigation /></div>
      <div className="you-veoutgrown-good-enough-root"><YouVeoutgrownGoodEnough /></div>
      <div className="accounts-with-clear-root"><AccountsWithClear /></div>
      <div className="savings-root"><Savings /></div>
      <div className="cards-and-spending-controls-root"><CardsAndSpendingControls /></div>
      <div className="expense-management-root"><ExpenseManagement /></div>
      <div className="master-your-money-root"><MasterYourMoney /></div>
      <div className="payables-that-stay-on-track-root"><PayablesThatStayOnTrack /></div>
      <div className="press-recognition-root"><PressRecognition /></div>
      <div className="why-owners-choose-relay-root"><WhyOwnersChooseRelay /></div>
      <div className="customer-testimonials-root"><CustomerTestimonials /></div>
      <div className="footer-and-disclosures-root"><FooterAndDisclosures /></div>
    </>
  );
}
