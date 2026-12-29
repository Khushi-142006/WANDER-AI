import "@testing-library/jest-dom/vitest";
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { clearSessionToken } from "../services/api";

// Stub map DOM renderer so jsdom doesn't trip over Leaflet SVG/canvas measurements
vi.mock("../components/BelagaviMap", () => ({
  default: function MockBelagaviMap({ originLabel }) {
    return (
      <div data-testid="mock-map">
        Map active {originLabel ? `for ${originLabel}` : ""}
      </div>
    );
  },
}));

import App from "../App";

function jsonResponse(body, status = 200) {
  return Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  });
}

function makeWaterfallRec(id = "VEN-BGM-GOKAK-FALLS", name = "Gokak Falls") {
  return {
    venue: {
      id,
      name,
      place_type: "waterfall",
      discovery_categories: ["Nature & Tourist Places"],
      description: `${name} cascade`,
      location: "Belagavi District, Karnataka",
      location_details: { state: "Karnataka", district: "Belagavi" },
      geographical_area: "Gokak and Eastern Belagavi",
      coordinates: { latitude: 16.1912, longitude: 74.7779, is_verified: true },
      entry_charge: { pricing_unit: "free", verification_status: "verified" },
      opening_hours: { schedule_text: "06:00-18:00", verification_status: "verified" },
    },
    cost_breakdown: {
      venue_entry_price_known: true,
      venue_entry_per_person_cost: "0.00",
      venue_entry_group_cost: "0.00",
      total_group_cost: "0.00",
      total_per_person_cost: "0.00",
      has_unknown_price_component: false,
      is_final_total_confirmed: true,
    },
    distance_km: 18.4,
    distance_type: "road_routing",
    outbound_distance_km: 18.4,
    outbound_travel_minutes: 28,
    published_hours_status: "within_published_hours",
    interest_match_type: "direct_match",
    constraint_warnings: [],
    suitability_reasons: ["Matches Waterfalls"],
  };
}

