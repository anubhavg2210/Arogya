/**
 * Unified API client for ArogyaNav FastAPI backend.
 * Unwraps the standard { data, meta, error } envelope and surfaces clear errors.
 */

export async function apiFetch(path, options = {}) {
  const res = await fetch(path, options);
  const contentType = res.headers.get("content-type") || "";
  const isJson = contentType.includes("application/json");
  const payload = isJson ? await res.json() : null;

  if (!res.ok) {
    const errMsg =
      payload?.error?.message ||
      payload?.detail ||
      `Request failed with status ${res.status}`;
    const err = new Error(errMsg);
    err.status = res.status;
    err.details = payload?.error?.details;
    throw err;
  }

  if (payload && payload.error) {
    throw new Error(payload.error.message || "API returned an error.");
  }

  return payload;
}

export function formatInr(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "—";
  }
  return `₹${Number(value).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
}
