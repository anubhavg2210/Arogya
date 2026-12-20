const state = {
  rules: [],
  hospitals: [],
  labs: [],
  testPrices: [],
  treatmentCosts: [],
};

function parseCsv(text) {
  const rows = [];
  let row = [];
  let field = "";
  let inQuotes = false;

  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i];
    const next = text[i + 1];
    if (inQuotes) {
      if (ch === '"' && next === '"') {
        field += '"';
        i += 1;
      } else if (ch === '"') {
        inQuotes = false;
      } else {
        field += ch;
      }
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === ",") {
      row.push(field);
      field = "";
    } else if (ch === "\n") {
      row.push(field.replace(/\r$/, ""));
      rows.push(row);
      row = [];
      field = "";
    } else {
      field += ch;
    }
  }
  if (field.length > 0 || row.length > 0) {
    row.push(field.replace(/\r$/, ""));
    rows.push(row);
  }
  if (!rows.length) return [];
  const headers = rows[0].map((h) => h.trim());
  return rows
    .slice(1)
    .filter((r) => r.some((cell) => cell.trim() !== ""))
    .map((r) => {
      const obj = {};
      headers.forEach((h, idx) => {
        obj[h] = (r[idx] ?? "").trim();
      });
      return obj;
    });
}

function parsePgArray(raw) {
  if (!raw) return [];
  const trimmed = raw.trim().replace(/^\{|\}$/g, "");
  if (!trimmed) return [];
  return trimmed.split(",").map((s) => s.trim().replace(/^"|"$/g, "")).filter(Boolean);
}

function badge(text, cls = "") {
  const span = document.createElement("span");
  span.className = `badge ${cls}`.trim();
  span.textContent = text;
  return span;
}

async function checkHealth() {
  const el = document.getElementById("api-status");
  try {
    const res = await fetch("/health");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const body = await res.json();
    el.textContent = `API Online (${body.data?.repository_backend || "ok"})`;
    el.classList.add("ok");
  } catch (err) {
    el.textContent = "API Offline";
  }

  const aiEl = document.getElementById("ai-status");
  try {
    const res = await fetch("/api/ai/health");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const body = await res.json();
    const r2 = body.data?.cost_model_metrics?.selected_metrics?.total_r2;
    aiEl.textContent = body.data?.cost_model_loaded
      ? `AI Ready (ML R²=${r2 ?? "ok"})`
      : "AI Degraded";
    if (body.data?.cost_model_loaded) aiEl.classList.add("ok");
  } catch (err) {
    aiEl.textContent = "AI Offline";
  }
}

async function loadDatasets() {
  const [rulesRes, hospRes, labsRes, pricesRes, costsRes] = await Promise.all([
    fetch("/data/insurance_rules.json"),
    fetch("/data/hospitals.csv"),
    fetch("/data/diagnostic_labs.csv"),
    fetch("/data/lab_test_prices.csv"),
    fetch("/data/treatment_costs.csv"),
  ]);

  state.rules = await rulesRes.json();
  state.hospitals = parseCsv(await hospRes.text());
  state.labs = parseCsv(await labsRes.text());
  state.testPrices = parseCsv(await pricesRes.text());
  state.treatmentCosts = parseCsv(await costsRes.text());

  populateHospitalSelects();
  renderRulesTable();
  renderTestsTable();
  renderCostsTable();
  renderHospitalsTable();
  runDataValidation();
}

function populateHospitalSelects() {
  for (const id of ["cov-hospital", "cost-hospital"]) {
    const sel = document.getElementById(id);
    for (const h of state.hospitals) {
      const opt = document.createElement("option");
      opt.value = h.hospital_id;
      opt.textContent = `${h.hospital_id} — ${h.name}`;
      sel.appendChild(opt);
    }
  }
}

