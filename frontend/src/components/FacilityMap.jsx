import React, { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { buildMapsUrl, humanizeLabel } from "../api/client";

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export default function FacilityMap({
  hospitals = [],
  labs = [],
  coords,
  highlightedHospitalId,
}) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const layerRef = useRef(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const centerLat = coords?.enabled && coords.lat ? Number(coords.lat) : 23.2338;
    const centerLng = coords?.enabled && coords.lng ? Number(coords.lng) : 77.4195;

    const map = L.map(containerRef.current, {
      center: [
        Number.isFinite(centerLat) ? centerLat : 23.2338,
        Number.isFinite(centerLng) ? centerLng : 77.4195,
      ],
      zoom: 12,
      scrollWheelZoom: false,
    });

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(map);

    layerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      layerRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const layer = layerRef.current;
    if (!map || !layer) return;

    layer.clearLayers();
    const bounds = [];

    // User location marker
    if (coords?.enabled && coords.lat !== "" && coords.lng !== "") {
      const uLat = Number(coords.lat);
      const uLng = Number(coords.lng);
      if (Number.isFinite(uLat) && Number.isFinite(uLng)) {
        bounds.push([uLat, uLng]);
        L.circleMarker([uLat, uLng], {
          radius: 8,
          color: "#ffffff",
          weight: 2,
          fillColor: "#0f172a",
          fillOpacity: 1,
        })
          .bindPopup("<strong>Your Selected Location</strong>")
          .addTo(layer);
      }
    }

    // Hospital markers
    for (const h of hospitals) {
      const lat = Number(h.latitude);
      const lng = Number(h.longitude);
      if (!Number.isFinite(lat) || !Number.isFinite(lng)) continue;
      bounds.push([lat, lng]);
      const isHi = highlightedHospitalId === h.hospital_id;
      const mapsUrl = buildMapsUrl(lat, lng);
      const popupHtml = `
        <div style="min-width:180px;font-family:system-ui,sans-serif;font-size:12px;line-height:1.4">
          <div style="font-weight:700;color:#0f172a;margin-bottom:2px">${escapeHtml(h.name)}</div>
          <div style="color:#475569;margin-bottom:4px">${escapeHtml(humanizeLabel(h.category))}${h.distance_km != null ? ` · ${h.distance_km} km` : ""}</div>
          ${h.address ? `<div style="color:#64748b;margin-bottom:4px">${escapeHtml(h.address)}</div>` : ""}
          ${mapsUrl ? `<a href="${escapeHtml(mapsUrl)}" target="_blank" rel="noreferrer" style="color:#0d9488;font-weight:600;text-decoration:none">Open Directions ↗</a>` : ""}
        </div>
      `;
      const marker = L.circleMarker([lat, lng], {
        radius: isHi ? 10 : 7,
        color: "#ffffff",
        weight: 2,
        fillColor: isHi ? "#d97706" : "#0d9488",
        fillOpacity: 0.95,
      })
        .bindPopup(popupHtml)
        .addTo(layer);
      if (isHi) marker.openPopup();
    }

    // Unique Diagnostic Lab markers
    const seenLabs = new Set();
    for (const l of labs) {
      const lid = l.lab_id || l.lab_name;
      if (!lid || seenLabs.has(lid)) continue;
      const lat = Number(l.latitude);
      const lng = Number(l.longitude);
      if (!Number.isFinite(lat) || !Number.isFinite(lng)) continue;
      seenLabs.add(lid);
      bounds.push([lat, lng]);
      const mapsUrl = buildMapsUrl(lat, lng);
      const popupHtml = `
        <div style="min-width:170px;font-family:system-ui,sans-serif;font-size:12px;line-height:1.4">
          <div style="font-weight:700;color:#1e3a8a;margin-bottom:2px">${escapeHtml(l.lab_name || l.name)}</div>
          <div style="color:#475569;margin-bottom:4px">Diagnostic Lab${l.distance_km != null ? ` · ${l.distance_km} km` : ""}</div>
          ${l.lab_address ? `<div style="color:#64748b;margin-bottom:4px">${escapeHtml(l.lab_address)}</div>` : ""}
          ${mapsUrl ? `<a href="${escapeHtml(mapsUrl)}" target="_blank" rel="noreferrer" style="color:#2563eb;font-weight:600;text-decoration:none">Open Directions ↗</a>` : ""}
        </div>
      `;
      L.circleMarker([lat, lng], {
        radius: 6,
        color: "#ffffff",
        weight: 2,
        fillColor: "#2563eb",
        fillOpacity: 0.9,
      })
        .bindPopup(popupHtml)
        .addTo(layer);
    }

    if (bounds.length > 1) {
      map.fitBounds(bounds, { padding: [30, 30], maxZoom: 14 });
    } else if (bounds.length === 1) {
      map.setView(bounds[0], 13);
    }
  }, [hospitals, labs, coords?.enabled, coords?.lat, coords?.lng, highlightedHospitalId]);

  return (
    <section className="card" style={{ marginBottom: 16 }}>
      <div className="card-header">
        <div>
          <h2>Interactive Bhopal Facility Map</h2>
          <p className="muted">
            Demo/curated coordinates for registered hospitals and diagnostic labs. Click any pin for details and external directions.
          </p>
        </div>
        <div className="inline-meta" style={{ marginTop: 0 }}>
          <span className="badge badge-ok">● Hospitals ({hospitals.length})</span>
          <span className="badge badge-info">● Labs</span>
          <span className="badge">● Selected Location</span>
        </div>
      </div>
      <div
        ref={containerRef}
        aria-label="Interactive map of Bhopal hospitals and diagnostic labs"
        style={{
          width: "100%",
          height: 340,
          borderRadius: 12,
          border: "1px solid var(--border)",
          overflow: "hidden",
          zIndex: 1,
        }}
      />
    </section>
  );
}
