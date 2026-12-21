import React, { useState } from "react";

const TABS = [
  { id: "hospitals", label: "1. Hospitals & Labs" },
  { id: "plans", label: "2. Family & Plans" },
  { id: "costs", label: "3. Cost & Coverage" },
  { id: "ocr", label: "4. Upload & Meds" },
  { id: "emergency", label: "5. Emergency" },
];

export default function Layout({
  activeTab,
  onSelectTab,
  healthStatus,
  aiHealthStatus,
  coords,
  onCoordsChange,
  members,
  selectedMember,
  onSelectMember,
  auth,
  isRealAuth,
  onOpenAuth,
  onGlobalSearch,
  onGlobalVoice,
  children,
}) {
  const [locMsg, setLocMsg] = useState("");
  const [searchText, setSearchText] = useState("");

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    const trimmed = searchText.trim();
    if (!trimmed) {
      onGlobalVoice?.();
      return;
    }
    onGlobalSearch?.(trimmed);
  };

  const handleUseLocation = () => {
    setLocMsg("");
    if (!navigator.geolocation) {
      onCoordsChange({ enabled: true, lat: "23.2338", lng: "77.4195" });
      setLocMsg("Using Bhopal demo coordinates.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        onCoordsChange({
          enabled: true,
          lat: pos.coords.latitude.toFixed(4),
          lng: pos.coords.longitude.toFixed(4),
        });
        setLocMsg("GPS updated.");
      },
      () => {
        onCoordsChange({ enabled: true, lat: "23.2338", lng: "77.4195" });
        setLocMsg("Using Bhopal demo coordinates.");
      }
    );
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">AN</div>
          <div>
            <h1>ArogyaNav</h1>
            <p>Healthcare Cost, Coverage, Diagnostics &amp; Care Navigator</p>
          </div>
        </div>
        <div className="topbar-right">
          {Array.isArray(members) && members.length > 0 && selectedMember && (
            <label className="member-switcher" htmlFor="topbar-member-select">
              <span className="muted" style={{ fontSize: "0.75rem", fontWeight: 700 }}>
                Profile:
              </span>
              <select
                id="topbar-member-select"
                name="active_member"
                value={selectedMember.id}
                onChange={(e) => onSelectMember(e.target.value)}
              >
                {members.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name} ({m.relation})
                  </option>
                ))}
              </select>
            </label>
          )}
          <span className={`pill ${healthStatus.ok ? "ok" : "err"}`}>
            {healthStatus.label}
          </span>
          <span className={`pill ${aiHealthStatus.ok ? "ok" : "err"}`}>
            {aiHealthStatus.label}
          </span>
          <button
            type="button"
            className={`btn btn-sm ${isRealAuth ? "btn-secondary" : "btn-lime"}`}
            onClick={onOpenAuth}
          >
            {isRealAuth ? (
              <>
                {auth.avatarUrl ? (
                  <img
                    src={auth.avatarUrl}
                    alt=""
                    className="topbar-avatar"
                    referrerPolicy="no-referrer"
                  />
                ) : null}
                <span>
                  {(auth.name || "Account").split(" ")[0]} (
                  {auth.mode === "google" || auth.provider === "google.com"
                    ? "Google"
                    : "JWT"}
                  )
                </span>
              </>
            ) : (
              "Sign In"
            )}
          </button>
        </div>
      </header>

      <div className="nav-wrap">
        <nav className="nav-bar" aria-label="Primary navigation">
          {TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              className={`nav-btn ${activeTab === tab.id ? "active" : ""}`}
              onClick={() => onSelectTab(tab.id)}
            >
              {tab.label}
            </button>
          ))}
        </nav>
        <div className="nav-fade" aria-hidden="true" />
      </div>

      <div className="location-bar">
        <span>
          Straight-line distance (km) is shown only when location is enabled.
          {locMsg ? ` ${locMsg}` : ""}
        </span>
        <div className="location-controls">
          <label className="loc-toggle" htmlFor="loc-enabled">
            <input
              id="loc-enabled"
              name="loc_enabled"
              type="checkbox"
              checked={coords.enabled}
              onChange={(e) =>
                onCoordsChange({ ...coords, enabled: e.target.checked })
              }
            />
            <span>Include Location</span>
          </label>
          {coords.enabled && (
            <>
              <input
                id="loc-lat"
                name="lat"
                type="number"
                step="0.0001"
                value={coords.lat}
                onChange={(e) => onCoordsChange({ ...coords, lat: e.target.value })}
                aria-label="Latitude"
              />
              <input
                id="loc-lng"
                name="lng"
                type="number"
                step="0.0001"
                value={coords.lng}
                onChange={(e) => onCoordsChange({ ...coords, lng: e.target.value })}
                aria-label="Longitude"
              />
            </>
          )}
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={handleUseLocation}
          >
            Use My GPS
          </button>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => {
              onCoordsChange({ enabled: true, lat: "23.2338", lng: "77.4195" });
              setLocMsg("Using Bhopal demo location (23.2338, 77.4195).");
            }}
          >
            Use Bhopal Demo Location
          </button>
        </div>
      </div>

      <div className="global-search-bar">
        <form className="global-search-form" onSubmit={handleSearchSubmit}>
          <div className="global-search-wrap">
            <input
              id="global-health-search"
              name="global_health_search"
              type="text"
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              placeholder="Describe your health problem, hospital, cost, or speak via mic (EN / हिंदी / Hinglish)..."
              aria-label="Global health search"
            />
            <button
              type="button"
              className="global-mic-btn"
              onClick={() => onGlobalVoice?.()}
              title="Open Wispr-Flow Voice Assistant"
              aria-label="Speak your health query"
            >
              <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="#043b27" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
                <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
                <line x1="12" x2="12" y1="19" y2="22" />
              </svg>
            </button>
          </div>
          <button type="submit" className="btn btn-lime">
            {searchText.trim() ? "Search" : "Voice AI"}
          </button>
        </form>
      </div>

      <main className="main-content">{children}</main>

      <footer className="app-footer">
        ArogyaNav — Indicative healthcare navigation using synthetic demo &amp; curated public records. Always verify coverage, stock, and clinical advice with providers.
      </footer>
    </div>
  );
}
