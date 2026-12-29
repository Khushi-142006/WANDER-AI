import { afterEach, describe, expect, it, vi } from "vitest";

import { alignLoopbackApiBase, API_BASE_URL } from "../constants/plannerConfig";
import {
  clearSessionToken,
  fetchCurrentUser,
  loginUser,
  logoutUser,
  setSessionToken,
  updateCrowdConsent,
  updateUserLocation,
} from "../services/api";

describe("session cookie origin alignment", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    clearSessionToken();
  });

  it("rewrites a loopback API host so it matches the page host", () => {
    expect(alignLoopbackApiBase("http://127.0.0.1:8000", "localhost")).toBe(
      "http://localhost:8000"
    );
    expect(alignLoopbackApiBase("http://localhost:8000", "127.0.0.1")).toBe(
      "http://127.0.0.1:8000"
    );
    expect(alignLoopbackApiBase("http://localhost:8000/", "localhost")).toBe(
      "http://localhost:8000"
    );
    expect(alignLoopbackApiBase("http://127.0.0.1:8000", "127.0.0.1")).toBe(
      "http://127.0.0.1:8000"
    );
    expect(alignLoopbackApiBase("https://api.example.com", "localhost")).toBe(
      "https://api.example.com"
    );
    expect(alignLoopbackApiBase("http://127.0.0.1:8000", "app.example.com")).toBe(
      "http://127.0.0.1:8000"
    );
  });

  it("keeps the dev API on the same host as the page that stores the session cookie", () => {
    expect(new URL(API_BASE_URL).hostname).toBe(window.location.hostname);
    expect(["localhost", "127.0.0.1"]).toContain(window.location.hostname);
  });

  it("sends login, session, and crowd-consent requests with credentials to that host", async () => {
    const fetchMock = vi.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => ({
        token: "wai_test",
        session_active: true,
        user: { email: "a@example.com", crowd_consent_status: "accepted" },
      }),
    }));
    vi.stubGlobal("fetch", fetchMock);

    await loginUser({ email: "a@example.com", password: "Password123!" });
    await fetchCurrentUser();
    await updateCrowdConsent("accepted");

    expect(fetchMock).toHaveBeenCalledTimes(3);
    const paths = ["/auth/login", "/auth/me", "/auth/me/crowd-consent"];
    fetchMock.mock.calls.forEach((call, index) => {
      const [url, opts] = call;
      expect(opts.credentials).toBe("include");
      expect(new URL(url).hostname).toBe(window.location.hostname);
      expect(String(url).endsWith(paths[index])).toBe(true);
    });
    const loginInit = fetchMock.mock.calls[0][1];
    expect(loginInit.method).toBe("POST");
    expect(JSON.parse(loginInit.body)).toEqual({
      email: "a@example.com",
      password: "Password123!",
    });
    expect(loginInit.headers.Authorization).toBeUndefined();
  });

  it("sends Bearer token on /auth/me and crowd-consent after login stores token in memory", async () => {
    // Regression test for the core bug: browsers (especially Safari on localhost)
    // may not transmit HttpOnly session cookies reliably in cross-origin XHR requests.
    // After login, the raw token returned in the response body must be stored in memory
    // and sent as an Authorization header on every subsequent protected call.
    const fetchMock = vi.fn(async (url) => {
      const u = String(url);
      if (u.endsWith("/auth/login")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            token: "wai_regression_token_xyz",
            session_active: true,
            user: { email: "b@example.com", crowd_consent_status: "unset" },
          }),
        };
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({
          user: { email: "b@example.com", crowd_consent_status: "accepted" },
        }),
      };
    });
    vi.stubGlobal("fetch", fetchMock);

    // Before login: no Bearer token
    clearSessionToken();
    await fetchCurrentUser();
    const beforeAuth = fetchMock.mock.calls[0][1];
    expect(beforeAuth.headers.Authorization).toBeUndefined();

    fetchMock.mockClear();

    // Login stores token
    await loginUser({ email: "b@example.com", password: "Password123!" });

    // After login: /auth/me carries the Bearer token
    fetchMock.mockClear();
    await fetchCurrentUser();
    const afterAuthHeaders = fetchMock.mock.calls[0][1].headers;
    expect(afterAuthHeaders.Authorization).toBe("Bearer wai_regression_token_xyz");

    // updateUserLocation carries the Bearer token
    fetchMock.mockClear();
    await updateUserLocation({
      origin_label: "Test City",
      latitude: 15.8,
      longitude: 74.5,
      is_verified: false,
      source: "manual",
      onboarding_completed: true,
    });
    expect(fetchMock.mock.calls[0][1].headers.Authorization).toBe(
      "Bearer wai_regression_token_xyz"
    );

    // updateCrowdConsent carries the Bearer token
    fetchMock.mockClear();
    await updateCrowdConsent("accepted");
    expect(fetchMock.mock.calls[0][1].headers.Authorization).toBe(
      "Bearer wai_regression_token_xyz"
    );

    // logout clears the in-memory token and sends the final Bearer-authenticated request
    fetchMock.mockClear();
    fetchMock.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({ logged_out: true, session_revoked: true }),
    });
    await logoutUser();
    const logoutCall = fetchMock.mock.calls[0][1];
    expect(logoutCall.headers.Authorization).toBe("Bearer wai_regression_token_xyz");

    // After logout: token is cleared, no Bearer on subsequent calls
    fetchMock.mockClear();
    fetchMock.mockResolvedValueOnce({
      ok: false,
      status: 401,
      json: async () => ({ detail: "Authentication required." }),
    });
    const userAfterLogout = await fetchCurrentUser();
    expect(userAfterLogout).toBeNull();
    expect(fetchMock.mock.calls[0][1].headers.Authorization).toBeUndefined();
  });

  it("setSessionToken / clearSessionToken can be used independently by callers", async () => {
    const fetchMock = vi.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => ({ user: { email: "c@example.com" } }),
    }));
    vi.stubGlobal("fetch", fetchMock);

    clearSessionToken();
    await fetchCurrentUser();
    expect(fetchMock.mock.calls[0][1].headers.Authorization).toBeUndefined();

    setSessionToken("wai_external_token");
    fetchMock.mockClear();
    await fetchCurrentUser();
    expect(fetchMock.mock.calls[0][1].headers.Authorization).toBe(
      "Bearer wai_external_token"
    );

    clearSessionToken();
    fetchMock.mockClear();
    await fetchCurrentUser();
    expect(fetchMock.mock.calls[0][1].headers.Authorization).toBeUndefined();
  });
});