function renderRulesTable() {
  const tbody = document.querySelector("#rules-table tbody");
  tbody.innerHTML = "";
  document.getElementById("rules-count").textContent = String(state.rules.length);

  for (const r of state.rules) {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><code>${r.plan_id}</code></td>
      <td>${r.provider_type}</td>
      <td>${r.is_insurance ? "Yes" : "No (ID only)"}</td>
      <td>${String(r.covers_opd)}</td>
      <td>${String(r.covers_hospitalization)}</td>
      <td><code>${r.room_rent_limit ?? "null"}</code></td>
      <td>${(r.scheme_aliases || []).join(", ")}</td>
      <td>${(r.covered_categories || []).join(", ") || "—"}</td>
    `;
    tbody.appendChild(tr);
  }
}

function renderTestsTable() {
  const query = document.getElementById("lab-search").value.trim().toLowerCase();
  const cat = document.getElementById("lab-category").value.trim().toLowerCase();
  const labsById = Object.fromEntries(state.labs.map((l) => [l.lab_id, l]));

  const filtered = state.testPrices.filter((t) => {
    if (cat && t.category.toLowerCase() !== cat) return false;
    if (query && !t.test_name.toLowerCase().includes(query)) return false;
    return true;
  });

  document.getElementById("tests-count").textContent = String(filtered.length);
  const tbody = document.querySelector("#tests-table tbody");
  tbody.innerHTML = "";

  for (const t of filtered) {
    const lab = labsById[t.lab_id] || {};
    const lp = Number(t.lab_price_inr);
    const hp = Number(t.avg_hospital_price_inr);
    const savings = hp && lp ? `₹${hp - lp} (${Math.round(((hp - lp) / hp) * 100)}%)` : "—";

    let fastingHtml = `<span class="badge warn">Confirm with lab</span>`;
    if (t.fasting_required === "true") fastingHtml = `<span class="badge">Yes</span>`;
    else if (t.fasting_required === "false") fastingHtml = `<span class="badge ok">No</span>`;

    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><code>${t.test_id}</code></td>
      <td>${lab.name || t.lab_id}</td>
      <td><code>${lab.lab_type || "?"}</code></td>
      <td>${t.test_name}</td>
      <td><code>${t.category}</code></td>
      <td>₹${t.lab_price_inr}</td>
      <td>₹${t.avg_hospital_price_inr}</td>
      <td>${savings}</td>
      <td>${fastingHtml}</td>
    `;
    tbody.appendChild(tr);
  }
}

function renderCostsTable() {
  document.getElementById("costs-count").textContent = String(state.treatmentCosts.length);
  const tbody = document.querySelector("#costs-table tbody");
  tbody.innerHTML = "";
  for (const c of state.treatmentCosts) {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><code>${c.cost_id}</code></td>
      <td>${c.hospital_id || "<em>benchmark</em>"}</td>
      <td><code>${c.hospital_category}</code></td>
      <td>${c.specialty}</td>
      <td>${c.treatment_name}</td>
      <td><code>${c.treatment_type}</code></td>
      <td><code>${c.room_category}</code></td>
      <td>₹${Number(c.cost_min_inr).toLocaleString()} – ₹${Number(c.cost_expected_inr).toLocaleString()} – ₹${Number(c.cost_max_inr).toLocaleString()}</td>
    `;
    tbody.appendChild(tr);
  }
}

function renderHospitalsTable() {
  const tbody = document.querySelector("#hospitals-table tbody");
  tbody.innerHTML = "";
  for (const h of state.hospitals) {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><code>${h.hospital_id}</code></td>
      <td>${h.name}</td>
      <td><code>${h.category}</code></td>
      <td>${parsePgArray(h.cashless_schemes).join(", ")}</td>
    `;
    tbody.appendChild(tr);
  }
}

