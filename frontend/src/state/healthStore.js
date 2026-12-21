/**
 * Client-side demo state store for ArogyaNav (Family Members, Health Cards/Policies,
 * Active Plans, Scanned Records, Medications, Reminders, and Auth session).
 *
 * Persists in localStorage under "arogyanav_state_v1". Clearly labeled synthetic demo
 * profiles when Google OAuth (GOOGLE_CLIENT_ID) is not configured.
 */

const STORAGE_KEY = "arogyanav_state_v1";
const DEMO_MEMBER_IDS = new Set(["mem_ramesh", "mem_meera"]);

export function isDemoMember(member) {
  return Boolean(member && (member.isDemo === true || DEMO_MEMBER_IDS.has(member.id)));
}

export const AVAILABLE_POLICIES = [
  { id: "pmjay_demo", label: "Ayushman Bharat (PM-JAY)", isInsurance: true },
  { id: "cghs_demo", label: "CGHS", isInsurance: true },
  { id: "lic_health_demo", label: "LIC Health Plan", isInsurance: true },
  { id: "private_floater_demo", label: "Policybazaar / Private Floater", isInsurance: true },
  { id: "bhel_demo", label: "BHEL Employee Health Scheme", isInsurance: true },
];

export const HOSPITAL_IMAGE_MAP = {
  HOSP_001: "/images/hosp_govt.jpg",
  HOSP_002: "/images/hosp_govt.jpg",
  HOSP_003: "/images/hosp_govt.jpg",
  HOSP_004: "/images/hosp_govt.jpg",
  HOSP_005: "/images/hosp_govt.jpg",
  HOSP_006: "/images/hosp_govt.jpg",
  HOSP_007: "/images/hosp_trust.jpg",
  HOSP_008: "/images/hosp_corporate.jpg",
  HOSP_009: "/images/hosp_corporate.jpg",
  HOSP_010: "/images/hosp_private.jpg",
};

export function getHospitalImage(hospital) {
  if (!hospital) return "/images/hosp_private.jpg";
  if (HOSPITAL_IMAGE_MAP[hospital.hospital_id]) {
    return HOSPITAL_IMAGE_MAP[hospital.hospital_id];
  }
  const cat = String(hospital.category || "").toLowerCase();
  if (cat === "govt") return "/images/hosp_govt.jpg";
  if (cat === "trust") return "/images/hosp_trust.jpg";
  if (cat === "corporate") return "/images/hosp_corporate.jpg";
  return "/images/hosp_private.jpg";
}

function todayIso() {
  return new Date().toISOString().slice(0, 10);
}

