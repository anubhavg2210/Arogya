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
  return trimmed
    .split(",")
    .map((s) => s.trim().replace(/^"|"$/g, ""))
    .filter(Boolean);
}

function badge(text, cls = "") {
  const span = document.createElement("span");
  span.className = `badge ${cls}`.trim();
  span.textContent = text;
  return span;
}

function createCell(content, { code = false } = {}) {
  const td = document.createElement("td");
  if (content instanceof Node) {
    td.appendChild(content);
  } else if (code) {
    const codeEl = document.createElement("code");
    codeEl.textContent = String(content ?? "");
    td.appendChild(codeEl);
  } else {
    td.textContent = String(content ?? "");
  }
  return td;
}

function setSummary(targetEl, label, cls, message = "") {
  const nodes = [badge(label, cls)];
  if (message) {
    nodes.push(document.createTextNode(` ${message}`));
  }
  targetEl.replaceChildren(...nodes);
}

function setStatusPill(el, text, stateCls = "", title = "") {
  el.textContent = text;
  el.classList.remove("ok", "err");
  if (stateCls) el.classList.add(stateCls);
  el.title = title;
}

function extractErrorMessage(data, rawText, res) {
  if (data && typeof data === "object") {
    if (typeof data.error?.message === "string" && data.error.message.trim()) {
      return data.error.message.trim();
    }
    if (typeof data.detail === "string" && data.detail.trim()) {
      return data.detail.trim();
    }
    if (Array.isArray(data.detail) && data.detail.length > 0) {
      return data.detail
        .map((d) => (typeof d?.msg === "string" ? d.msg : JSON.stringify(d)))
        .join("; ");
    }
    if (typeof data.message === "string" && data.message.trim()) {
      return data.message.trim();
    }
  }
  const trimmed = (rawText || "").replace(/\s+/g, " ").trim();
  if (trimmed) {
    return trimmed.length > 180 ? `${trimmed.slice(0, 180)}…` : trimmed;
  }
  return `HTTP ${res.status}${res.statusText ? ` ${res.statusText}` : ""}`;
}

async function fetchJson(url, options = {}) {
  let res;
  try {
    res = await fetch(url, options);
  } catch (err) {
    const netErr = new Error(`Network error reaching ${url}: ${err?.message || "backend offline"}`);
    netErr.cause = err;
    throw netErr;
  }

  if (res.status === 204) return null;

  let rawText = "";
  try {
    rawText = await res.text();
  } catch (err) {
    const readErr = new Error(`Failed reading response from ${url}: ${err?.message || err}`);
    readErr.status = res.status;
    readErr.cause = err;
    throw readErr;
  }

  let data = null;
  let isJson = false;
  if (rawText.trim()) {
    try {
      data = JSON.parse(rawText);
      isJson = true;
    } catch {
      data = null;
    }
  }

  if (!res.ok) {
    const msg = extractErrorMessage(data, rawText, res);
    const httpErr = new Error(`HTTP ${res.status}: ${msg}`);
    httpErr.status = res.status;
    if (isJson) httpErr.body = data;
    throw httpErr;
  }

  if (!isJson) {
    throw new Error(`Expected JSON from ${url}, received non-JSON response (${res.status}).`);
  }

  return data;
}

async function fetchText(url) {
  let res;
  try {
    res = await fetch(url);
  } catch (err) {
    const netErr = new Error(`Network error reaching ${url}: ${err?.message || "backend offline"}`);
    netErr.cause = err;
    throw netErr;
  }
  const text = await res.text();
  if (!res.ok) {
    const msg = extractErrorMessage(null, text, res);
    throw new Error(`HTTP ${res.status} loading ${url}: ${msg}`);
  }
  return text;
}

function formatErrorForPre(err) {
  if (err?.body !== undefined) {
    return JSON.stringify(err.body, null, 2);
  }
  return `Error: ${err?.message || String(err)}`;
}

