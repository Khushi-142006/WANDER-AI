import { API_BASE_URL } from "../constants/plannerConfig";

/**
 * In-memory session token store.
 *
 * The backend returns the raw session token in the login/signup response body
 * (`response.token`). The same token is also set as an HttpOnly cookie, but
 * browsers — particularly Safari on macOS — sometimes suppress the cookie on
 * cross-origin fetch requests to localhost. Keeping the token here (never in
 * localStorage or sessionStorage) lets every subsequent protected API call
 * include an `Authorization: Bearer <token>` header as a reliable fallback
 * alongside `credentials: "include"`. The backend's `require_current_user`
 * dependency already accepts either mechanism, so no backend change is needed.
 */
let _sessionToken = null;

export function setSessionToken(token) {
  _sessionToken = token || null;
}

export function clearSessionToken() {
  _sessionToken = null;
}

function authHeaders(extra = {}) {
  if (!_sessionToken) return { ...extra };
  return { Authorization: `Bearer ${_sessionToken}`, ...extra };
}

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

export async function fetchBelagaviModelForecast(year = 2026) {
  const [infoRes, predRes] = await Promise.all([
    fetch(`${API_BASE_URL}/crowd/belagavi-model/info`),
    fetch(`${API_BASE_URL}/crowd/belagavi-model/predict-all?year=${encodeURIComponent(year)}`),
  ]);
  if (!infoRes.ok || !predRes.ok) {
    throw new Error("Unable to load Belagavi ML crowd predictions.");
  }
  const [info, forecast] = await Promise.all([infoRes.json(), predRes.json()]);
  return { info, forecast };
}

export async function postDirectionsRoute(payload) {
  const response = await fetch(`${API_BASE_URL}/crowd/directions-route`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(formatApiError(data, `Directions request failed (${response.status})`));
  }
  return data;
}

export async function postLiveCrowdContribute(payload) {
  const response = await fetch(`${API_BASE_URL}/crowd/live/contribute`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(formatApiError(data, `Live crowd contribution failed (${response.status})`));
  }
  return data;
}

export async function postLiveCrowdEndSession(sessionId) {
  const response = await fetch(`${API_BASE_URL}/crowd/live/end-session`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: sessionId }),
    keepalive: true,
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(formatApiError(data, `End session failed (${response.status})`));
  }
  return data;
}

export async function fetchLiveCrowdAggregates(venueId = null) {
  const url = venueId
    ? `${API_BASE_URL}/crowd/live/aggregates/${encodeURIComponent(venueId)}`
    : `${API_BASE_URL}/crowd/live/aggregates`;
  const response = await fetch(url);
  const data = await response.json();
  if (!response.ok) {
    throw new Error(formatApiError(data, `Failed to load live crowd aggregates (${response.status})`));
  }
  return data;
}

export async function signupUser({ full_name, email, password }) {
  const response = await fetch(`${API_BASE_URL}/auth/signup`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify({ full_name, email, password }),
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(formatApiError(data, `Signup failed (${response.status})`));
  }
  // Persist the raw token in memory so Bearer auth works even when the browser
  // does not reliably transmit the HttpOnly cookie (e.g. Safari on localhost).
  if (data.token) setSessionToken(data.token);
  return data;
}

export async function loginUser({ email, password }) {
  const response = await fetch(`${API_BASE_URL}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify({ email, password }),
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(formatApiError(data, `Login failed (${response.status})`));
  }
  // Store the token returned in the response body for Bearer auth fallback.
  if (data.token) setSessionToken(data.token);
  return data;
}

export async function logoutUser() {
  const response = await fetch(`${API_BASE_URL}/auth/logout`, {
    method: "POST",
    headers: authHeaders(),
    credentials: "include",
  });
  // Clear in-memory token regardless of response status.
  clearSessionToken();
  if (!response.ok && response.status !== 401) {
    throw new Error(`Logout failed (${response.status})`);
  }
  return { logged_out: true };
}

export async function fetchCurrentUser() {
  const response = await fetch(`${API_BASE_URL}/auth/me`, {
    headers: authHeaders(),
    credentials: "include",
  });
  if (response.status === 401) {
    return null;
  }
  const data = await response.json();
  if (!response.ok) {
    throw new Error(formatApiError(data, `Session check failed (${response.status})`));
  }
  return data.user || null;
}

export async function updateUserLocation(payload) {
  const response = await fetch(`${API_BASE_URL}/auth/me/location`, {
    method: "PUT",
    headers: authHeaders({ "Content-Type": "application/json" }),
    credentials: "include",
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(formatApiError(data, `Unable to save location (${response.status})`));
  }
  return data.user;
}

export async function updateCrowdConsent(status) {
  const response = await fetch(`${API_BASE_URL}/auth/me/crowd-consent`, {
    method: "PUT",
    headers: authHeaders({ "Content-Type": "application/json" }),
    credentials: "include",
    body: JSON.stringify({ status }),
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(
      formatApiError(data, `Unable to save crowd consent (${response.status})`)
    );
  }
  return data.user;
}

export async function fetchProviderStatus() {
  const response = await fetch(`${API_BASE_URL}/crowd/providers-status`);
  const data = await response.json();
  if (!response.ok) {
    throw new Error(formatApiError(data, `Provider status failed (${response.status})`));
  }
  return data;
}
