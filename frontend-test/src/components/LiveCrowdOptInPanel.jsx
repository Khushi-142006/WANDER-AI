import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  fetchLiveCrowdAggregates,
  postLiveCrowdContribute,
  postLiveCrowdEndSession,
} from "../services/api";

const SESSION_KEY = "wander_ai_live_crowd_session_v1";
const TAB_LOCK_KEY = "wander_ai_live_crowd_leader_v1";

function createRandomSessionId() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `wai-${crypto.randomUUID()}`;
  }
  const rand = Math.random().toString(36).slice(2) + Date.now().toString(36);
  return `wai-${rand}`;
}

export function useOptInLiveCrowd({ isAuthenticated = true } = {}) {
  const [sharingActive, setSharingActive] = useState(false);
  const [sessionId, setSessionId] = useState(null);
  const [statusMessage, setStatusMessage] = useState("");
  const [errorMsg, setErrorMsg] = useState("");
  const [accuracyMeters, setAccuracyMeters] = useState(null);
  const [lastUpdatedAt, setLastUpdatedAt] = useState(null);
  const [assignedVenueName, setAssignedVenueName] = useState(null);
  const [aggregatesById, setAggregatesById] = useState({});
  const [aggregateSummary, setAggregateSummary] = useState(null);

  const watchIdRef = useRef(null);
  const lastSendMsRef = useRef(0);
  const sessionRef = useRef(null);
  const tabIdRef = useRef(createRandomSessionId());

  const refreshAggregates = useCallback(async () => {
    try {
      const res = await fetchLiveCrowdAggregates();
      const map = {};
      for (const item of res.destinations || []) {
        map[item.venue_id] = item;
      }
      setAggregatesById(map);
      setAggregateSummary(res);
    } catch {
      // keep existing aggregates silently on transient error
    }
  }, []);

  useEffect(() => {
    refreshAggregates();
    const poll = setInterval(refreshAggregates, 25000);
    return () => clearInterval(poll);
  }, [refreshAggregates]);

  const stopSharing = useCallback(async () => {
    if (watchIdRef.current !== null && navigator.geolocation) {
      navigator.geolocation.clearWatch(watchIdRef.current);
      watchIdRef.current = null;
    }
    const sid = sessionRef.current;
    sessionRef.current = null;
    setSharingActive(false);
    setSessionId(null);
    setAssignedVenueName(null);
    setAccuracyMeters(null);
    setStatusMessage("Location sharing stopped. Active session cleared.");
    setErrorMsg("");

    try {
      window.localStorage.removeItem(SESSION_KEY);
      const leader = window.localStorage.getItem(TAB_LOCK_KEY);
      if (leader && leader.startsWith(tabIdRef.current)) {
        window.localStorage.removeItem(TAB_LOCK_KEY);
      }
    } catch {
      // ignore storage failure
    }

    if (sid) {
      try {
        await postLiveCrowdEndSession(sid);
      } catch {
        // best-effort teardown
      }
    }
    refreshAggregates();
  }, [refreshAggregates]);

  useEffect(() => {
    function handlePageHide() {
      if (watchIdRef.current !== null && navigator.geolocation) {
        navigator.geolocation.clearWatch(watchIdRef.current);
        watchIdRef.current = null;
      }
      if (sessionRef.current) {
        try {
          postLiveCrowdEndSession(sessionRef.current);
        } catch {
          // ignore on unload
        }
      }
    }
    window.addEventListener("pagehide", handlePageHide);
    return () => {
      window.removeEventListener("pagehide", handlePageHide);
      if (watchIdRef.current !== null && navigator.geolocation) {
        navigator.geolocation.clearWatch(watchIdRef.current);
      }
    };
  }, []);

  const startSharing = useCallback(() => {
    setErrorMsg("");
    if (!isAuthenticated) {
      setErrorMsg("Please sign in to participate in opt-in live crowd estimation.");
      return;
    }
    if (typeof navigator === "undefined" || !navigator.geolocation) {
      setErrorMsg("Geolocation is unavailable in this browser.");
      return;
    }

    // Reuse an active session across same-browser tabs to avoid duplicate participant counting
    let sid = null;
    try {
      sid = window.localStorage.getItem(SESSION_KEY);
    } catch {
      sid = null;
    }
    if (!sid) {
      sid = createRandomSessionId();
      try {
        window.localStorage.setItem(SESSION_KEY, sid);
      } catch {
        // ignore storage error
      }
    }

    sessionRef.current = sid;
    setSessionId(sid);
    setSharingActive(true);
    setStatusMessage("Requesting GPS permission to start opt-in sharing...");

    const watchId = navigator.geolocation.watchPosition(
      async (pos) => {
        const { latitude, longitude, accuracy } = pos.coords;
        setAccuracyMeters(Math.round(accuracy || 0));

        // Cross-tab leader election to avoid duplicate rapid updates across multiple open tabs
        try {
          const nowMs = Date.now();
          const rawLock = window.localStorage.getItem(TAB_LOCK_KEY);
          if (rawLock) {
            const [owner, tsStr] = rawLock.split("|");
            if (owner !== tabIdRef.current && nowMs - Number(tsStr) < 12000) {
              setStatusMessage(
                "Active session synced with another open WANDER-AI tab (deduplicated)."
              );
              return;
            }
          }
          window.localStorage.setItem(
            TAB_LOCK_KEY,
            `${tabIdRef.current}|${nowMs}`
          );
        } catch {
          // proceed cleanly if localStorage is restricted
        }

        const nowMs = Date.now();
        if (nowMs - lastSendMsRef.current < 4000) {
          return;
        }
        lastSendMsRef.current = nowMs;

        try {
          const res = await postLiveCrowdContribute({
            session_id: sid,
            latitude,
            longitude,
            accuracy_meters: accuracy > 0 ? accuracy : 25,
            timestamp: new Date(pos.timestamp || Date.now()).toISOString(),
          });
          setLastUpdatedAt(new Date().toISOString());
          setAssignedVenueName(res.assigned_venue_name || null);
          setStatusMessage(res.message || "Opt-in location contribution active.");
          setErrorMsg("");
          refreshAggregates();
        } catch (err) {
          setErrorMsg(
            err.message || "Unable to deliver opt-in location update."
          );
        }
      },
      (geoErr) => {
        if (geoErr.code === 1) {
          setErrorMsg(
            "Location permission was denied. No location updates are being collected."
          );
        } else if (geoErr.code === 2) {
          setErrorMsg("Current location is unavailable right now.");
        } else {
          setErrorMsg("Location lookup timed out.");
        }
        stopSharing();
      },
      {
        enableHighAccuracy: true,
        maximumAge: 5000,
        timeout: 12000,
      }
    );

    watchIdRef.current = watchId;
  }, [isAuthenticated, refreshAggregates, stopSharing]);

  return {
    sharingActive,
    sessionId,
    statusMessage,
    errorMsg,
    accuracyMeters,
    lastUpdatedAt,
    assignedVenueName,
    aggregatesById,
    aggregateSummary,
    startSharing,
    stopSharing,
    refreshAggregates,
  };
}

