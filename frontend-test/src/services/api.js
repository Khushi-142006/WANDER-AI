import { API_BASE_URL } from "../constants/plannerConfig";

export function formatApiError(data, fallbackText) {
  if (!data) return fallbackText;
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail)) {
    return data.detail
      .map((err) => {
        const loc = Array.isArray(err.loc) ? err.loc.join(".") : "input";
        return `${loc}: ${err.msg}`;
      })
      .join(" | ");
  }
  return fallbackText;
}

export async function fetchHealth() {
  const response = await fetch(`${API_BASE_URL}/health`);
  const data = await response.json();
  if (!response.ok) {
    throw new Error(formatApiError(data, `HTTP ${response.status}`));
  }
  return data;
}

export async function postVenueDiscovery(endpointPath, payload, signal) {
  const response = await fetch(`${API_BASE_URL}${endpointPath}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(formatApiError(data, `Request failed (${response.status})`));
  }
  return data;
}

export async function postLegacyRecommendations(payload) {
  const response = await fetch(`${API_BASE_URL}/recommendations`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(formatApiError(data, `Request failed (${response.status})`));
  }
  return data;
}

export async function fetchLegacyActivities({ category, interest }) {
  const params = new URLSearchParams();
  if (category) params.set("category", category);
  if (interest && interest.trim()) {
    params.set("interest", interest.trim());
  }
  const queryString = params.toString();
  const url = queryString
    ? `${API_BASE_URL}/activities?${queryString}`
    : `${API_BASE_URL}/activities`;
  const response = await fetch(url);
  const data = await response.json();
  if (!response.ok) {
    throw new Error(formatApiError(data, `Request failed (${response.status})`));
  }
  return data;
}

export async function fetchCrowdBenchmarks() {
  const [belagaviRes, asiRes] = await Promise.all([
    fetch(`${API_BASE_URL}/crowd/belagavi-benchmarks`),
    fetch(`${API_BASE_URL}/crowd/asi-monuments`),
  ]);
  if (!belagaviRes.ok || !asiRes.ok) {
    throw new Error("Unable to load official crowd dataset benchmarks.");
  }
  const [belagavi, asi] = await Promise.all([belagaviRes.json(), asiRes.json()]);
  return { belagavi, asi };
}

export async function postIndiaHeatmap(payload, signal) {
  const response = await fetch(`${API_BASE_URL}/crowd/explore-heatmap`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(formatApiError(data, `Request failed (${response.status})`));
  }
  return data;
}