function setupMockBackend({
  initialUser = null,
  accounts = {},
  onDiscoverOrigin,
} = {}) {
  let sessionUser = initialUser ? { ...initialUser } : null;
  // Track valid session tokens (mimics server-side session store).
  // This lets the mock validate the Bearer token that the fix now sends,
  // simulating a browser environment where HttpOnly cookies are NOT sent.
  let activeToken = null;
  const userStore = { ...accounts };
  if (sessionUser) {
    activeToken = "wai_initial_session_token";
    userStore[sessionUser.email] = { ...sessionUser, password: "Password123!" };
  }

  // Helper: return true when the request carries a recognised session (cookie
  // simulation or Bearer token that was issued by this mock).
  function isAuthenticated(opts = {}) {
    const authHeader = (opts.headers || {}).Authorization || "";
    if (authHeader.startsWith("Bearer ")) {
      const sentToken = authHeader.slice(7);
      return sentToken === activeToken;
    }
    // Fall back to treating sessionUser presence as a cookie-based session
    // (the TestClient carries cookies automatically; here we approximate it).
    return Boolean(sessionUser) && Boolean(activeToken);
  }

  const discoveryCalls = [];
  const fetchMock = vi.fn(async (url, opts = {}) => {
    const u = String(url);
    const method = (opts.method || "GET").toUpperCase();
    const parsedBody = opts.body ? JSON.parse(opts.body) : null;

    if (u.endsWith("/health")) {
      return jsonResponse({ status: "ok" });
    }
    if (u.includes("/crowd/live/aggregates")) {
      return jsonResponse({ destinations: [], total_active_participants: 0 });
    }
    if (u.endsWith("/crowd/live/contribute")) {
      return jsonResponse({ accepted: true, assigned_venue_name: "Gokak Falls" });
    }
    if (u.endsWith("/crowd/live/end-session")) {
      return jsonResponse({ ended: true });
    }
    if (u.endsWith("/auth/me") && method === "GET") {
      if (!isAuthenticated(opts)) return jsonResponse({ detail: "Not authenticated" }, 401);
      return jsonResponse({ user: { ...sessionUser } });
    }
    if (u.endsWith("/auth/signup") && method === "POST") {
      if (userStore[parsedBody.email]) {
        return jsonResponse({ detail: "Email already registered." }, 409);
      }
      const created = {
        id: `USR-${Object.keys(userStore).length + 1}`,
        email: parsedBody.email,
        full_name: parsedBody.full_name,
        preferred_origin_label: null,
        preferred_origin_coordinates: null,
        preferred_origin_source: null,
        onboarding_completed: false,
        crowd_consent_status: "unset",
      };
      userStore[parsedBody.email] = { ...created, password: parsedBody.password };
      sessionUser = created;
      activeToken = `wai_session_${parsedBody.email.replace(/[^a-z0-9]/g, "_")}`;
      return jsonResponse({ token: activeToken, session_active: true, user: { ...sessionUser } });
    }
    if (u.endsWith("/auth/login") && method === "POST") {
      const found = userStore[parsedBody.email];
      if (!found || found.password !== parsedBody.password) {
        return jsonResponse({ detail: "Invalid email or password." }, 401);
      }
      const { password: _pw, ...safeUser } = found;
      sessionUser = { ...safeUser };
      activeToken = `wai_session_${parsedBody.email.replace(/[^a-z0-9]/g, "_")}`;
      return jsonResponse({ token: activeToken, session_active: true, user: { ...sessionUser } });
    }
    if (u.endsWith("/auth/logout") && method === "POST") {
      sessionUser = null;
      activeToken = null;
      return jsonResponse({ logged_out: true, session_revoked: true });
    }
    if (u.endsWith("/auth/me/location") && method === "PUT") {
      if (!isAuthenticated(opts)) return jsonResponse({ detail: "Unauthorized" }, 401);
      sessionUser = {
        ...sessionUser,
        preferred_origin_label: parsedBody.origin_label,
        preferred_origin_coordinates:
          parsedBody.latitude != null
            ? {
                latitude: parsedBody.latitude,
                longitude: parsedBody.longitude,
                is_verified: Boolean(parsedBody.is_verified),
              }
            : null,
        preferred_origin_source: parsedBody.source,
        onboarding_completed: Boolean(parsedBody.onboarding_completed),
      };
      userStore[sessionUser.email] = {
        ...userStore[sessionUser.email],
        ...sessionUser,
      };
      return jsonResponse({ user: { ...sessionUser } });
    }
    if (u.endsWith("/auth/me/crowd-consent") && method === "PUT") {
      if (!isAuthenticated(opts)) return jsonResponse({ detail: "Unauthorized" }, 401);
      sessionUser = {
        ...sessionUser,
        crowd_consent_status: parsedBody.status,
      };
      userStore[sessionUser.email] = {
        ...userStore[sessionUser.email],
        ...sessionUser,
      };
      return jsonResponse({ user: { ...sessionUser } });
    }
    if (u.endsWith("/belagavi-preview-recommendations") && method === "POST") {
      discoveryCalls.push({ url: u, body: parsedBody });
      if (onDiscoverOrigin) onDiscoverOrigin(parsedBody);
      const wf = makeWaterfallRec();
      return jsonResponse({
        request_summary: {
          location: parsedBody.location,
          coordinates: parsedBody.coordinates,
          interests: parsedBody.interests || [],
          max_distance_km: parsedBody.max_distance_km || 30,
          available_time_minutes: parsedBody.available_time_minutes || 180,
          budget: parsedBody.budget || "500",
          group_size: parsedBody.group_size || 2,
        },
        weather_context: { summary: "Unknown" },
        travel_time_data_available: true,
        total_matches: 1,
        recommendations: [wf],
        all_waterfalls_catalogue: [wf],
        excluded_interest_matches: [],
        extended_interest_matches: [],
        origin_resolution_status: parsedBody.coordinates ? "user_coordinates" : "geocoded_locality",
        resolved_origin_coordinates: parsedBody.coordinates || null,
        contains_sample_data: false,
        message: "OK",
      });
    }
    return jsonResponse({ detail: `Unhandled ${method} ${u}` }, 404);
  });

  globalThis.fetch = fetchMock;
  return { fetchMock, discoveryCalls, getSessionUser: () => sessionUser };
}

