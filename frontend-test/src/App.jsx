import { useEffect, useState } from "react";
import "./App.css";
import {
  API_BASE_URL,
  BELAGAVI_INTEREST_SUGGESTIONS,
  BELAGAVI_OFFERING_IDS,
  SAMPLE_INTEREST_SUGGESTIONS,
  SAMPLE_OFFERING_IDS,
} from "./constants/plannerConfig";
import {
  fetchHealth,
  fetchLegacyActivities,
  postIndiaHeatmap,
  postLegacyRecommendations,
  postVenueDiscovery,
} from "./services/api";
import {
  hasActivityKeywordWithoutPlace,
  parseCommaList,
} from "./utils/formatters";
import { parseQuickDiscoveryPrompt } from "./utils/promptParser";
import Navbar from "./components/Navbar";
import LandingHome from "./components/LandingHome";
import CustomizeDrawer from "./components/CustomizeDrawer";
import ResultsSection from "./components/ResultsSection";
import VenueDetailModal from "./components/VenueDetailModal";
import {
  AboutAndDemosView,
  MyDiscoveriesView,
} from "./components/DiscoveriesAndAbout";

const SAVED_STORAGE_KEY = "wander_ai_saved_discoveries_v1";

function loadInitialSaved() {
  try {
    const raw = window.localStorage.getItem(SAVED_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function App() {
  const [activeView, setActiveView] = useState("explore");
  const [discoveryMode, setDiscoveryMode] = useState("belagavi-preview");
  const [showCustomize, setShowCustomize] = useState(false);
  const [quickPrompt, setQuickPrompt] = useState("");
  const [selectedVisualInterest, setSelectedVisualInterest] = useState(null);
  const [selectedVenueId, setSelectedVenueId] = useState(null);
  const [detailModalTarget, setDetailModalTarget] = useState(null);

  const [savedRecommendations, setSavedRecommendations] =
    useState(loadInitialSaved);

  const [healthState, setHealthState] = useState({
    loading: true,
    ok: false,
    data: null,
    error: null,
  });

  // Venue Discovery State (Belagavi Preview default; Sample Demo in About -> Sample Venues)
  const [vLocation, setVLocation] = useState("Belagavi");
  const [useCoordinates, setUseCoordinates] = useState(false);
  const [latitude, setLatitude] = useState("");
  const [longitude, setLongitude] = useState("");
  const [coordsVerified, setCoordsVerified] = useState(false);
  const [gpsStatusMsg, setGpsStatusMsg] = useState(null);
  const [gpsLoading, setGpsLoading] = useState(false);
  const [vAvailableTime, setVAvailableTime] = useState("180");
  const [vBudget, setVBudget] = useState("500");
  const [vGroupSize, setVGroupSize] = useState("2");
  const [vMaxDistance, setVMaxDistance] = useState("15");
  const [vInterestsText, setVInterestsText] = useState("");
  const [vPreferredCategories, setVPreferredCategories] = useState([]);
  const [vSurpriseMe, setVSurpriseMe] = useState(false);
  const [vWeatherCondition, setVWeatherCondition] = useState("");
  const [vExperiencePreference, setVExperiencePreference] = useState("");
  const [vDepartureMode, setVDepartureMode] = useState("now");
  const [vCustomDeparture, setVCustomDeparture] = useState("");
  const [vSelectedOfferingsText, setVSelectedOfferingsText] = useState("");
  const [vIncludeUnknownPrices, setVIncludeUnknownPrices] = useState(true);
  const [vFacilityFilters, setVFacilityFilters] = useState({
    pet_friendly: null,
    wheelchair_accessible: null,
    parking_available: null,
    wifi_available: null,
    outdoor_seating: null,
  });

  const [vLoading, setVLoading] = useState(false);
  const [vValidationError, setVValidationError] = useState(null);
  const [vApiError, setVApiError] = useState(null);
  const [vResponse, setVResponse] = useState(null);
  const [syntheticPreview, setSyntheticPreview] = useState(false);
  const [travelDate, setTravelDate] = useState(() => {
    const d = new Date();
    const yyyy = d.getFullYear();
    const mm = String(d.getMonth() + 1).padStart(2, "0");
    const dd = String(d.getDate()).padStart(2, "0");
    return `${yyyy}-${mm}-${dd}`;
  });
  const [visitingHour, setVisitingHour] = useState(11);

  // Legacy POST /recommendations state
  const [legacyLocation, setLegacyLocation] = useState("Sample City Center");
  const [legacyTime, setLegacyTime] = useState("120");
  const [legacyBudget, setLegacyBudget] = useState("700");
  const [legacyGroupSize, setLegacyGroupSize] = useState("2");
  const [legacyInterestsText, setLegacyInterestsText] = useState("art, crafts");
  const [legacyCategories, setLegacyCategories] = useState([]);
  const [legacyMaxDistance, setLegacyMaxDistance] = useState("15");
  const [legacyWeather, setLegacyWeather] = useState("");
  const [legacyLoading, setLegacyLoading] = useState(false);
  const [legacyValidationError, setLegacyValidationError] = useState(null);
  const [legacyApiError, setLegacyApiError] = useState(null);
  const [legacyResponse, setLegacyResponse] = useState(null);

  // Legacy GET /activities state
  const [actCategoryFilter, setActCategoryFilter] = useState("");
  const [actInterestFilter, setActInterestFilter] = useState("");
  const [actLoading, setActLoading] = useState(false);
  const [actError, setActError] = useState(null);
  const [actResponse, setActResponse] = useState(null);

  const isBelagaviTab = discoveryMode === "belagavi-preview";

  async function checkHealth() {
    setHealthState((prev) => ({ ...prev, loading: true, error: null }));
    try {
      const data = await fetchHealth();
      setHealthState({ loading: false, ok: true, data, error: null });
    } catch (err) {
      setHealthState({
        loading: false,
        ok: false,
        data: null,
        error: err.message || "Unable to reach backend /health endpoint.",
      });
    }
  }

  useEffect(() => {
    checkHealth();
  }, []);

  useEffect(() => {
    if (
      typeof navigator === "undefined" ||
      !navigator.permissions?.query ||
      !navigator.geolocation
    ) {
      return;
    }
    let cancelled = false;
    navigator.permissions
      .query({ name: "geolocation" })
      .then((permStatus) => {
        if (cancelled) return;
        if (permStatus.state === "granted") {
          handleUseBrowserGps();
        } else if (permStatus.state === "denied") {
          setGpsStatusMsg(
            "Location permission denied — using manual locality."
          );
        }
      })
      .catch(() => {
        // Ignore browsers where permissions query for geolocation is unsupported
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    try {
      window.localStorage.setItem(
        SAVED_STORAGE_KEY,
        JSON.stringify(savedRecommendations)
      );
    } catch {
      // ignore storage limits cleanly
    }
  }, [savedRecommendations]);

  function switchDiscoveryMode(nextMode) {
    setDiscoveryMode(nextMode);
    setSelectedVisualInterest(null);
    setGpsStatusMsg(null);
    setUseCoordinates(false);
    setLatitude("");
    setLongitude("");
    setCoordsVerified(false);
    setVPreferredCategories([]);
    setVSurpriseMe(false);
    setVWeatherCondition("");
    setVExperiencePreference("");
    setVDepartureMode("now");
    setVCustomDeparture("");
    setVSelectedOfferingsText("");
    setVFacilityFilters({
      pet_friendly: null,
      wheelchair_accessible: null,
      parking_available: null,
      wifi_available: null,
      outdoor_seating: null,
    });
    setVResponse(null);
    setVValidationError(null);
    setVApiError(null);
    setSelectedVenueId(null);
    setDetailModalTarget(null);

    if (nextMode === "belagavi-preview") {
      setVLocation("Belagavi");
      setVAvailableTime("180");
      setVBudget("500");
      setVGroupSize("2");
      setVMaxDistance("15");
      setVInterestsText("");
      setVIncludeUnknownPrices(true);
    } else {
      setVLocation("Sample Central Zone");
      setVAvailableTime("120");
      setVBudget("500");
      setVGroupSize("2");
      setVMaxDistance("15");
      setVInterestsText("board games, coffee");
      setVIncludeUnknownPrices(false);
    }
  }

  function handleNavigate(view) {
    if (view === "explore" && discoveryMode !== "belagavi-preview") {
      switchDiscoveryMode("belagavi-preview");
    }
    setActiveView(view);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function toggleListItem(setter, value) {
    setter((prev) =>
      prev.includes(value)
        ? prev.filter((item) => item !== value)
        : [...prev, value]
    );
  }

  function toggleCommaTag(currentText, setter, tag, lowercase = false) {
    const current = parseCommaList(currentText, lowercase);
    const normalized = lowercase ? tag.toLowerCase() : tag;
    const updated = current.includes(normalized)
      ? current.filter((item) => item !== normalized)
      : [...current, normalized];
    setter(updated.join(", "));
  }

  function setFacilityFilter(key, rawValue) {
    let parsed = null;
    if (rawValue === "true") parsed = true;
    if (rawValue === "false") parsed = false;
    setVFacilityFilters((prev) => ({ ...prev, [key]: parsed }));
  }

  function validateVenueForm(locVal, timeVal, budgetVal, groupVal, distVal) {
    if (locVal.trim().length < 2) {
      return "Starting location must contain at least 2 characters.";
    }
    if (useCoordinates) {
      const lat = Number(latitude);
      const lon = Number(longitude);
      if (
        latitude.trim() === "" ||
        longitude.trim() === "" ||
        Number.isNaN(lat) ||
        Number.isNaN(lon) ||
        lat < -90 ||
        lat > 90 ||
        lon < -180 ||
        lon > 180
      ) {
        return "Valid latitude (-90 to 90) and longitude (-180 to 180) are required when coordinates are enabled.";
      }
    }
    const parsedTime = Number(timeVal);
    if (!Number.isInteger(parsedTime) || parsedTime < 1 || parsedTime > 1440) {
      return "Available time must be a whole number between 1 and 1440 minutes.";
    }
    const parsedBudget = Number(budgetVal);
    if (budgetVal.trim() === "" || Number.isNaN(parsedBudget) || parsedBudget < 0) {
      return "Budget per person must be 0 or greater.";
    }
    const parsedGroup = Number(groupVal);
    if (!Number.isInteger(parsedGroup) || parsedGroup < 1 || parsedGroup > 50) {
      return "Group size must be between 1 and 50 people.";
    }
    const parsedDist = Number(distVal);
    if (Number.isNaN(parsedDist) || parsedDist <= 0 || parsedDist > 200) {
      return "Travel radius must be between 0.1 and 200 km.";
    }
    return null;
  }

  async function submitVenueQuery(overrides = {}) {
    if (vLoading) return;
    setVValidationError(null);
    setVApiError(null);

    const effMode = overrides.mode ?? discoveryMode;
    const effLocation = overrides.location ?? vLocation;
    const effTime = overrides.availableTime ?? vAvailableTime;
    const effBudget = overrides.budget ?? vBudget;
    const effMaxDist = overrides.maxDistance ?? vMaxDistance;
    const effInterestsText = overrides.interestsText ?? vInterestsText;
    const effCategories = overrides.preferredCategories ?? vPreferredCategories;
    const effSurpriseMe =
      overrides.surpriseMe !== undefined ? overrides.surpriseMe : vSurpriseMe;
    const effExperience =
      overrides.experiencePreference !== undefined
        ? overrides.experiencePreference
        : vExperiencePreference;
    const effOfferingsText =
      overrides.selectedOfferingsText ?? vSelectedOfferingsText;
    const effSynthetic =
      overrides.syntheticPreview !== undefined
        ? overrides.syntheticPreview
        : syntheticPreview;

    const validationIssue = validateVenueForm(
      effLocation,
      effTime,
      effBudget,
      vGroupSize,
      effMaxDist
    );
    if (validationIssue) {
      setVResponse(null);
      setVValidationError(validationIssue);
      return;
    }

    const usePayloadCoords = overrides.overrideCoordinatesNull
      ? false
      : useCoordinates;

    const belagaviScopeTerms = [
      "belagavi",
      "belgaum",
      "tilakwadi",
      "hindwadi",
      "sadashiv",
      "khade bazar",
      "gokak",
      "kittur",
      "saundatti",
      "savadatti",
      "khanapur",
      "desur",
      "rakkasakoppa",
      "yellur",
      "bhimgad",
      "camp",
      "shahapur",
      "vadgaon",
    ];
    const locLower = effLocation.trim().toLowerCase();
    const isBelagaviLocality =
      usePayloadCoords ||
      belagaviScopeTerms.some((term) => locLower.includes(term));

    const useIndiaHeatmapEndpoint =
      effMode === "belagavi-preview" && (!isBelagaviLocality || effSynthetic);

    const endpointPath =
      effMode === "belagavi-preview"
        ? "/belagavi-preview-recommendations"
        : "/venue-recommendations";

    const payload = {
      location: effLocation.trim(),
      coordinates: usePayloadCoords
        ? {
            latitude: Number(latitude),
            longitude: Number(longitude),
            is_verified: coordsVerified,
          }
        : null,
      available_time_minutes: Number(effTime),
      budget: effBudget.trim(),
      group_size: Number(vGroupSize),
      interests: parseCommaList(effInterestsText, true),
      preferred_categories: effSurpriseMe ? [] : effCategories,
      surprise_me: effSurpriseMe,
      selected_offering_ids: parseCommaList(effOfferingsText, false),
      facility_filters: vFacilityFilters,
      max_distance_km: Number(effMaxDist),
      weather_condition: vWeatherCondition || null,
      include_unknown_prices: vIncludeUnknownPrices,
      experience_preference: (effExperience || "").trim() || null,
      departure_time:
        vDepartureMode === "custom" && vCustomDeparture.trim()
          ? vCustomDeparture.trim()
          : "now",
    };

    setVLoading(true);
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 45000);
    try {
      const data = useIndiaHeatmapEndpoint
        ? await postIndiaHeatmap(
            {
              destination: effLocation.trim(),
              date: travelDate,
              hour: visitingHour,
              preferred_categories: effSurpriseMe ? [] : effCategories,
              interests: parseCommaList(effInterestsText, true),
              include_synthetic_preview: Boolean(effSynthetic),
            },
            controller.signal
          )
        : await postVenueDiscovery(
            endpointPath,
            payload,
            controller.signal
          );
      setVResponse(data);
      const focusId = overrides.focusVenueId || null;
      const focusRec = focusId
        ? (data.recommendations || []).find((r) => r.venue?.id === focusId)
        : null;
      const firstMapped = (data.recommendations || []).find(
        (r) =>
          r.venue?.coordinates &&
          typeof r.venue.coordinates.latitude === "number"
      );
      if (focusRec) {
        setSelectedVenueId(focusRec.venue.id);
        setDetailModalTarget({ source: "explore", venueId: focusRec.venue.id });
        setTimeout(() => {
          const el = document.getElementById(`venue-${focusRec.venue.id}`);
          if (el) {
            el.scrollIntoView({ behavior: "smooth", block: "start" });
          }
        }, 80);
      } else {
        setDetailModalTarget(null);
        setSelectedVenueId(firstMapped ? firstMapped.venue.id : null);
        setTimeout(() => {
          const resultsEl = document.querySelector(".results-workspace");
          if (resultsEl) {
            resultsEl.scrollIntoView({ behavior: "smooth", block: "start" });
          }
        }, 80);
      }
    } catch (err) {
      setVResponse(null);
      if (err.name === "AbortError") {
        setVApiError(
          "Request timed out while waiting for the backend (45s limit). Try narrowing your radius or filters."
        );
      } else {
        setVApiError(
          err.message ||
            "We could not reach the recommendation service right now. Please try again in a moment."
        );
      }
    } finally {
      clearTimeout(timeoutId);
      setVLoading(false);
    }
  }

  async function handleExploreNow(event) {
    if (event) event.preventDefault();
    const parsed = parseQuickDiscoveryPrompt(quickPrompt);
    const nextLocation = parsed.location ?? vLocation;
    const nextInterests =
      parsed.interests !== undefined ? parsed.interests : vInterestsText;
    const nextTime = parsed.availableTime ?? vAvailableTime;
    const nextDist = parsed.maxDistance ?? vMaxDistance;
    const nextExp =
      parsed.experiencePreference !== undefined
        ? parsed.experiencePreference
        : vExperiencePreference;

    if (parsed.location) {
      setVLocation(parsed.location);
      if (useCoordinates || latitude || longitude) {
        setUseCoordinates(false);
        setLatitude("");
        setLongitude("");
        setCoordsVerified(false);
        setGpsStatusMsg(null);
      }
    }
    if (parsed.interests !== undefined) setVInterestsText(parsed.interests);
    if (parsed.availableTime) setVAvailableTime(parsed.availableTime);
    if (parsed.maxDistance) setVMaxDistance(parsed.maxDistance);
    if (parsed.experiencePreference !== undefined) {
      setVExperiencePreference(parsed.experiencePreference);
    }

    setVSurpriseMe(false);
    await submitVenueQuery({
      mode: "belagavi-preview",
      location: nextLocation,
      interestsText: nextInterests,
      availableTime: nextTime,
      maxDistance: nextDist,
      experiencePreference: nextExp,
      surpriseMe: false,
      overrideCoordinatesNull: Boolean(parsed.location),
    });
  }

  async function handleSelectVisualInterest(option) {
    const togglingOff = selectedVisualInterest === option.id;
    if (togglingOff) {
      setSelectedVisualInterest(null);
      setVPreferredCategories([]);
      setVInterestsText("");
      setVSurpriseMe(false);
      await submitVenueQuery({
        mode: "belagavi-preview",
        preferredCategories: [],
        interestsText: "",
        surpriseMe: false,
      });
      return;
    }

    setSelectedVisualInterest(option.id);
    setQuickPrompt("");
    const nextCategories = [option.category];
    const nextInterests = option.interestTags.join(", ");
    setVPreferredCategories(nextCategories);
    setVInterestsText(nextInterests);
    setVSurpriseMe(false);

    await submitVenueQuery({
      mode: "belagavi-preview",
      preferredCategories: nextCategories,
      interestsText: nextInterests,
      surpriseMe: false,
    });
  }

  async function handleSelectFeaturedDestination(dest) {
    const currentDist = Number(vMaxDistance) || 15;
    const nextDist = String(Math.max(currentDist, dest.minDistanceKm || 15));
    const nextCategories = [dest.category];

    setSelectedVisualInterest(dest.visualInterestId || null);
    setQuickPrompt("");
    if (dest.locationOverride) {
      setVLocation(dest.locationOverride);
    }
    setVPreferredCategories(nextCategories);
    setVInterestsText(dest.interestsText);
    setVMaxDistance(nextDist);
    setVSurpriseMe(false);

    await submitVenueQuery({
      mode: "belagavi-preview",
      location: dest.locationOverride || vLocation,
      preferredCategories: nextCategories,
      interestsText: dest.interestsText,
      maxDistance: nextDist,
      surpriseMe: false,
      focusVenueId: dest.venueId || null,
      overrideCoordinatesNull: Boolean(dest.locationOverride),
    });
  }

  async function handleExploreEverything() {
    setSelectedVisualInterest(null);
    setQuickPrompt("");
    setVPreferredCategories([]);
    setVInterestsText("");
    setVSurpriseMe(true);
    await submitVenueQuery({
      mode: "belagavi-preview",
      preferredCategories: [],
      interestsText: "",
      surpriseMe: true,
    });
  }

  function handleUseBrowserGps() {
    setGpsStatusMsg(null);
    if (!navigator.geolocation) {
      setGpsStatusMsg(
        "Browser GPS unavailable here. Enter a Belagavi locality or open Customize for manual coordinates."
      );
      return;
    }
    setGpsLoading(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const latFixed = pos.coords.latitude.toFixed(6);
        const lonFixed = pos.coords.longitude.toFixed(6);
        const acc =
          typeof pos.coords.accuracy === "number"
            ? ` (±${Math.round(pos.coords.accuracy)}m)`
            : "";
        setUseCoordinates(true);
        setLatitude(latFixed);
        setLongitude(lonFixed);
        setCoordsVerified(true);
        setGpsLoading(false);
        setGpsStatusMsg(`GPS active: ${latFixed}, ${lonFixed}${acc}`);
      },
      (geoErr) => {
        setGpsLoading(false);
        if (geoErr && geoErr.code === 1) {
          setGpsStatusMsg(
            "GPS permission denied. Type a Belagavi locality (e.g. Tilakwadi) or enter manual coordinates in Customize."
          );
        } else if (geoErr && geoErr.code === 3) {
          setGpsStatusMsg(
            "GPS request timed out. You can still search with a Belagavi area name."
          );
        } else {
          setGpsStatusMsg(
            "Could not detect GPS right now. Enter a Belagavi area name instead."
          );
        }
      },
      { enableHighAccuracy: true, maximumAge: 60000, timeout: 10000 }
    );
  }

  function handleClearCoordinates() {
    setUseCoordinates(false);
    setLatitude("");
    setLongitude("");
    setCoordsVerified(false);
    setGpsStatusMsg(null);
  }

  function handleManualLocationChange(nextVal) {
    setVLocation(nextVal);
    if (useCoordinates || latitude || longitude) {
      setUseCoordinates(false);
      setLatitude("");
      setLongitude("");
      setCoordsVerified(false);
      setGpsStatusMsg(null);
    }
  }

  async function handleExploreNearSaved(areaLabel) {
    const cleanArea = (areaLabel || "").trim() || "Belagavi";
    setActiveView("explore");
    setDiscoveryMode("belagavi-preview");
    setShowCustomize(false);
    setSelectedVisualInterest(null);
    setQuickPrompt("");
    setVLocation(cleanArea);
    setUseCoordinates(false);
    setLatitude("");
    setLongitude("");
    setCoordsVerified(false);
    setGpsStatusMsg(null);
    setVPreferredCategories([]);
    setVInterestsText("");
    setVSurpriseMe(true);
    window.scrollTo({ top: 0, behavior: "smooth" });
    await submitVenueQuery({
      mode: "belagavi-preview",
      location: cleanArea,
      preferredCategories: [],
      interestsText: "",
      surpriseMe: true,
      overrideCoordinatesNull: true,
    });
  }

  async function handleApplyCustomize(event) {
    event.preventDefault();
    await submitVenueQuery();
  }

  async function handleToggleCardOffering(offeringId) {
    const current = parseCommaList(vSelectedOfferingsText, false);
    const updated = current.includes(offeringId)
      ? current.filter((item) => item !== offeringId)
      : [...current, offeringId];
    const nextText = updated.join(", ");
    setVSelectedOfferingsText(nextText);
    await submitVenueQuery({ selectedOfferingsText: nextText });
  }

  function handleToggleSaveVenue(rec) {
    setSavedRecommendations((prev) => {
      const exists = prev.some((item) => item.venue.id === rec.venue.id);
      if (exists) {
        return prev.filter((item) => item.venue.id !== rec.venue.id);
      }
      return [
        {
          ...rec,
          _savedOriginLabel: vResponse?.request_summary?.location || vLocation,
        },
        ...prev,
      ];
    });
  }

  async function handleLegacyRecommendations(event) {
    event.preventDefault();
    if (legacyLoading) return;
    setLegacyValidationError(null);
    setLegacyApiError(null);

    if (legacyLocation.trim().length < 2) {
      setLegacyResponse(null);
      setLegacyValidationError("Location must contain at least 2 characters.");
      return;
    }
    const parsedTime = Number(legacyTime);
    const parsedBudget = Number(legacyBudget);
    const parsedGroup = Number(legacyGroupSize);
    const parsedDist = Number(legacyMaxDistance);
    if (!Number.isInteger(parsedTime) || parsedTime < 1 || parsedTime > 1440) {
      setLegacyResponse(null);
      setLegacyValidationError(
        "Available time must be between 1 and 1440 minutes."
      );
      return;
    }
    if (Number.isNaN(parsedBudget) || parsedBudget < 0) {
      setLegacyResponse(null);
      setLegacyValidationError("Budget per person must be 0 or greater.");
      return;
    }
    if (!Number.isInteger(parsedGroup) || parsedGroup < 1 || parsedGroup > 50) {
      setLegacyResponse(null);
      setLegacyValidationError("Group size must be between 1 and 50.");
      return;
    }
    if (Number.isNaN(parsedDist) || parsedDist <= 0 || parsedDist > 200) {
      setLegacyResponse(null);
      setLegacyValidationError("Max distance must be between 0.1 and 200 km.");
      return;
    }

    const payload = {
      location: legacyLocation.trim(),
      available_time_minutes: parsedTime,
      budget: parsedBudget,
      group_size: parsedGroup,
      interests: parseCommaList(legacyInterestsText, true),
      preferred_categories: legacyCategories,
      max_distance_km: parsedDist,
      weather_condition: legacyWeather || null,
    };

    setLegacyLoading(true);
    try {
      const data = await postLegacyRecommendations(payload);
      setLegacyResponse(data);
    } catch (err) {
      setLegacyResponse(null);
      setLegacyApiError(
        err.message || "Failed to connect to FastAPI /recommendations."
      );
    } finally {
      setLegacyLoading(false);
    }
  }

  async function handleLoadActivities(event) {
    if (event) event.preventDefault();
    if (actLoading) return;
    setActError(null);
    setActLoading(true);
    try {
      const data = await fetchLegacyActivities({
        category: actCategoryFilter,
        interest: actInterestFilter,
      });
      setActResponse(data);
    } catch (err) {
      setActResponse(null);
      setActError(err.message || "Failed to load activities from backend.");
    } finally {
      setActLoading(false);
    }
  }

  const activeVenueInterests = parseCommaList(vInterestsText, true);
  const activeSelectedOfferings = parseCommaList(vSelectedOfferingsText, false);
  const activeLegacyInterests = parseCommaList(legacyInterestsText, true);
  const locationLooksLikeActivity = hasActivityKeywordWithoutPlace(vLocation);
  const shortTimeWarning =
    vAvailableTime.trim() !== "" &&
    Number(vAvailableTime) > 0 &&
    Number(vAvailableTime) < 15;

  const interestSuggestions = isBelagaviTab
    ? BELAGAVI_INTEREST_SUGGESTIONS
    : SAMPLE_INTEREST_SUGGESTIONS;
  const offeringPresets = isBelagaviTab
    ? BELAGAVI_OFFERING_IDS
    : SAMPLE_OFFERING_IDS;

  const zeroInterestOverlap =
    vResponse &&
    vResponse.total_matches > 0 &&
    vResponse.request_summary?.interests?.length > 0 &&
    vResponse.recommendations.every(
      (rec) => rec.interest_match_type === "general_fallback"
    );

  const savedVenueIds = new Set(savedRecommendations.map((r) => r.venue.id));

  const activeDetailRec = detailModalTarget
    ? detailModalTarget.source === "saved"
      ? savedRecommendations.find(
          (r) => r.venue?.id === detailModalTarget.venueId
        ) || null
      : (vResponse?.recommendations || []).find(
          (r) => r.venue?.id === detailModalTarget.venueId
        ) || null
    : null;

  function handleLocateFromModal(venueId) {
    setSelectedVenueId(venueId);
    setTimeout(() => {
      const targetId =
        typeof window !== "undefined" && window.innerWidth <= 1040
          ? "results-map-panel"
          : `venue-${venueId}`;
      const el = document.getElementById(targetId);
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "center" });
      }
    }, 60);
  }

  const sharedPlannerProps = {
    vLocation,
    setVLocation: handleManualLocationChange,
    locationLooksLikeActivity,
    useCoordinates,
    setUseCoordinates,
    latitude,
    setLatitude,
    longitude,
    setLongitude,
    coordsVerified,
    setCoordsVerified,
    gpsStatusMsg,
    gpsLoading,
    onUseBrowserGps: handleUseBrowserGps,
    onClearCoordinates: handleClearCoordinates,
    vAvailableTime,
    setVAvailableTime,
    shortTimeWarning,
    vBudget,
    setVBudget,
    vGroupSize,
    setVGroupSize,
    vMaxDistance,
    setVMaxDistance,
    vDepartureMode,
    setVDepartureMode,
    vCustomDeparture,
    setVCustomDeparture,
    vInterestsText,
    setVInterestsText,
    activeVenueInterests,
    interestSuggestions,
    onToggleCommaTag: toggleCommaTag,
    vPreferredCategories,
    setVPreferredCategories,
    onToggleListItem: toggleListItem,
    vSurpriseMe,
    setVSurpriseMe,
    vWeatherCondition,
    setVWeatherCondition,
    vExperiencePreference,
    setVExperiencePreference,
    vFacilityFilters,
    onSetFacilityFilter: setFacilityFilter,
    vSelectedOfferingsText,
    setVSelectedOfferingsText,
    activeSelectedOfferings,
    offeringPresets,
    vIncludeUnknownPrices,
    setVIncludeUnknownPrices,
    vLoading,
    onApply: handleApplyCustomize,
  };

  return (
    <div className="page-root">
      <Navbar
        activeView={activeView}
        onNavigate={handleNavigate}
        currentLocationLabel={vLocation}
        savedCount={savedRecommendations.length}
        useCoordinates={useCoordinates}
      />

      <main className="app-shell">
        {activeView === "explore" && (
          <div className="explore-stack">
            <LandingHome
              quickPrompt={quickPrompt}
              setQuickPrompt={setQuickPrompt}
              selectedVisualInterest={selectedVisualInterest}
              onSelectVisualInterest={handleSelectVisualInterest}
              onSelectFeaturedDestination={handleSelectFeaturedDestination}
              vLocation={vLocation}
              setVLocation={handleManualLocationChange}
              travelDate={travelDate}
              setTravelDate={setTravelDate}
              visitingHour={visitingHour}
              setVisitingHour={setVisitingHour}
              useCoordinates={useCoordinates}
              gpsLoading={gpsLoading}
              gpsStatusMsg={gpsStatusMsg}
              onUseBrowserGps={handleUseBrowserGps}
              onClearCoordinates={handleClearCoordinates}
              vLoading={vLoading}
              onExploreNow={handleExploreNow}
              onExploreEverything={handleExploreEverything}
              onToggleCustomize={() => setShowCustomize((prev) => !prev)}
              showCustomize={showCustomize}
            />

            {showCustomize && (
              <CustomizeDrawer
                {...sharedPlannerProps}
                isBelagaviTab
                onClose={() => setShowCustomize(false)}
              />
            )}

            {vValidationError && (
              <div className="alert error" role="alert">
                <strong>Please check inputs:</strong> {vValidationError}
              </div>
            )}

            {vApiError && (
              <div className="alert error" role="alert">
                <strong>Unable to load recommendations right now:</strong>{" "}
                {vApiError}
              </div>
            )}

            {vLoading && (
              <div className="loading-state" role="status">
                Finding matching Belagavi destinations and computing road route
                estimates...
              </div>
            )}

            {!vLoading && isBelagaviTab && (
              <ResultsSection
                vResponse={vResponse}
                zeroInterestOverlap={zeroInterestOverlap}
                activeSelectedOfferings={activeSelectedOfferings}
                onToggleCardOffering={handleToggleCardOffering}
                selectedVenueId={selectedVenueId}
                onSelectVenueId={setSelectedVenueId}
                onOpenDetails={(rec) =>
                  setDetailModalTarget({
                    source: "explore",
                    venueId: rec.venue.id,
                  })
                }
                savedVenueIds={savedVenueIds}
                onToggleSaveVenue={handleToggleSaveVenue}
                showMap
                onUseBrowserGps={handleUseBrowserGps}
                gpsLoading={gpsLoading}
                onToggleSyntheticPreview={async () => {
                  const next = !syntheticPreview;
                  setSyntheticPreview(next);
                  await submitVenueQuery({
                    mode: "belagavi-preview",
                    syntheticPreview: next,
                  });
                }}
              />
            )}
          </div>
        )}

        {activeView === "discoveries" && (
          <MyDiscoveriesView
            savedRecommendations={savedRecommendations}
            onToggleSaveVenue={handleToggleSaveVenue}
            onOpenSavedDetails={(rec) =>
              setDetailModalTarget({ source: "saved", venueId: rec.venue.id })
            }
            onExploreNearSaved={handleExploreNearSaved}
            onClearSaved={() => setSavedRecommendations([])}
            onBackToExplore={() => handleNavigate("explore")}
          />
        )}

        {activeView === "about" && (
          <AboutAndDemosView
            healthState={healthState}
            onRecheckHealth={checkHealth}
            demoProps={{
              onActivateSampleVenues: () =>
                switchDiscoveryMode("venue-recommendations"),
              vValidationError,
              vApiError,
              vLoading,
              vResponse,
              zeroInterestOverlap,
              activeSelectedOfferings,
              onToggleCardOffering: handleToggleCardOffering,
              selectedVenueId,
              onSelectVenueId: setSelectedVenueId,
              onOpenDetails: (rec) =>
                setDetailModalTarget({
                  source: "explore",
                  venueId: rec.venue.id,
                }),
              savedVenueIds,
              onToggleSaveVenue: handleToggleSaveVenue,
            }}
            sampleProps={sharedPlannerProps}
            legacyFinderProps={{
              legacyLocation,
              setLegacyLocation,
              legacyTime,
              setLegacyTime,
              legacyBudget,
              setLegacyBudget,
              legacyGroupSize,
              setLegacyGroupSize,
              legacyMaxDistance,
              setLegacyMaxDistance,
              legacyWeather,
              setLegacyWeather,
              legacyInterestsText,
              setLegacyInterestsText,
              activeLegacyInterests,
              onToggleCommaTag: toggleCommaTag,
              legacyCategories,
              setLegacyCategories,
              onToggleListItem: toggleListItem,
              legacyLoading,
              legacyValidationError,
              legacyApiError,
              legacyResponse,
              onSubmit: handleLegacyRecommendations,
            }}
            legacyDatasetProps={{
              actCategoryFilter,
              setActCategoryFilter,
              actInterestFilter,
              setActInterestFilter,
              actLoading,
              actError,
              actResponse,
              onSubmit: handleLoadActivities,
            }}
          />
        )}
      </main>

      <footer className="app-footer">
        <div className="footer-brand-col">
          <strong>WANDER-AI · The Living Atlas</strong>
          <p>
            Explore smarter across Belagavi, Karnataka &amp; India — context-aware
            discovery, verified provenance, and annual crowd intelligence.
          </p>
        </div>
        <div className="footer-links-col">
          <button
            type="button"
            className="footer-link-btn"
            onClick={() => handleNavigate("explore")}
          >
            Explore
          </button>
          <button
            type="button"
            className="footer-link-btn"
            onClick={() => handleNavigate("discoveries")}
          >
            My Discoveries ({savedRecommendations.length})
          </button>
          <button
            type="button"
            className="footer-link-btn"
            onClick={() => handleNavigate("about")}
          >
            About &amp; Provenance
          </button>
        </div>
        <div className="footer-meta-col">
          <span>
            OpenStreetMap · Geoapify Places · Ministry of Tourism &amp; ASI
            Annual Statistics
          </span>
          <span>
            Road route estimates &amp; annual crowd benchmarks are not live
            traffic or live sensor counts
          </span>
        </div>
      </footer>

      <VenueDetailModal
        rec={activeDetailRec}
        originLabel={
          detailModalTarget?.source === "saved"
            ? activeDetailRec?._savedOriginLabel || "Saved origin"
            : vResponse?.request_summary?.location || vLocation
        }
        activeSelectedOfferings={activeSelectedOfferings}
        onToggleOffering={
          detailModalTarget?.source === "saved" ? null : handleToggleCardOffering
        }
        isSaved={
          activeDetailRec ? savedVenueIds.has(activeDetailRec.venue.id) : false
        }
        onToggleSave={handleToggleSaveVenue}
        onLocateOnMap={
          detailModalTarget?.source === "saved" ? null : handleLocateFromModal
        }
        onClose={() => setDetailModalTarget(null)}
      />
    </div>
  );
}

export default App;
