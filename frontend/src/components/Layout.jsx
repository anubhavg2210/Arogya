import React from "react";

const TABS = [
  { id: "navigator", label: "AI Health Navigator" },
  { id: "costs", label: "Cost & Coverage" },
  { id: "facilities", label: "Hospitals & Labs" },
  { id: "medicines", label: "Medicines & OCR" },
  { id: "emergency", label: "Emergency & Blood" },
];

export default function Layout({
  activeTab,
  onSelectTab,
  healthStatus,
  aiHealthStatus,
  coords,
  onCoordsChange,
  children,
}) {
  const handleUseLocation = () => {
    if (!navigator.geolocation) return;
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        onCoordsChange({
          enabled: true,
          lat: pos.coords.latitude.toFixed(4),
          lng: pos.coords.longitude.toFixed(4),
        });
      },
      () => {
        onCoordsChange({ enabled: true, lat: "23.2338", lng: "77.4195" });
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
          <span className={`pill ${healthStatus.ok ? "ok" : "err"}`}>
            {healthStatus.label}
          </span>
          <span className={`pill ${aiHealthStatus.ok ? "ok" : "err"}`}>
            {aiHealthStatus.label}
          </span>
        </div>
      </header>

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

      <div className="location-bar">
        <span>
          Distance calculations (Haversine straight-line km) are only included when
          coordinates are enabled.
        </span>
        <div className="location-controls">
          <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontWeight: 600 }}>
            <input
              type="checkbox"
              checked={coords.enabled}
              onChange={(e) =>
                onCoordsChange({ ...coords, enabled: e.target.checked })
              }
            />
            Include Location
          </label>
          {coords.enabled && (
            <>
              <input
                type="number"
                step="0.0001"
                value={coords.lat}
                onChange={(e) => onCoordsChange({ ...coords, lat: e.target.value })}
                aria-label="Latitude"
              />
              <input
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
            Use Browser / Bhopal Demo
          </button>
        </div>
      </div>

      <main className="main-content">{children}</main>

      <footer className="app-footer">
        ArogyaNav — Indicative healthcare navigation using synthetic demo &amp; curated public records. Always verify coverage, stock, and clinical advice with providers.
      </footer>
    </div>
  );
}