function runDataValidation() {
  const checks = [];
  const labIds = new Set(state.labs.map((l) => l.lab_id));
  const hospMap = Object.fromEntries(state.hospitals.map((h) => [h.hospital_id, h]));

  const brokenLabFks = state.testPrices.filter((t) => !labIds.has(t.lab_id));
  checks.push({
    ok: brokenLabFks.length === 0,
    label: `lab_test_prices FK check (${state.testPrices.length} rows -> ${state.labs.length} labs): ${brokenLabFks.length} broken`,
  });

  const imagingCats = new Set(state.testPrices.map((t) => t.category));
  const hasImaging = ["xray", "ultrasound", "mri", "ct_scan"].every((c) => imagingCats.has(c));
  checks.push({
    ok: hasImaging,
    label: `Imaging categories present (xray, ultrasound, mri, ct_scan): ${hasImaging ? "Yes" : "Missing"}`,
  });

  const aliases = new Set(state.rules.flatMap((r) => (r.scheme_aliases || []).map((a) => a.toLowerCase())));
  const unmatchedSchemes = [];
  for (const h of state.hospitals) {
    for (const s of parsePgArray(h.cashless_schemes)) {
      if (!aliases.has(s.toLowerCase())) unmatchedSchemes.push(`${h.hospital_id}:${s}`);
    }
  }
  checks.push({
    ok: unmatchedSchemes.length === 0,
    label: `Hospital cashless_schemes matched in insurance_rules.json: ${unmatchedSchemes.length === 0 ? "100%" : unmatchedSchemes.join(", ")}`,
  });

  const badRanges = state.treatmentCosts.filter(
    (c) => Number(c.cost_min_inr) > Number(c.cost_expected_inr) || Number(c.cost_expected_inr) > Number(c.cost_max_inr)
  );
  const badHospFks = state.treatmentCosts.filter((c) => c.hospital_id && !hospMap[c.hospital_id]);
  checks.push({
    ok: badRanges.length === 0 && badHospFks.length === 0,
    label: `treatment_costs (${state.treatmentCosts.length} rows): ${badRanges.length} range errors, ${badHospFks.length} broken hospital FKs`,
  });

  const specs = new Set(state.treatmentCosts.map((c) => c.specialty));
  const hasNewSpecs = ["Dermatology", "ENT", "Psychiatry", "Urology"].every((s) => specs.has(s));
  checks.push({
    ok: hasNewSpecs,
    label: `Dermatology, ENT, Psychiatry, Urology in treatment_costs.csv: ${hasNewSpecs ? "Yes" : "Missing"}`,
  });

  const bar = document.getElementById("validation-results");
  const list = document.getElementById("validation-details");
  bar.innerHTML = "";
  list.innerHTML = "";
  const passed = checks.filter((c) => c.ok).length;
  bar.appendChild(badge(`${passed}/${checks.length} checks passed`, passed === checks.length ? "ok" : "err"));

  for (const c of checks) {
    const li = document.createElement("li");
    li.appendChild(badge(c.ok ? "PASS" : "FAIL", c.ok ? "ok" : "err"));
    li.append(` ${c.label}`);
    list.appendChild(li);
  }
}

document.querySelectorAll("nav.tabs button").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("nav.tabs button").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
  });
});

document.getElementById("lab-search").addEventListener("input", renderTestsTable);
document.getElementById("lab-category").addEventListener("change", renderTestsTable);

document.getElementById("lab-api-btn").addEventListener("click", async () => {
  const params = new URLSearchParams();
  const q = document.getElementById("lab-search").value.trim();
  const cat = document.getElementById("lab-category").value.trim();
  if (q) params.set("test_name", q);
  if (cat) params.set("category", cat);
  const pre = document.getElementById("lab-api-json");
  pre.style.display = "block";
  pre.textContent = "Loading…";
  const res = await fetch(`/api/labs/nearby?${params.toString()}`);
  pre.textContent = JSON.stringify(await res.json(), null, 2);
});

document.getElementById("coverage-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    plan_id: document.getElementById("cov-plan").value,
    treatment_type: document.getElementById("cov-type").value,
  };
  const cat = document.getElementById("cov-category").value.trim();
  const name = document.getElementById("cov-name").value.trim();
  const hosp = document.getElementById("cov-hospital").value;
  const room = document.getElementById("cov-room").value;
  if (cat) payload.treatment_category = cat;
  if (name) payload.treatment_name = name;
  if (hosp) payload.hospital_id = hosp;
  if (room) payload.requested_room_category = room;

  const res = await fetch("/api/coverage/check", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const body = await res.json();
  const sum = document.getElementById("cov-summary");
  if (body.data) {
    const statusCls = body.data.coverage_status === "likely_covered" ? "ok" : body.data.coverage_status === "likely_not_covered" ? "err" : "warn";
    sum.innerHTML = "";
    sum.appendChild(badge(body.data.coverage_status, statusCls));
    sum.append(` ${body.data.reason}`);
  } else {
    sum.textContent = body.error?.message || "Error";
  }
  document.getElementById("cov-json").textContent = JSON.stringify(body, null, 2);
});

document.getElementById("cost-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    treatment_name: document.getElementById("cost-name").value.trim(),
    include_addons: document.getElementById("cost-addons").checked,
  };
  const ttype = document.getElementById("cost-type").value;
  const spec = document.getElementById("cost-specialty").value.trim();
  const hosp = document.getElementById("cost-hospital").value;
  const hcat = document.getElementById("cost-hcat").value;
  const room = document.getElementById("cost-room").value;
  if (ttype) payload.treatment_type = ttype;
  if (spec) payload.specialty = spec;
  if (hosp) payload.hospital_id = hosp;
  if (hcat) payload.hospital_category = hcat;
  if (room) payload.room_category = room;

  const res = await fetch("/api/cost/estimate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const body = await res.json();
  const sum = document.getElementById("cost-summary");
  if (body.data?.estimate_status === "estimate_available") {
    sum.innerHTML = "";
    sum.appendChild(badge("estimate_available", "ok"));
    sum.append(` ₹${body.data.low_inr} – ₹${body.data.expected_inr} – ₹${body.data.high_inr}`);
  } else {
    sum.innerHTML = "";
    sum.appendChild(badge(body.data?.estimate_status || "error", "warn"));
    sum.append(` ${body.data?.message || body.error?.message || ""}`);
  }
  document.getElementById("cost-json").textContent = JSON.stringify(body, null, 2);
});