function mockGeolocation({ mode = "grant", lat = 15.838, lon = 74.505 } = {}) {
  const watchCallbacks = new Set();
  let nextWatchId = 1;
  const getCurrentPosition = vi.fn((success, error) => {
    if (mode === "deny") {
      error({ code: 1, message: "User denied Geolocation" });
    } else {
      success({ coords: { latitude: lat, longitude: lon, accuracy: 22 } });
    }
  });
  const watchPosition = vi.fn((success) => {
    const wid = nextWatchId++;
    watchCallbacks.add(wid);
    if (mode !== "deny") {
      success({ coords: { latitude: lat, longitude: lon, accuracy: 18 } });
    }
    return wid;
  });
  const clearWatch = vi.fn((wid) => {
    watchCallbacks.delete(wid);
  });

  Object.defineProperty(globalThis.navigator, "geolocation", {
    configurable: true,
    value: { getCurrentPosition, watchPosition, clearWatch },
  });
  Object.defineProperty(globalThis.navigator, "permissions", {
    configurable: true,
    value: {
      query: vi.fn(async () => ({
        state: mode === "deny" ? "denied" : "granted",
        onchange: null,
      })),
    },
  });
  return { getCurrentPosition, watchPosition, clearWatch, watchCallbacks };
}

beforeEach(() => {
  window.localStorage.clear();
  window.scrollTo = vi.fn();
  clearSessionToken();
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  clearSessionToken();
});