async function checkHealth() {
  const el = document.getElementById("api-status");
  try {
    const body = await fetchJson("/health");
    setStatusPill(el, `API Online (${body.data?.repository_backend || "ok"})`, "ok");
  } catch (err) {
    setStatusPill(el, "API Offline", "err", err.message);
  }

  const aiEl = document.getElementById("ai-status");
  try {
    const body = await fetchJson("/api/ai/health");
    const r2 = body.data?.cost_model_metrics?.selected_metrics?.total_r2;
    if (body.data?.cost_model_loaded) {
      setStatusPill(aiEl, `AI Ready (ML R²=${r2 ?? "ok"})`, "ok");
    } else {
      setStatusPill(aiEl, "AI Degraded");
    }
  } catch (err) {
    setStatusPill(aiEl, "AI Offline", "err", err.message);
  }
}

async function loadDatasets() {
  try {
    const [rulesData, hospText, labsText, pricesText, costsText] = await Promise.all([
      fetchJson("/data/insurance_rules.json"),
      fetchText("/data/hospitals.csv"),
      fetchText("/data/diagnostic_labs.csv"),
      fetchText("/data/lab_test_prices.csv"),
      fetchText("/data/treatment_costs.csv"),
    ]);

    state.rules = Array.isArray(rulesData) ? rulesData : [];
    state.hospitals = parseCsv(hospText);
    state.labs = parseCsv(labsText);
    state.testPrices = parseCsv(pricesText);
    state.treatmentCosts = parseCsv(costsText);

    populateHospitalSelects();
    renderRulesTable();
    renderTestsTable();
    renderCostsTable();
    renderHospitalsTable();
    runDataValidation();
  } catch (err) {
    const bar = document.getElementById("validation-results");
    const list = document.getElementById("validation-details");
    bar.replaceChildren(badge("Dataset load failed", "err"));
    const li = document.createElement("li");
    li.appendChild(badge("FAIL", "err"));
    li.appendChild(document.createTextNode(` ${err.message}`));
    list.replaceChildren(li);
  }
}