document.getElementById("symptom-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const message = document.getElementById("sym-msg").value.trim();
  const res = await fetch("/api/ai/symptoms/route", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message }),
  });
  document.getElementById("sym-json").textContent = JSON.stringify(await res.json(), null, 2);
});

document.getElementById("ml-cost-btn").addEventListener("click", async () => {
  const payload = {
    city_tier: "tier_2",
    hospital_category: document.getElementById("cost-hcat").value || "private",
    specialty: document.getElementById("cost-specialty").value.trim() || "General Medicine",
    treatment_type: document.getElementById("cost-type").value || "consultation",
    room_category: document.getElementById("cost-room").value || "opd",
    include_addons: document.getElementById("cost-addons").checked,
  };
  const res = await fetch("/api/ai/cost/predict", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const body = await res.json();
  const sum = document.getElementById("cost-summary");
  if (body.data) {
    sum.innerHTML = "";
    sum.appendChild(badge("ML Predicted", "ok"));
    sum.append(` ₹${body.data.low_inr} – ₹${body.data.expected_inr} – ₹${body.data.high_inr}`);
  } else {
    sum.textContent = body.error?.message || "ML prediction error";
  }
  document.getElementById("cost-json").textContent = JSON.stringify(body, null, 2);
});

document.getElementById("chat-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    message: document.getElementById("chat-msg").value.trim(),
    lat: Number(document.getElementById("chat-lat").value) || null,
    lng: Number(document.getElementById("chat-lng").value) || null,
  };
  const pre = document.getElementById("chat-json");
  pre.textContent = "Thinking…";
  const res = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  pre.textContent = JSON.stringify(await res.json(), null, 2);
});

document.getElementById("ocr-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fileInput = document.getElementById("ocr-file");
  const pre = document.getElementById("ocr-json");
  if (!fileInput.files.length) {
    pre.textContent = "Please choose an image file first (e.g. from data/demo_docs/).";
    return;
  }
  const fd = new FormData();
  fd.append("record_type", document.getElementById("ocr-type").value);
  fd.append("lat", "23.2338");
  fd.append("lng", "77.4195");
  fd.append("file", fileInput.files[0]);
  pre.textContent = "Running OCR & analysis…";
  const res = await fetch("/api/ai/records/analyze", { method: "POST", body: fd });
  pre.textContent = JSON.stringify(await res.json(), null, 2);
});

document.getElementById("med-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = encodeURIComponent(document.getElementById("med-query").value.trim());
  const res = await fetch(`/api/medicines/search?q=${q}`);
  document.getElementById("med-json").textContent = JSON.stringify(await res.json(), null, 2);
});

document.getElementById("stores-btn").addEventListener("click", async () => {
  const res = await fetch("/api/medicines/jan-aushadhi/stores?lat=23.2338&lng=77.4195");
  document.getElementById("med-json").textContent = JSON.stringify(await res.json(), null, 2);
});

document.getElementById("hosp-btn").addEventListener("click", async () => {
  const spec = encodeURIComponent(document.getElementById("hosp-spec").value.trim());
  const url = spec ? `/api/hospitals?specialty=${spec}&lat=23.2338&lng=77.4195` : "/api/hospitals?lat=23.2338&lng=77.4195";
  const res = await fetch(url);
  document.getElementById("hosp-json").textContent = JSON.stringify(await res.json(), null, 2);
});

document.getElementById("emerg-btn").addEventListener("click", async () => {
  const [ambRes, bbRes] = await Promise.all([
    fetch("/api/emergency/ambulances?lat=23.2338&lng=77.4195"),
    fetch("/api/emergency/blood-banks?lat=23.2338&lng=77.4195"),
  ]);
  const payload = {
    ambulances: await ambRes.json(),
    blood_banks: await bbRes.json(),
  };
  document.getElementById("hosp-json").textContent = JSON.stringify(payload, null, 2);
});

checkHealth();
loadDatasets();
