import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { updateUserLocation } from "../services/api";

const DEFAULT_LOCATION_STATE = {
  originLabel: "Belagavi",
  coordinates: null,
  latitude: "",
  longitude: "",
  coordsVerified: false,
  useCoordinates: false,
  originSource: "unset",
  permissionState: "prompt",
  gpsLoading: false,
  gpsStatusMsg: null,
  gpsError: "",
  hydrateFromUser: () => {},
  clearLocationState: () => {},
  setManualOrigin: async () => ({ originLabel: "Belagavi", coordinates: null }),
  requestBrowserLocation: async () => ({ ok: false, reason: "no_provider" }),
  setGpsError: () => {},
  setGpsStatusMsg: () => {},
};

const LocationContext = createContext(DEFAULT_LOCATION_STATE);

export function LocationProvider({ children }) {
  const [originLabel, setOriginLabel] = useState("Belagavi");
  const [latitude, setLatitude] = useState("");
  const [longitude, setLongitude] = useState("");
  const [coordsVerified, setCoordsVerified] = useState(false);
  const [useCoordinates, setUseCoordinates] = useState(false);
  const [originSource, setOriginSource] = useState("unset");
  const [permissionState, setPermissionState] = useState("prompt");
  const [gpsLoading, setGpsLoading] = useState(false);
  const [gpsStatusMsg, setGpsStatusMsg] = useState(null);
  const [gpsError, setGpsError] = useState("");

  // Passive permission revocation detection (never auto-prompts geolocation)
  useEffect(() => {
    if (typeof navigator === "undefined" || !navigator.permissions?.query) {
      return undefined;
    }
    let active = true;
    let statusObj = null;
    navigator.permissions
      .query({ name: "geolocation" })
      .then((perm) => {
        if (!active) return;
        statusObj = perm;
        setPermissionState(perm.state || "prompt");
        perm.onchange = () => {
          const nextState = perm.state || "prompt";
          setPermissionState(nextState);
          if (nextState === "denied") {
            setUseCoordinates(false);
            setLatitude("");
            setLongitude("");
            setCoordsVerified(false);
            setGpsStatusMsg(
              "Browser location permission was denied or revoked."
            );
          }
        };
      })
      .catch(() => {});
    return () => {
      active = false;
      if (statusObj) statusObj.onchange = null;
    };
  }, []);

  const hydrateFromUser = useCallback((user, mode = "restore") => {
    if (!user) {
      setOriginLabel("Belagavi");
      setLatitude("");
      setLongitude("");
      setCoordsVerified(false);
      setUseCoordinates(false);
      setOriginSource("unset");
      setGpsStatusMsg(null);
      setGpsError("");
      return;
    }

    setOriginLabel(user.preferred_origin_label || "Belagavi");
    setOriginSource(user.preferred_origin_source || "unset");
    setGpsError("");

    if (user.preferred_origin_coordinates) {
      setLatitude(String(user.preferred_origin_coordinates.latitude));
      setLongitude(String(user.preferred_origin_coordinates.longitude));
      setCoordsVerified(Boolean(user.preferred_origin_coordinates.is_verified));
      setUseCoordinates(true);
      setGpsStatusMsg(
        mode === "restore"
          ? "Restored saved starting location"
          : "Loaded saved starting location"
      );
    } else {
      setUseCoordinates(false);
      setLatitude("");
      setLongitude("");
      setCoordsVerified(false);
      setGpsStatusMsg(
        user.preferred_origin_label && user.preferred_origin_label !== "Belagavi"
          ? `Using saved locality: ${user.preferred_origin_label}`
          : null
      );
    }
  }, []);

  const clearLocationState = useCallback(() => {
    setOriginLabel("Belagavi");
    setLatitude("");
    setLongitude("");
    setCoordsVerified(false);
    setUseCoordinates(false);
    setOriginSource("unset");
    setGpsLoading(false);
    setGpsStatusMsg(null);
    setGpsError("");
  }, []);

  const persistToBackend = useCallback(
    async ({
      label,
      coords,
      source,
      onboardingCompleted = true,
      onUserUpdated,
    }) => {
      try {
        const updated = await updateUserLocation({
          origin_label: label || null,
          latitude: coords ? Number(coords.latitude) : null,
          longitude: coords ? Number(coords.longitude) : null,
          is_verified: Boolean(coords?.is_verified),
          source,
          onboarding_completed: onboardingCompleted,
        });
        if (onUserUpdated && updated) {
          onUserUpdated(updated);
        }
        return updated;
      } catch {
        return null;
      }
    },
    []
  );

  const setManualOrigin = useCallback(
    async (
      nextVal,
      { persist = false, onboardingCompleted = true, onUserUpdated = null } = {}
    ) => {
      const text = nextVal ?? "";
      setOriginLabel(text);
      setUseCoordinates(false);
      setLatitude("");
      setLongitude("");
      setCoordsVerified(false);
      setOriginSource("manual");
      setGpsError("");
      const cleaned = text.trim();
      setGpsStatusMsg(
        cleaned && cleaned.toLowerCase() !== "belagavi"
          ? `Using starting locality: ${cleaned}`
          : null
      );
      if (persist && cleaned.length >= 2) {
        await persistToBackend({
          label: cleaned,
          coords: null,
          source: "manual",
          onboardingCompleted,
          onUserUpdated,
        });
      }
      return { originLabel: cleaned || text, coordinates: null };
    },
    [persistToBackend]
  );

  const requestBrowserLocation = useCallback(
    ({
      persist = false,
      onboardingCompleted = true,
      setOriginToGpsLabel = true,
      onUserUpdated = null,
    } = {}) =>
      new Promise((resolve) => {
        setGpsError("");
        setGpsStatusMsg(null);
        if (typeof navigator === "undefined" || !navigator.geolocation) {
          const msg =
            "Location access is unavailable in this browser. Enter your starting city or locality manually below.";
          setPermissionState("unavailable");
          setGpsError(msg);
          setGpsStatusMsg(msg);
          resolve({ ok: false, reason: "unavailable", error: msg });
          return;
        }

        setGpsLoading(true);
        navigator.geolocation.getCurrentPosition(
          async (pos) => {
            const latFixed = pos.coords.latitude.toFixed(6);
            const lonFixed = pos.coords.longitude.toFixed(6);
            const coordsObj = {
              latitude: Number(latFixed),
              longitude: Number(lonFixed),
              is_verified: true,
            };
            const acc =
              typeof pos.coords.accuracy === "number"
                ? ` (±${Math.round(pos.coords.accuracy)}m)`
                : "";
            setLatitude(latFixed);
            setLongitude(lonFixed);
            setCoordsVerified(true);
            setUseCoordinates(true);
            setOriginSource("gps");
            setPermissionState("granted");
            if (setOriginToGpsLabel) {
              setOriginLabel("Current GPS Location");
            }
            setGpsLoading(false);
            setGpsStatusMsg(
              `Verified browser GPS saved: ${latFixed}, ${lonFixed}${acc}`
            );

            if (persist) {
              await persistToBackend({
                label: "Current GPS Location",
                coords: coordsObj,
                source: "gps",
                onboardingCompleted,
                onUserUpdated,
              });
            }
            resolve({
              ok: true,
              originLabel: "Current GPS Location",
              coordinates: coordsObj,
            });
          },
          (geoErr) => {
            setGpsLoading(false);
            const denied = geoErr && geoErr.code === 1;
            const timedOut = geoErr && geoErr.code === 3;
            const msg = denied
              ? "Location permission was denied. Please enter your starting city or locality manually to continue."
              : timedOut
              ? "Location request timed out. You can enter your starting locality manually below."
              : "Unable to read your current GPS location. Please enter your starting locality manually below.";
            if (denied) {
              setPermissionState("denied");
            }
            setGpsError(msg);
            setGpsStatusMsg(msg);
            resolve({
              ok: false,
              reason: denied ? "denied" : timedOut ? "timeout" : "error",
              error: msg,
            });
          },
          { enableHighAccuracy: true, maximumAge: 60000, timeout: 10000 }
        );
      }),
    [persistToBackend]
  );

  const coordinates = useMemo(() => {
    if (!useCoordinates || !latitude || !longitude) return null;
    const latNum = Number(latitude);
    const lonNum = Number(longitude);
    if (!Number.isFinite(latNum) || !Number.isFinite(lonNum)) return null;
    return {
      latitude: latNum,
      longitude: lonNum,
      is_verified: Boolean(coordsVerified),
    };
  }, [useCoordinates, latitude, longitude, coordsVerified]);

  const value = useMemo(
    () => ({
      originLabel,
      coordinates,
      latitude,
      longitude,
      coordsVerified,
      useCoordinates,
      originSource,
      permissionState,
      gpsLoading,
      gpsStatusMsg,
      gpsError,
      hydrateFromUser,
      clearLocationState,
      setManualOrigin,
      requestBrowserLocation,
      setGpsError,
      setGpsStatusMsg,
    }),
    [
      originLabel,
      coordinates,
      latitude,
      longitude,
      coordsVerified,
      useCoordinates,
      originSource,
      permissionState,
      gpsLoading,
      gpsStatusMsg,
      gpsError,
      hydrateFromUser,
      clearLocationState,
      setManualOrigin,
      requestBrowserLocation,
    ]
  );

  return (
    <LocationContext.Provider value={value}>
      {children}
    </LocationContext.Provider>
  );
}

export function useGlobalLocation() {
  return useContext(LocationContext);
}