export default function LiveCrowdOptInPanel({ liveState, venueId = null, compact = false }) {
  const {
    sharingActive,
    statusMessage,
    errorMsg,
    accuracyMeters,
    lastUpdatedAt,
    assignedVenueName,
    aggregatesById,
    startSharing,
    stopSharing,
  } = liveState;

  const venueAgg = venueId ? aggregatesById?.[venueId] : null;

  return (
    <div className={`live-crowd-optin-card ${compact ? "compact" : ""}`}>
      <div className="live-crowd-optin-top">
        <div>
          <div className="live-crowd-optin-title-row">
            <strong>Contribute to Live Crowd Estimation</strong>
            <span
              className={`live-crowd-status-pill ${
                sharingActive ? "active" : "inactive"
              }`}
            >
              {sharingActive ? "Sharing Active (GPS)" : "Opt-In Off"}
            </span>
          </div>
          <p className="live-crowd-optin-copy">
            Allow WANDER-AI to use your location while you are actively using
            this feature to estimate participating visitor density at nearby
            destinations.
          </p>
        </div>

        <div className="live-crowd-optin-actions">
          {!sharingActive ? (
            <button
              type="button"
              className="btn-outline-subtle live-optin-start-btn"
              onClick={startSharing}
            >
              Contribute to Live Crowd Estimation
            </button>
          ) : (
            <button
              type="button"
              className="btn-outline-subtle live-optin-stop-btn"
              onClick={stopSharing}
            >
              Stop Sharing
            </button>
          )}
        </div>
      </div>

      {venueAgg && (
        <div className="live-crowd-venue-readout">
          <div className="live-crowd-metric-item">
            <span>Participating Devices (Opt-In Only):</span>
            <strong>{venueAgg.active_participating_devices}</strong>
          </div>
          <div className="live-crowd-metric-item">
            <span>Participating Density:</span>
            <strong>{venueAgg.crowd_density_classification}</strong>
          </div>
          <div className="live-crowd-metric-item">
            <span>Boundary Type:</span>
            <strong>
              {venueAgg.geofence_boundary_type === "verified_polygon"
                ? "Verified GeoJSON boundary"
                : venueAgg.geofence_boundary_type === "approximate_radius"
                ? `Approximate radius (~${venueAgg.approximate_radius_meters}m)`
                : "Coordinates unverified"}
            </strong>
          </div>
          <div className="live-crowd-metric-item">
            <span>Last Updated:</span>
            <strong>
              {venueAgg.last_updated_at_ist
                ? new Date(venueAgg.last_updated_at_ist).toLocaleTimeString("en-IN", {
                    hour: "2-digit",
                    minute: "2-digit",
                    hour12: true,
                  }) + " IST"
                : "No recent updates"}
            </strong>
          </div>
          <p className="live-crowd-disclaimer">
            Only consenting WANDER-AI participants contribute · Does not represent
            total visitors · Separate from historical predictions.
          </p>
        </div>
      )}

      {(sharingActive || statusMessage || errorMsg) && (
        <div className="live-crowd-feedback-strip">
          {sharingActive && (
            <span className="live-crowd-meta-pill">
              GPS Accuracy: {accuracyMeters !== null ? `±${accuracyMeters}m` : "Locating..."}
              {assignedVenueName ? ` · Assigned: ${assignedVenueName}` : ""}
              {lastUpdatedAt
                ? ` · Updated ${new Date(lastUpdatedAt).toLocaleTimeString("en-IN", {
                    hour: "2-digit",
                    minute: "2-digit",
                    hour12: true,
                  })}`
                : ""}
            </span>
          )}
          {statusMessage && !errorMsg && (
            <span className="live-crowd-status-text">{statusMessage}</span>
          )}
          {errorMsg && (
            <span className="live-crowd-error-text" role="alert">
              {errorMsg}
            </span>
          )}
        </div>
      )}
    </div>
  );
}
