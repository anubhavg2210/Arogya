export const items = [
  {
    "id": "rx-summary",
    "alt": "Prescription and Jan Aushadhi generic match sheet",
    "side": "left",
    "clean": "rotate(-3deg)",
    "width": 500,
    "height": 740,
    "component": "MedicalRxSheet",
    "messy": "translateX(1vw) translateY(-2vh) rotate(-6deg)",
    "pos": {
      "right": "12vw",
      "top": "46%",
      "bottom": "18%"
    }
  },
  {
    "id": "health-insurance-card",
    "alt": "ArogyaNav Health Insurance Card with medical shield, policy number, member details, and coverage amount",
    "side": "left",
    "clean": "rotate(-3deg)",
    "width": 856,
    "height": 540,
    "component": "HealthInsuranceCard",
    "messy": "translateX(1vw) translateY(-2vh) rotate(-5deg)",
    "pos": {
      "right": "1vw",
      "top": "16%",
      "bottom": "56%"
    }
  },
  {
    "id": "blister-pack",
    "alt": "Prescription medicine blister pack",
    "side": "left",
    "clean": "rotate(-6deg)",
    "width": 332,
    "height": 588,
    "src": "/hero/blister-pack.png",
    "messy": "translateX(-1vw) translateY(-2vh) rotate(-12deg)",
    "pos": {
      "right": "7vw",
      "top": "52%",
      "bottom": "20%"
    }
  },
  {
    "id": "thermometer",
    "alt": "Digital clinical thermometer",
    "side": "left",
    "clean": "rotate(12deg)",
    "width": 215,
    "height": 801,
    "src": "/hero/thermometer.png",
    "messy": "translateX(1vw) translateY(-2vh) rotate(20deg)",
    "pos": {
      "right": "1vw",
      "top": "48%",
      "bottom": "20%"
    }
  },
  {
    "id": "stethoscope",
    "alt": "Clinical green and stainless steel stethoscope",
    "side": "right",
    "clean": "rotate(-6deg)",
    "width": 572,
    "height": 887,
    "src": "/hero/stethoscope.png",
    "messy": "translateX(1vw) translateY(-1vh) rotate(6deg)",
    "pos": {
      "left": "1vw",
      "top": "4%",
      "bottom": "64%"
    }
  },
  {
    "id": "doctor-consultation-photo",
    "alt": "Photograph of a doctor consulting warmly with a patient in a modern hospital",
    "side": "right",
    "clean": "rotate(-4deg)",
    "width": 800,
    "height": 1000,
    "component": "DoctorConsultationPhoto",
    "messy": "translateX(1vw) translateY(1vh) rotate(4deg)",
    "pos": {
      "left": "10vw",
      "top": "6%",
      "bottom": "56%"
    }
  },
  {
    "id": "medical-tablet",
    "alt": "Modern black-frame medical tablet displaying ArogyaNav healthcare dashboard with Hospitals Nearby, Medicine Prices, Coverage Details, and Health Tips",
    "side": "right",
    "clean": "rotate(2deg)",
    "width": 780,
    "height": 1020,
    "component": "MedicalTablet",
    "messy": "translateX(-1vw) translateY(1vh) rotate(-2deg)",
    "pos": {
      "left": "4vw",
      "top": "36%",
      "bottom": "16%"
    }
  }
];
export const menus = {
  "products": [
    { "title": "Cost Estimator", "desc": "Rule/CSV benchmarks + ML itemized costs", "href": "#app", "image": null, "icon": "ph-bank" },
    { "title": "Coverage Check", "desc": "PM-JAY, CGHS, BHEL, LIC & ABHA guard", "href": "#app", "image": null, "icon": "ph-cardholder" },
    { "title": "Labs & Imaging", "desc": "X-Ray, Ultrasound, MRI, CT & blood panels", "href": "#app", "image": null, "icon": "ph-table" },
    { "title": "Jan Aushadhi", "desc": "Generic salt matching & Kendra finder", "href": "#app", "image": null, "icon": "ph-piggy-bank" },
    { "title": "ML Cost Model", "desc": "ExtraTreesRegressor (R² 0.9566)", "href": "#app", "image": null, "icon": "ph-magic-wand" },
    { "title": "AI Health Chat", "desc": "EN/HI/Hinglish 5-step care journey", "href": "#app", "image": null, "icon": "ph-subtitles" },
    { "title": "OCR Analyzer", "desc": "Local RapidOCR for Rx, labs & bills", "href": "#app", "image": null, "icon": "ph-invoice" },
    { "title": "Emergency Directory", "desc": "108/112, ambulances & blood banks", "href": "#app", "image": null, "icon": "ph-lifebuoy" },
    { "title": "hospitals.csv", "desc": "", "href": "#app", "image": null, "icon": "ph-building-office" },
    { "title": "lab_test_prices.csv", "desc": "", "href": "#app", "image": null, "icon": "ph-table" },
    { "title": "treatment_costs.csv", "desc": "", "href": "#app", "image": null, "icon": "ph-invoice" },
    { "title": "insurance_rules.json", "desc": "", "href": "#app", "image": null, "icon": "ph-cardholder" },
    { "title": "symptom_routing.json", "desc": "", "href": "#app", "image": null, "icon": "ph-question" }
  ],
  "solutions": [
    { "title": "Patients & Families", "desc": "", "href": "#app", "image": null, "icon": "ph-arrow-up-right" },
    { "title": "Compare Hospitals", "desc": "Govt, trust, private & corporate in Bhopal", "href": "#app", "image": null, "icon": "ph-building-office" },
    { "title": "Verify Coverage", "desc": "Check cashless schemes & room caps", "href": "#app", "image": null, "icon": "ph-cardholder" },
    { "title": "Save on Diagnostics", "desc": "Pathology & imaging center comparisons", "href": "#app", "image": null, "icon": "ph-table" },
    { "title": "Find Generics", "desc": "Jan Aushadhi price & Kendra lookup", "href": "#app", "image": null, "icon": "ph-piggy-bank" },
    { "title": "Triage Symptoms", "desc": "EN/HI/Hinglish routing & red flags", "href": "#app", "image": null, "icon": "ph-question" },
    { "title": "Scan Prescriptions", "desc": "Local RapidOCR medicine extraction", "href": "#app", "image": null, "icon": "ph-invoice" },
    { "title": "Audit Bills", "desc": "Line-item checks & report summaries", "href": "#app", "image": null, "icon": "ph-subtitles" },
    { "title": "Emergency Care", "desc": "Ambulances & blood bank snapshots", "href": "#app", "image": null, "icon": "ph-lifebuoy" }
  ],
  "resources": [
    { "title": "Swagger API Docs", "desc": "Interactive FastAPI OpenAPI explorer", "href": "/docs", "image": "https://assets.21st.dev/42nd/studio/bc1e5de212c6f4f4abbac9a0fbae98d06a369f32f59598d47ac33ed72ac5264e/assets/nav-blog-post.png", "icon": "" },
    { "title": "AI Health Status", "desc": "ML metrics, RapidOCR & LLM readiness", "href": "/api/ai/health", "image": "https://assets.21st.dev/42nd/studio/bc1e5de212c6f4f4abbac9a0fbae98d06a369f32f59598d47ac33ed72ac5264e/assets/nav-webinar.png", "icon": "" },
    { "title": "Service Health", "desc": "Live repository backend status", "href": "/health", "image": "https://assets.21st.dev/42nd/studio/bc1e5de212c6f4f4abbac9a0fbae98d06a369f32f59598d47ac33ed72ac5264e/assets/nav-podcast.png", "icon": "" },
    { "title": "AI Navigator", "desc": "", "href": "#app", "image": null, "icon": "ph-magic-wand" },
    { "title": "Cost & Coverage", "desc": "", "href": "#app", "image": null, "icon": "ph-bank" },
    { "title": "Hospitals & Labs", "desc": "", "href": "#app", "image": null, "icon": "ph-building-office" },
    { "title": "Emergency Directory", "desc": "", "href": "#app", "image": null, "icon": "ph-lifebuoy" }
  ]
};