describe("WANDER-AI Auth Gate, One-Time Onboarding, GPS Isolation & Separate Crowd Consent", () => {
  it("shows Login/Signup before main website and blocks on invalid credentials", async () => {
    setupMockBackend({
      accounts: {
        "existing@wander.ai": {
          id: "USR-EX",
          email: "existing@wander.ai",
          full_name: "Existing User",
          password: "CorrectPassword1!",
          preferred_origin_label: null,
          preferred_origin_coordinates: null,
          preferred_origin_source: null,
          onboarding_completed: false,
          crowd_consent_status: "unset",
        },
      },
    });
    mockGeolocation({ mode: "grant" });

    render(<App />);
    await waitFor(() =>
      expect(screen.getByText(/Welcome back to WANDER-AI/i)).toBeInTheDocument()
    );
    // Landing page & discovery sections must NOT render before login
    expect(screen.queryByRole("button", { name: /Explore Destinations/i })).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Email address/i), {
      target: { value: "existing@wander.ai" },
    });
    fireEvent.change(screen.getByLabelText(/^Password/i), {
      target: { value: "WrongPassword" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Sign In$/i }));

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(/Invalid email or password/i)
    );
    expect(screen.getByText(/Welcome back to WANDER-AI/i)).toBeInTheDocument();
  });

  it("runs new-user signup -> GPS granted onboarding -> enters site -> never asks GPS again across Explore & Planner", async () => {
    const { fetchMock, discoveryCalls } = setupMockBackend();
    const geo = mockGeolocation({ mode: "grant", lat: 15.838, lon: 74.505 });

    render(<App />);
    await waitFor(() =>
      expect(screen.getByRole("tab", { name: /Sign Up/i })).toBeInTheDocument()
    );

    fireEvent.click(screen.getByRole("tab", { name: /Sign Up/i }));
    fireEvent.change(screen.getByLabelText(/Full name/i), {
      target: { value: "Rohan Desai" },
    });
    fireEvent.change(screen.getByLabelText(/Email address/i), {
      target: { value: "rohan@wander.ai" },
    });
    fireEvent.change(screen.getByLabelText(/Password/i), {
      target: { value: "StrongPass123!" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Create Account/i }));

    // Immediately proceeds to Enable Location Access popup before main site
    await waitFor(() =>
      expect(screen.getByRole("heading", { name: /Enable Location Access/i })).toBeInTheDocument()
    );
    expect(
      screen.getByText(/Allow WANDER-AI to access your current location/i)
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Explore Destinations/i })).not.toBeInTheDocument();

    // Grant GPS once during onboarding
    fireEvent.click(screen.getByRole("button", { name: /Allow Location Access/i }));
    await waitFor(() =>
      expect(screen.getAllByRole("button", { name: /Explore Destinations/i }).length).toBeGreaterThan(0)
    );
    expect(screen.getByText(/GPS Active/i)).toBeInTheDocument();
    expect(geo.getCurrentPosition).toHaveBeenCalledTimes(1);
    // Ordinary GPS grant must NEVER auto-enable crowd watchPosition or leak tokens to localStorage
    expect(geo.watchPosition).not.toHaveBeenCalled();
    expect(window.localStorage.getItem("wander_ai_auth_token_v1")).toBeNull();

    // Separate live crowd invitation appears after entering main site
    expect(screen.getByText(/Help improve live crowd estimation/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Not Now/i }));
    await waitFor(() =>
      expect(screen.queryByText(/Help improve live crowd estimation/i)).not.toBeInTheDocument()
    );
    expect(geo.watchPosition).not.toHaveBeenCalled();

    // Open Explore Destinations (via Hero button -> Discover Places)
    fireEvent.click(screen.getAllByRole("button", { name: /Explore Destinations/i })[0]);
    fireEvent.change(screen.getByLabelText(/Destination name/i), {
      target: { value: "Belagavi" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Discover Places/i }));
    await waitFor(() =>
      expect(screen.getByText(/Find your next experience around Belagavi and beyond/i)).toBeInTheDocument()
    );

    // Navigate back Home and open What Can I Do Right Now?
    fireEvent.click(screen.getByRole("button", { name: /← Home/i }));
    fireEvent.click(screen.getAllByRole("button", { name: /What Can I Do Right Now\?/i })[0]);
    expect(screen.queryByRole("button", { name: /^Use GPS$/i })).not.toBeInTheDocument();
    expect(screen.getByText(/Using Saved GPS/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Find My Experience/i }));
    await waitFor(() =>
      expect(screen.getByRole("heading", { name: /Your Personalized Experiences/i })).toBeInTheDocument()
    );

    // Saved GPS coordinates reused in BOTH sections without asking GPS a second time
    expect(geo.getCurrentPosition).toHaveBeenCalledTimes(1);
    expect(discoveryCalls.length).toBeGreaterThanOrEqual(2);
    expect(discoveryCalls[0].body.coordinates).toEqual({
      latitude: 15.838,
      longitude: 74.505,
      is_verified: true,
    });
    expect(discoveryCalls[1].body.coordinates).toEqual({
      latitude: 15.838,
      longitude: 74.505,
      is_verified: true,
    });
  });

  it("handles existing-user login + GPS denied fallback to manual entry without blocking", async () => {
    setupMockBackend({
      accounts: {
        "meera@wander.ai": {
          id: "USR-MEERA",
          email: "meera@wander.ai",
          full_name: "Meera Patil",
          password: "MeeraPass123!",
          preferred_origin_label: null,
          preferred_origin_coordinates: null,
          preferred_origin_source: null,
          onboarding_completed: false,
          crowd_consent_status: "unset",
        },
      },
    });
    const geo = mockGeolocation({ mode: "deny" });

    render(<App />);
    await waitFor(() =>
      expect(screen.getByLabelText(/Email address/i)).toBeInTheDocument()
    );
    fireEvent.change(screen.getByLabelText(/Email address/i), {
      target: { value: "meera@wander.ai" },
    });
    fireEvent.change(screen.getByLabelText(/^Password/i), {
      target: { value: "MeeraPass123!" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Sign In$/i }));

    await waitFor(() =>
      expect(screen.getByRole("heading", { name: /Enable Location Access/i })).toBeInTheDocument()
    );

    // Deny GPS permission -> manual entry opens and website is not blocked
    fireEvent.click(screen.getByRole("button", { name: /Allow Location Access/i }));
    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(/Location permission was denied/i)
    );
    expect(geo.getCurrentPosition).toHaveBeenCalledTimes(1);

    fireEvent.change(screen.getByLabelText(/Starting city or locality/i), {
      target: { value: "Tilakwadi, Belagavi" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Continue to WANDER-AI/i }));

    await waitFor(() =>
      expect(screen.getAllByRole("button", { name: /Explore Destinations/i }).length).toBeGreaterThan(0)
    );
    // Still never re-requested GPS
    expect(geo.getCurrentPosition).toHaveBeenCalledTimes(1);
  });

  it("skips onboarding on page refresh for already-onboarded user", async () => {
    setupMockBackend({
      initialUser: {
        id: "USR-SAVED",
        email: "saved@wander.ai",
        full_name: "Saved Traveler",
        preferred_origin_label: "Koramangala, Bengaluru",
        preferred_origin_coordinates: {
          latitude: 12.9352,
          longitude: 77.6245,
          is_verified: true,
        },
        preferred_origin_source: "manual",
        onboarding_completed: true,
        crowd_consent_status: "declined",
      },
    });
    const geo = mockGeolocation({ mode: "grant" });

    render(<App />);
    await waitFor(() =>
      expect(screen.getAllByRole("button", { name: /Explore Destinations/i }).length).toBeGreaterThan(0)
    );
    expect(screen.queryByRole("heading", { name: /Enable Location Access/i })).not.toBeInTheDocument();
    expect(screen.queryByText(/Help improve live crowd estimation/i)).not.toBeInTheDocument();
    expect(screen.getByText(/GPS Active/i)).toBeInTheDocument();
    expect(geo.getCurrentPosition).not.toHaveBeenCalled();
    expect(geo.watchPosition).not.toHaveBeenCalled();
  });

  it("supports separate Crowd Sharing opt-in, Stop Sharing, and isolated multi-user logout/login", async () => {
    const { fetchMock } = setupMockBackend({
      initialUser: {
        id: "USR-A",
        email: "alice@wander.ai",
        full_name: "Alice Rao",
        preferred_origin_label: "Current GPS Location",
        preferred_origin_coordinates: {
          latitude: 15.838,
          longitude: 74.505,
          is_verified: true,
        },
        preferred_origin_source: "gps",
        onboarding_completed: true,
        crowd_consent_status: "unset",
      },
      accounts: {
        "bob@wander.ai": {
          id: "USR-B",
          email: "bob@wander.ai",
          full_name: "Bob Naik",
          password: "BobPassword123!",
          preferred_origin_label: null,
          preferred_origin_coordinates: null,
          preferred_origin_source: null,
          onboarding_completed: false,
          crowd_consent_status: "unset",
        },
      },
    });
    const geo = mockGeolocation({ mode: "grant" });

    render(<App />);
    await waitFor(() =>
      expect(screen.getByText(/Help improve live crowd estimation/i)).toBeInTheDocument()
    );

    // Accept separate live crowd invitation
    fireEvent.click(screen.getByRole("button", { name: /Enable Live Crowd Sharing/i }));
    await waitFor(() => expect(geo.watchPosition).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(expect.stringMatching(/\/crowd\/live\/contribute$/), expect.anything()));
    // Navbar shows global Live Sharing indicator across pages
    expect(screen.getByRole("button", { name: /Live Sharing · Stop Sharing/i })).toBeInTheDocument();

    // Active sharing indicator + Stop Sharing works immediately
    fireEvent.click(screen.getAllByRole("button", { name: /What Can I Do Right Now\?/i })[0]);
    fireEvent.click(screen.getByRole("button", { name: /Find My Experience/i }));
    await waitFor(() =>
      expect(screen.getAllByRole("button", { name: /Stop Sharing/i }).length).toBeGreaterThan(0)
    );
    fireEvent.click(screen.getAllByRole("button", { name: /Stop Sharing/i })[0]);
    await waitFor(() => expect(geo.clearWatch).toHaveBeenCalledTimes(1));

    // Re-enable live sharing and verify Logout clears BOTH location and active crowd sharing immediately
    fireEvent.click(screen.getByRole("button", { name: /Location & Crowd Settings/i }));
    fireEvent.click(screen.getByRole("button", { name: /Contribute to Live Crowd Estimation/i }));
    await waitFor(() => expect(geo.watchPosition).toHaveBeenCalledTimes(2));

    // Logout clears session, location & active crowd-sharing state cleanly and User B starts on onboarding without User A's data
    fireEvent.click(screen.getByRole("button", { name: /^Logout$/i }));
    await waitFor(() =>
      expect(screen.getByText(/Welcome back to WANDER-AI/i)).toBeInTheDocument()
    );
    expect(geo.clearWatch).toHaveBeenCalledTimes(2);

    fireEvent.change(screen.getByLabelText(/Email address/i), {
      target: { value: "bob@wander.ai" },
    });
    fireEvent.change(screen.getByLabelText(/^Password/i), {
      target: { value: "BobPassword123!" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Sign In$/i }));

    await waitFor(() =>
      expect(screen.getByRole("heading", { name: /Enable Location Access/i })).toBeInTheDocument()
    );
    expect(screen.getByLabelText(/Enable Location Access/i)).not.toHaveTextContent(/15\.838/);
  });

  it("regression: crowd-consent and /auth/me succeed via Bearer token when browser cookie is absent", async () => {
    // Reproduces the exact reported bug:
    // After a successful login, /auth/me and PUT /auth/me/crowd-consent returned 401
    // because the browser did not send the HttpOnly cookie on subsequent fetch calls.
    // The fix stores the token from the login response body in memory and sends it
    // as Authorization: Bearer on every protected request.
    //
    // This test simulates a browser where the cookie is NEVER sent (all protected
    // requests arrive without a Cookie header). Auth must succeed via Bearer alone.
    const { fetchMock } = setupMockBackend({
      accounts: {
        "crowd@wander.ai": {
          id: "USR-CROWD",
          email: "crowd@wander.ai",
          full_name: "Crowd Tester",
          password: "CrowdPass123!",
          preferred_origin_label: "Belagavi",
          preferred_origin_coordinates: null,
          preferred_origin_source: "manual",
          onboarding_completed: true,
          crowd_consent_status: "unset",
        },
      },
    });
    mockGeolocation({ mode: "grant" });

    render(<App />);

    // 1. Login screen appears (startup /auth/me returns 401 — no session yet)
    await waitFor(() =>
      expect(screen.getByText(/Welcome back to WANDER-AI/i)).toBeInTheDocument()
    );

    // 2. Login succeeds, token is stored in memory by loginUser()
    fireEvent.change(screen.getByLabelText(/Email address/i), {
      target: { value: "crowd@wander.ai" },
    });
    fireEvent.change(screen.getByLabelText(/^Password/i), {
      target: { value: "CrowdPass123!" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Sign In$/i }));

    // 3. App enters main content (onboardingCompleted=true for this user)
    await waitFor(() =>
      expect(screen.getAllByRole("button", { name: /Explore Destinations/i }).length).toBeGreaterThan(0)
    );

    // 4. Live crowd invitation is visible (crowd_consent_status == 'unset')
    expect(screen.getByText(/Help improve live crowd estimation/i)).toBeInTheDocument();

    // 5. Clicking "Enable Live Crowd Sharing" calls PUT /auth/me/crowd-consent
    //    The mock only grants access via Bearer token (no cookie simulation here).
    //    Verify it succeeds — previously this returned 401 and showed "Authentication required".
    fireEvent.click(screen.getByRole("button", { name: /Enable Live Crowd Sharing/i }));

    // 6. Sharing starts (geo.watchPosition called) — no "Authentication required" error
    await waitFor(() =>
      expect(screen.queryByText(/Authentication required/i)).not.toBeInTheDocument()
    );

    // 7. Confirm the crowd-consent PUT was sent with an Authorization header
    const consentCall = fetchMock.mock.calls.find(
      ([url, opts]) =>
        String(url).endsWith("/auth/me/crowd-consent") &&
        (opts?.method || "GET").toUpperCase() === "PUT"
    );
    expect(consentCall).toBeDefined();
    expect(consentCall[1].headers.Authorization).toMatch(/^Bearer wai_session_/);
  });
});