function plusDaysIso(days) {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

export function createDefaultState() {
  return {
    auth: {
      signedIn: false,
      mode: "demo", // "demo" | "firebase" | "google"
      name: "Verma Family (Demo)",
      email: "demo.family@arogyanav.local",
      privacyConsent: false,
    },
    selectedMemberId: "mem_ramesh",
    members: [
      {
        id: "mem_ramesh",
        isDemo: true,
        name: "Ramesh Verma",
        relation: "Father",
        age: 58,
        bloodGroup: "O+",
        knownConditions: "Osteoarthritis (right knee), mild hypertension",
        abhaNumberMasked: "91-XXXX-XXXX-4821",
        abhaAddress: "ramesh.verma@abdm",
        abhaConsent: true,
        policies: [
          { planId: "pmjay_demo", policyNumber: "PMJAY-MP-XXXX-9012", registeredDate: "2023-08-20" },
          { planId: "lic_health_demo", policyNumber: "LIC-HP-XXXX-4410", registeredDate: "2022-01-15" },
        ],
        medications: [
          { name: "Amlodipine 5mg", dosage: "1-0-0 (Morning)", source: "Previous history" },
          { name: "Calcium + Vitamin D3", dosage: "0-1-0 (After lunch)", source: "Previous history" },
        ],
        reports: [
          {
            id: "rep_seed_1",
            title: "Knee X-Ray & Blood Panel (Synthetic Demo)",
            date: "2026-11-18",
            type: "lab_report",
            summary: "Mild joint space narrowing noted; routine CBC within normal range.",
            source: "Demo Sandbox (Local)",
            syncedToAbha: false,
          },
        ],
        plans: [
          {
            id: "plan_seed_1",
            hospitalId: "HOSP_001",
            hospitalName: "All India Institute of Medical Sciences (AIIMS) Bhopal",
            treatmentName: "Orthopedics Consultation & Knee Evaluation",
            specialty: "Orthopedics",
            roomCategory: "opd",
            status: "active",
            registeredDate: "2026-12-10",
            baseCostInr: 100,
            diagnosticsCostInr: 320,
            medicinesCostInr: 185,
            followupCostInr: 50,
            savingsInr: 680,
            source: "curated_public + synthetic_demo",
          },
        ],
        reminders: [
          {
            id: "rem_seed_1",
            title: "Orthopedics follow-up review (AIIMS Bhopal)",
            dueDate: plusDaysIso(7),
            type: "followup",
            completed: false,
          },
          {
            id: "rem_seed_2",
            title: "Morning blood pressure medication check",
            dueDate: todayIso(),
            type: "medication",
            completed: false,
          },
        ],
      },
      {
        id: "mem_meera",
        isDemo: true,
        name: "Meera Verma",
        relation: "Self",
        age: 30,
        bloodGroup: "A+",
        knownConditions: "Seasonal allergic rhinitis",
        abhaNumberMasked: "91-XXXX-XXXX-7745",
        abhaAddress: "meera.verma@abdm",
        abhaConsent: true,
        policies: [
          { planId: "private_floater_demo", policyNumber: "PB-FLT-XXXX-2289", registeredDate: "2025-04-01" },
        ],
        medications: [
          { name: "Cetirizine 10mg", dosage: "0-0-1 (As needed)", source: "Previous history" },
        ],
        reports: [],
        plans: [
          {
            id: "plan_seed_2",
            hospitalId: "HOSP_008",
            hospitalName: "Bansal Hospital Bhopal",
            treatmentName: "Annual Preventive Health Checkup",
            specialty: "General Medicine",
            roomCategory: "opd",
            status: "planned",
            registeredDate: todayIso(),
            baseCostInr: 600,
            diagnosticsCostInr: 890,
            medicinesCostInr: 0,
            followupCostInr: 300,
            savingsInr: 1150,
            source: "curated_public + synthetic_demo",
          },
        ],
        reminders: [
          {
            id: "rem_seed_3",
            title: "Fasting blood test check (confirm with lab)",
            dueDate: plusDaysIso(3),
            type: "test",
            completed: false,
          },
        ],
      },
    ],
  };
}

export function loadHealthState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return createDefaultState();
    const parsed = JSON.parse(raw);
    if (!parsed || !Array.isArray(parsed.members)) {
      return createDefaultState();
    }
    if (!parsed.auth || typeof parsed.auth !== "object") {
      parsed.auth = createDefaultState().auth;
    } else if (typeof parsed.auth.privacyConsent !== "boolean") {
      parsed.auth.privacyConsent = false;
    }
    parsed.members = parsed.members.map((m) => ({
      ...m,
      policies: Array.isArray(m.policies)
        ? m.policies.filter((p) => p && p.planId !== "abha_id")
        : [],
    }));
    return parsed;
  } catch {
    return createDefaultState();
  }
}

export function createDemoMembers() {
  return createDefaultState().members;
}

export function loadAccountExtras(uid) {
  if (!uid) return {};
  try {
    const raw = localStorage.getItem(`arogyanav_extras_${uid}`);
    const parsed = raw ? JSON.parse(raw) : {};
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

export function saveAccountExtras(uid, members) {
  if (!uid || !Array.isArray(members)) return;
  try {
    const map = {};
    for (const m of members) {
      if (!m?.id || isDemoMember(m)) continue;
      map[m.id] = {
        policies: Array.isArray(m.policies) ? m.policies : [],
        medications: Array.isArray(m.medications) ? m.medications : [],
        reports: Array.isArray(m.reports) ? m.reports : [],
      };
    }
    localStorage.setItem(`arogyanav_extras_${uid}`, JSON.stringify(map));
  } catch {
    // Ignore storage quota errors
  }
}

export function clearAccountExtras(uid) {
  if (!uid) return;
  try {
    localStorage.removeItem(`arogyanav_extras_${uid}`);
  } catch {
    // Ignore storage errors
  }
}

export function saveHealthState(state) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    // Ignore storage quota errors in demo mode
  }
}

export function computePlanTotals(plan) {
  const base = Number(plan.baseCostInr || 0);
  const diag = Number(plan.diagnosticsCostInr || 0);
  const meds = Number(plan.medicinesCostInr || 0);
  const followup = Number(plan.followupCostInr || 0);
  const total = base + diag + meds + followup;
  const savings = Number(plan.savingsInr || 0);
  return { base, diag, meds, followup, total, savings };
}

export function computeMemberTotals(member) {
  if (!member || !Array.isArray(member.plans)) {
    return { base: 0, diag: 0, meds: 0, followup: 0, total: 0, savings: 0 };
  }
  return member.plans.reduce(
    (acc, p) => {
      const t = computePlanTotals(p);
      acc.base += t.base;
      acc.diag += t.diag;
      acc.meds += t.meds;
      acc.followup += t.followup;
      acc.total += t.total;
      acc.savings += t.savings;
      return acc;
    },
    { base: 0, diag: 0, meds: 0, followup: 0, total: 0, savings: 0 }
  );
}

export function makeId(prefix = "id") {
  return `${prefix}_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`;
}

export function getPolicyLabel(planId) {
  const found = AVAILABLE_POLICIES.find((p) => p.id === planId);
  return found ? found.label : planId;
}

export function todayDateString() {
  return todayIso();
}