function populateHospitalSelects() {
  for (const id of ["cov-hospital", "cost-hospital"]) {
    const sel = document.getElementById(id);
    while (sel.options.length > 1) sel.remove(1);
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
  tbody.replaceChildren();
  document.getElementById("rules-count").textContent = String(state.rules.length);

  for (const r of state.rules) {
    const tr = document.createElement("tr");
    tr.append(
      createCell(r.plan_id, { code: true }),
      createCell(r.provider_type),
      createCell(r.is_insurance ? "Yes" : "No (ID only)"),
      createCell(String(r.covers_opd)),
      createCell(String(r.covers_hospitalization)),
      createCell(r.room_rent_limit ?? "null", { code: true }),
      createCell((r.scheme_aliases || []).join(", ")),
      createCell((r.covered_categories || []).join(", ") || "—")
    );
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
  tbody.replaceChildren();

  for (const t of filtered) {
    const lab = labsById[t.lab_id] || {};
    const lp = Number(t.lab_price_inr);
    const hp = Number(t.avg_hospital_price_inr);
    const savings =
      Number.isFinite(hp) && Number.isFinite(lp) && hp > 0 && lp > 0
        ? `₹${hp - lp} (${Math.round(((hp - lp) / hp) * 100)}%)`
        : "—";

    let fastingBadge = badge("Confirm with lab", "warn");
    if (t.fasting_required === "true") fastingBadge = badge("Yes");
    else if (t.fasting_required === "false") fastingBadge = badge("No", "ok");

    const tr = document.createElement("tr");
    tr.append(
      createCell(t.test_id, { code: true }),
      createCell(lab.name || t.lab_id),
      createCell(lab.lab_type || "?", { code: true }),
      createCell(t.test_name),
      createCell(t.category, { code: true }),
      createCell(`₹${t.lab_price_inr}`),
      createCell(`₹${t.avg_hospital_price_inr}`),
      createCell(savings),
      createCell(fastingBadge)
    );
    tbody.appendChild(tr);
  }
}

function renderCostsTable() {
  document.getElementById("costs-count").textContent = String(state.treatmentCosts.length);
  const tbody = document.querySelector("#costs-table tbody");
  tbody.replaceChildren();

  for (const c of state.treatmentCosts) {
    let hospCell;
    if (c.hospital_id) {
      hospCell = createCell(c.hospital_id);
    } else {
      const em = document.createElement("em");
      em.textContent = "benchmark";
      hospCell = createCell(em);
    }

    const tr = document.createElement("tr");
    tr.append(
      createCell(c.cost_id, { code: true }),
      hospCell,
      createCell(c.hospital_category, { code: true }),
      createCell(c.specialty),
      createCell(c.treatment_name),
      createCell(c.treatment_type, { code: true }),
      createCell(c.room_category, { code: true }),
      createCell(
        `₹${Number(c.cost_min_inr).toLocaleString()} – ₹${Number(c.cost_expected_inr).toLocaleString()} – ₹${Number(c.cost_max_inr).toLocaleString()}`
      )
    );
    tbody.appendChild(tr);
  }
}

function renderHospitalsTable() {
  const tbody = document.querySelector("#hospitals-table tbody");
  tbody.replaceChildren();

  for (const h of state.hospitals) {
    const tr = document.createElement("tr");
    tr.append(
      createCell(h.hospital_id, { code: true }),
      createCell(h.name),
      createCell(h.category, { code: true }),
      createCell(parsePgArray(h.cashless_schemes).join(", "))
    );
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

  const aliases = new Set(
    state.rules.flatMap((r) => (r.scheme_aliases || []).map((a) => a.toLowerCase()))
  );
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
    (c) =>
      Number(c.cost_min_inr) > Number(c.cost_expected_inr) ||
      Number(c.cost_expected_inr) > Number(c.cost_max_inr)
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
  bar.replaceChildren();
  list.replaceChildren();
  const passed = checks.filter((c) => c.ok).length;
  bar.appendChild(badge(`${passed}/${checks.length} checks passed`, passed === checks.length ? "ok" : "err"));

  for (const c of checks) {
    const li = document.createElement("li");
    li.appendChild(badge(c.ok ? "PASS" : "FAIL", c.ok ? "ok" : "err"));
    li.appendChild(document.createTextNode(` ${c.label}`));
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
  try {
    const body = await fetchJson(`/api/labs/nearby?${params.toString()}`);
    pre.textContent = JSON.stringify(body, null, 2);
  } catch (err) {
    pre.textContent = formatErrorForPre(err);
  }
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

  const sum = document.getElementById("cov-summary");
  const pre = document.getElementById("cov-json");
  sum.textContent = "Checking coverage…";
  try {
    const body = await fetchJson("/api/coverage/check", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (body.data) {
      const statusCls =
        body.data.coverage_status === "likely_covered"
          ? "ok"
          : body.data.coverage_status === "likely_not_covered"
            ? "err"
            : "warn";
      setSummary(sum, body.data.coverage_status, statusCls, body.data.reason);
    } else {
      setSummary(sum, "error", "err", body.error?.message || "Unexpected response");
    }
    pre.textContent = JSON.stringify(body, null, 2);
  } catch (err) {
    setSummary(sum, "error", "err", err.message);
    pre.textContent = formatErrorForPre(err);
  }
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

  const sum = document.getElementById("cost-summary");
  const pre = document.getElementById("cost-json");
  sum.textContent = "Estimating cost…";
  try {
    const body = await fetchJson("/api/cost/estimate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (body.data?.estimate_status === "estimate_available") {
      setSummary(
        sum,
        "estimate_available",
        "ok",
        `₹${body.data.low_inr} – ₹${body.data.expected_inr} – ₹${body.data.high_inr}`
      );
    } else {
      setSummary(
        sum,
        body.data?.estimate_status || "error",
        "warn",
        body.data?.message || body.error?.message || ""
      );
    }
    pre.textContent = JSON.stringify(body, null, 2);
  } catch (err) {
    setSummary(sum, "error", "err", err.message);
    pre.textContent = formatErrorForPre(err);
  }
});

document.getElementById("symptom-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const message = document.getElementById("sym-msg").value.trim();
  const pre = document.getElementById("sym-json");
  pre.textContent = "Routing symptom…";
  try {
    const body = await fetchJson("/api/ai/symptoms/route", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message }),
    });
    pre.textContent = JSON.stringify(body, null, 2);
  } catch (err) {
    pre.textContent = formatErrorForPre(err);
  }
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
  const sum = document.getElementById("cost-summary");
  const pre = document.getElementById("cost-json");
  sum.textContent = "Predicting cost with ML…";
  try {
    const body = await fetchJson("/api/ai/cost/predict", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (body.data) {
      setSummary(
        sum,
        "ML Predicted",
        "ok",
        `₹${body.data.low_inr} – ₹${body.data.expected_inr} – ₹${body.data.high_inr}`
      );
    } else {
      setSummary(sum, "error", "err", body.error?.message || "ML prediction error");
    }
    pre.textContent = JSON.stringify(body, null, 2);
  } catch (err) {
    setSummary(sum, "error", "err", err.message);
    pre.textContent = formatErrorForPre(err);
  }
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
  try {
    const body = await fetchJson("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    pre.textContent = JSON.stringify(body, null, 2);
  } catch (err) {
    pre.textContent = formatErrorForPre(err);
  }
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
  try {
    const body = await fetchJson("/api/ai/records/analyze", { method: "POST", body: fd });
    pre.textContent = JSON.stringify(body, null, 2);
  } catch (err) {
    pre.textContent = formatErrorForPre(err);
  }
});

document.getElementById("med-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = encodeURIComponent(document.getElementById("med-query").value.trim());
  const pre = document.getElementById("med-json");
  pre.textContent = "Searching medicines…";
  try {
    const body = await fetchJson(`/api/medicines/search?q=${q}`);
    pre.textContent = JSON.stringify(body, null, 2);
  } catch (err) {
    pre.textContent = formatErrorForPre(err);
  }
});

document.getElementById("stores-btn").addEventListener("click", async () => {
  const pre = document.getElementById("med-json");
  pre.textContent = "Loading nearby stores…";
  try {
    const body = await fetchJson("/api/medicines/jan-aushadhi/stores?lat=23.2338&lng=77.4195");
    pre.textContent = JSON.stringify(body, null, 2);
  } catch (err) {
    pre.textContent = formatErrorForPre(err);
  }
});

document.getElementById("hosp-btn").addEventListener("click", async () => {
  const spec = encodeURIComponent(document.getElementById("hosp-spec").value.trim());
  const url = spec
    ? `/api/hospitals?specialty=${spec}&lat=23.2338&lng=77.4195`
    : "/api/hospitals?lat=23.2338&lng=77.4195";
  const pre = document.getElementById("hosp-json");
  pre.textContent = "Loading hospitals…";
  try {
    const body = await fetchJson(url);
    pre.textContent = JSON.stringify(body, null, 2);
  } catch (err) {
    pre.textContent = formatErrorForPre(err);
  }
});

document.getElementById("emerg-btn").addEventListener("click", async () => {
  const pre = document.getElementById("hosp-json");
  pre.textContent = "Loading emergency services…";
  const [ambResult, bbResult] = await Promise.allSettled([
    fetchJson("/api/emergency/ambulances?lat=23.2338&lng=77.4195"),
    fetchJson("/api/emergency/blood-banks?lat=23.2338&lng=77.4195"),
  ]);
  const payload = {
    ambulances:
      ambResult.status === "fulfilled"
        ? ambResult.value
        : ambResult.reason?.body ?? { error: ambResult.reason?.message || String(ambResult.reason) },
    blood_banks:
      bbResult.status === "fulfilled"
        ? bbResult.value
        : bbResult.reason?.body ?? { error: bbResult.reason?.message || String(bbResult.reason) },
  };
  pre.textContent = JSON.stringify(payload, null, 2);
});

checkHealth();
loadDatasets();
