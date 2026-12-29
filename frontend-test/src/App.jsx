import { useEffect, useState } from "react";
import "./App.css";
import {
  BELAGAVI_INTEREST_SUGGESTIONS,
  BELAGAVI_OFFERING_IDS,
  PLANNER_INTEREST_PILLS,
  SAMPLE_INTEREST_SUGGESTIONS,
  SAMPLE_OFFERING_IDS,
} from "./constants/plannerConfig";
import {
  fetchCurrentUser,
  fetchHealth,
  fetchLegacyActivities,
  logoutUser,
  postIndiaHeatmap,
  postLegacyRecommendations,
  postVenueDiscovery,
  updateCrowdConsent,
  updateUserLocation,
} from "./services/api";
import {
  hasActivityKeywordWithoutPlace,
  parseCommaList,
} from "./utils/formatters";
import {
  LocationProvider,
  useGlobalLocation,
} from "./context/LocationContext";
import Navbar from "./components/Navbar";
import LandingHome from "./components/LandingHome";
import { useOptInLiveCrowd } from "./components/LiveCrowdOptInPanel";
import AuthModal from "./components/AuthModal";
import LocationOnboardingModal from "./components/LocationOnboardingModal";
import LiveCrowdInvitation from "./components/LiveCrowdInvitation";
import ExploreDestinationsModal from "./components/ExploreDestinationsModal";
import PlanExperienceModal from "./components/PlanExperienceModal";
import ResultsSection from "./components/ResultsSection";
import VenueDetailModal from "./components/VenueDetailModal";
import {
  AboutAndDemosView,
  MyDiscoveriesView,
} from "./components/DiscoveriesAndAbout";

const SAVED_STORAGE_KEY = "wander_ai_saved_discoveries_v1";

const BELAGAVI_SCOPE_TERMS = [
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
  "godachinmalki",
  "rajhansgad",
  "rajahamsagad",
  "kapileshwar",
  "kamala basadi",
  "navilutirtha",
  "gamebrew",
  "niyaaz",
  "jamboti",
  "chorla",
  "bailhongal",
  "sogal",
  "kankumbi",
  "chikhale",
  "shimbola",
  "kalasa",
  "kalsa",
  "vajrapoha",
  "sadagundi",
  "chigule",
  "betne",
  "amate",
  "kitwad",
  "sundi",
  "tilari",
  "tillari",
  "amboli",
  "varavi",
  "habbanatti",
  "chandgad",
  "maharashtra border",
];

function isBelagaviScopeText(text) {
  const lower = (text || "").trim().toLowerCase();
  if (!lower) return false;
  return BELAGAVI_SCOPE_TERMS.some((term) => lower.includes(term));
}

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

function getDefaultDateString() {
  const d = new Date();
  const yyyy = d.getFullYear();
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${yyyy}-${mm}-${dd}`;
}

function AppContent() {
  const globalLoc = useGlobalLocation();
  const {
    originLabel: vLocation,
    coordinates: globalCoordinates,
    latitude,
    longitude,
    coordsVerified,
    useCoordinates,
    gpsStatusMsg,
    gpsLoading,
    gpsError: onboardingGpsError,
    hydrateFromUser,
    clearLocationState,
    setManualOrigin,
    requestBrowserLocation,
    setGpsError: setOnboardingGpsError,
  } = globalLoc;

  // Navigation & Modal States
  const [activeView, setActiveView] = useState("home"); // "home" | "results" | "discoveries" | "about"
  const [resultsMode, setResultsMode] = useState("explore"); // "explore" | "planner"
  const [exploreModalOpen, setExploreModalOpen] = useState(false);
  const [plannerModalOpen, setPlannerModalOpen] = useState(false);

  // Journey 1: Explore Destinations (Quick Discovery)
  const [exploreDestination, setExploreDestination] = useState("");
  const [exploreDestinationLabel, setExploreDestinationLabel] = useState("");
  const [exploreLoading, setExploreLoading] = useState(false);
  const [exploreError, setExploreError] = useState(null);

  // Journey 2: What Can I Do Right Now? (Feature 1 Personalized Planner)
  const [travelDestination, setTravelDestination] = useState("Belagavi");

  const [selectedInterestIds, setSelectedInterestIds] = useState([]);
  const [customInterestsText, setCustomInterestsText] = useState("");
  const [travelDate, setTravelDate] = useState(getDefaultDateString);
  const [visitingHour, setVisitingHour] = useState(11);
  const [vAvailableTime, setVAvailableTime] = useState("180");
  const [vBudget, setVBudget] = useState("500");
  const [vGroupSize, setVGroupSize] = useState("2");
  const [vMaxDistance, setVMaxDistance] = useState("30");
  const [vWeatherCondition, setVWeatherCondition] = useState("");
  const [vExperiencePreference, setVExperiencePreference] = useState("");
  const [vSurpriseMe, setVSurpriseMe] = useState(false);
  const [vIncludeUnknownPrices, setVIncludeUnknownPrices] = useState(true);
  const [vFacilityFilters, setVFacilityFilters] = useState({
    pet_friendly: null,
    wheelchair_accessible: null,
    parking_available: null,
    wifi_available: null,
    outdoor_seating: null,
  });

  // Shared / Sample / Legacy Demo States (for About & Demos view)
  const [discoveryMode, setDiscoveryMode] = useState("belagavi-preview");
  const [vInterestsText, setVInterestsText] = useState("");
  const [vPreferredCategories, setVPreferredCategories] = useState([]);
  const [vDepartureMode, setVDepartureMode] = useState("now");
  const [vCustomDeparture, setVCustomDeparture] = useState("");
  const [vSelectedOfferingsText, setVSelectedOfferingsText] = useState("");

  const [vLoading, setVLoading] = useState(false);
  const [vValidationError, setVValidationError] = useState(null);
  const [vApiError, setVApiError] = useState(null);
  const [vResponse, setVResponse] = useState(null);
  const [sampleResponse, setSampleResponse] = useState(null);
  const [syntheticPreview, setSyntheticPreview] = useState(false);

  const [selectedVenueId, setSelectedVenueId] = useState(null);
  const [deckIndex, setDeckIndex] = useState(0);
  const [revealMapNonce, setRevealMapNonce] = useState(0);
  // Authentication & One-Time Location Onboarding states
  const [authChecking, setAuthChecking] = useState(true);
  const [authUser, setAuthUser] = useState(null);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [authInitialMode, setAuthInitialMode] = useState("login");
  const [onboardingModalOpen, setOnboardingModalOpen] = useState(false);
  const [crowdInviteDismissed, setCrowdInviteDismissed] = useState(false);
  const liveCrowdState = useOptInLiveCrowd({
    isAuthenticated: Boolean(authUser),
  });
  const [homeScrollProgress, setHomeScrollProgress] = useState(0);
  const [detailModalTarget, setDetailModalTarget] = useState(null);
  const [savedRecommendations, setSavedRecommendations] =
    useState(loadInitialSaved);

  const [healthState, setHealthState] = useState({
    loading: true,
    ok: false,
    data: null,
    error: null,
  });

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
    let mounted = true;
    fetchCurrentUser()
      .then((user) => {
        if (!mounted) return;
        if (!user) {
          setAuthUser(null);
          clearLocationState();
          return;
        }
        setAuthUser(user);
        setCrowdInviteDismissed(false);
        hydrateFromUser(user, "restore");
        if (!user.onboarding_completed) {
          setOnboardingModalOpen(true);
        }
      })
      .catch(() => {})
      .finally(() => {
        if (mounted) setAuthChecking(false);
      });
    return () => {
      mounted = false;
    };
  }, [clearLocationState, hydrateFromUser]);

  async function persistUserOrigin({
    originLabel,
    coordinates = null,
    source = "manual",
    onboardingCompleted = true,
  }) {
    if (!authUser) return;
    try {
      const updated = await updateUserLocation({
        origin_label: originLabel || null,
        latitude: coordinates ? Number(coordinates.latitude) : null,
        longitude: coordinates ? Number(coordinates.longitude) : null,
        is_verified: Boolean(coordinates?.is_verified),
        source,
        onboarding_completed: onboardingCompleted,
      });
      setAuthUser(updated);
    } catch {
      // keep local state even if background persistence fails transiently
    }
  }

  function handleAuthSuccess(user) {
    setAuthUser(user);
    setAuthModalOpen(false);
    setCrowdInviteDismissed(false);
    setVResponse(null);
    setExploreModalOpen(false);
    setPlannerModalOpen(false);
    setDetailModalTarget(null);
    setActiveView("home");
    hydrateFromUser(user, "login");
    const needsOnboarding =
      !user?.onboarding_completed ||
      (!user?.preferred_origin_label && !user?.preferred_origin_coordinates);
    if (needsOnboarding) {
      setOnboardingGpsError("");
      setOnboardingModalOpen(true);
    } else {
      setOnboardingModalOpen(false);
    }
  }

  async function handleLogout() {
    try {
      await logoutUser();
    } catch {
      // proceed clearing local state
    }
    if (liveCrowdState?.sharingActive) {
      await liveCrowdState.stopSharing();
    }
    clearLocationState();
    setAuthUser(null);
    setOnboardingModalOpen(false);
    setCrowdInviteDismissed(false);
    setExploreModalOpen(false);
    setPlannerModalOpen(false);
    setDetailModalTarget(null);
    setVResponse(null);
    setSampleResponse(null);
    setActiveView("home");
  }

  useEffect(() => {
    if (activeView !== "home") {
      setHomeScrollProgress(1);
      return undefined;
    }

    let rafId = null;
    function syncScroll() {
      rafId = null;
      const y = window.scrollY || window.pageYOffset || 0;
      const progress = Math.max(0, Math.min(1, y / 340));
      setHomeScrollProgress(progress);
    }

    function onScroll() {
      if (rafId === null) {
        rafId = window.requestAnimationFrame(syncScroll);
      }
    }

    syncScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      if (rafId !== null) window.cancelAnimationFrame(rafId);
    };
  }, [activeView]);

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

  function openExploreHub() {
    setPlannerModalOpen(false);
    setExploreModalOpen(false);
    if (resultsMode === "explore" && vResponse) {
      setActiveView("results");
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }
    const target = (exploreDestination || "").trim() || "Belagavi";
    setExploreDestination(target);
    runExploreDestinationQuery(target);
  }

  function openExploreModal() {
    setExploreError(null);
    setPlannerModalOpen(false);
    setExploreModalOpen(true);
  }

  function openPlannerModal() {
    setVValidationError(null);
    setVApiError(null);
    setExploreModalOpen(false);
    setPlannerModalOpen(true);
  }

  function handleNavigate(view) {
    setExploreModalOpen(false);
    setPlannerModalOpen(false);
    setActiveView(view);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function handleOpenAboutSection() {
    setExploreModalOpen(false);
    setPlannerModalOpen(false);
    if (activeView !== "home") {
      setActiveView("home");
      setTimeout(() => {
        const el = document.getElementById("about-wander-ai");
        if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 90);
    } else {
      const el = document.getElementById("about-wander-ai");
      if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
    }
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

  function handleToggleInterestPill(pillId) {
    setSelectedInterestIds((prev) =>
      prev.includes(pillId)
        ? prev.filter((id) => id !== pillId)
        : [...prev, pillId]
    );
  }

  async function handleUseBrowserGps() {
    await requestBrowserLocation({
      persist: Boolean(authUser),
      onboardingCompleted: true,
      onUserUpdated: setAuthUser,
    });
  }

  function handleClearCoordinates() {
    setManualOrigin(vLocation === "Current GPS Location" ? "Belagavi" : vLocation);
  }

  function handleManualLocationChange(nextVal) {
    setManualOrigin(nextVal);
  }

  // =========================================================================
  // JOURNEY 1: EXPLORE DESTINATIONS (Shared routing/crowd/verification backend)
  // =========================================================================
  async function runExploreDestinationQuery(
    destText,
    overrideSynthetic = syntheticPreview,
    originOpts = null
  ) {
    const trimmed = (destText || "").trim();
    if (trimmed.length < 2) {
      setExploreError("Please enter a destination name (at least 2 characters).");
      return;
    }

    setExploreError(null);
    setExploreLoading(true);
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 45000);

    const effUseCoords =
      originOpts?.useCoordinates !== undefined
        ? originOpts.useCoordinates
        : useCoordinates && coordsVerified;
    const effOriginCoords = originOpts?.coordinates || (
      effUseCoords
        ? {
            latitude: Number(latitude),
            longitude: Number(longitude),
            is_verified: true,
          }
        : null
    );
    const rawOriginInput =
      originOpts?.originText !== undefined ? originOpts.originText : vLocation;
    const cleanOriginText = (rawOriginInput || "").trim();
    const hasSpecificOriginText =
      cleanOriginText.length >= 2 &&
      cleanOriginText.toLowerCase() !== "belagavi" &&
      cleanOriginText.toLowerCase() !== trimmed.toLowerCase();

    try {
      const useBelagaviCurated =
        isBelagaviScopeText(trimmed) && !overrideSynthetic;

      const data = useBelagaviCurated
        ? await postVenueDiscovery(
            "/belagavi-preview-recommendations",
            {
              location: effOriginCoords
                ? cleanOriginText || "Current GPS Location"
                : hasSpecificOriginText
                ? cleanOriginText
                : trimmed,
              coordinates: effOriginCoords,
              available_time_minutes: 480,
              budget: "2000",
              group_size: 2,
              interests: [],
              preferred_categories: [],
              surprise_me: true,
              selected_offering_ids: [],
              facility_filters: {
                pet_friendly: null,
                wheelchair_accessible: null,
                parking_available: null,
                wifi_available: null,
                outdoor_seating: null,
              },
              max_distance_km: 150,
              weather_condition: null,
              include_unknown_prices: true,
              departure_time: "now",
            },
            controller.signal
          )
        : await postIndiaHeatmap(
            {
              destination: trimmed,
              origin_location:
                effOriginCoords || hasSpecificOriginText ? cleanOriginText : null,
              origin_coordinates: effOriginCoords,
              max_distance_km: 150,
              departure_time: "now",
              include_synthetic_preview: Boolean(overrideSynthetic),
            },
            controller.signal
          );

      setVResponse(data);
      setResultsMode("explore");
      setExploreDestinationLabel(trimmed);
      setDetailModalTarget(null);
      const firstMapped = (data.recommendations || []).find(
        (r) =>
          r.venue?.coordinates &&
          typeof r.venue.coordinates.latitude === "number"
      );
      setSelectedVenueId(firstMapped ? firstMapped.venue.id : null);
      setExploreModalOpen(false);
      setActiveView("results");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      if (err.name === "AbortError") {
        setExploreError("Request timed out while loading destinations. Please try again.");
      } else {
        setExploreError(
          err.message || "Unable to load places for this destination right now."
        );
      }
    } finally {
      clearTimeout(timeoutId);
      setExploreLoading(false);
    }
  }

  async function handleExploreDestinationsSubmit(event) {
    if (event) event.preventDefault();
    if (exploreLoading) return;
    await runExploreDestinationQuery(exploreDestination);
  }

  // =========================================================================
  // JOURNEY 2: WHAT CAN I DO RIGHT NOW? (Existing Feature 1 Context Engine)
  // =========================================================================
  function buildPlannerInterestsAndCategories() {
    const categories = new Set();
    const tags = new Set(parseCommaList(customInterestsText, true));
    for (const pillId of selectedInterestIds) {
      const pill = PLANNER_INTEREST_PILLS.find((p) => p.id === pillId);
      if (!pill) continue;
      if (pill.category) categories.add(pill.category);
      for (const t of pill.tags) tags.add(t);
    }
    return {
      preferredCategories: Array.from(categories),
      interests: Array.from(tags),
    };
  }

  function buildDepartureTimestamp() {
    if (!travelDate) return "now";
    const hh = String(Number(visitingHour) || 11).padStart(2, "0");
    return `${travelDate}T${hh}:00:00+05:30`;
  }

  async function runPlannerQuery(overrides = {}) {
    setVValidationError(null);
    setVApiError(null);

    const effLocation = (overrides.location ?? vLocation).trim();
    const effDest = (overrides.travelDestination ?? travelDestination).trim();
    const effTime = overrides.availableTime ?? vAvailableTime;
    const effBudget = overrides.budget ?? vBudget;
    const effGroup = overrides.groupSize ?? vGroupSize;
    const effDist = overrides.maxDistance ?? vMaxDistance;
    const effSynthetic =
      overrides.syntheticPreview !== undefined
        ? overrides.syntheticPreview
        : syntheticPreview;
    const effOfferingsText =
      overrides.selectedOfferingsText ?? vSelectedOfferingsText;

    if (effLocation.length < 2) {
      setVValidationError("Starting location must contain at least 2 characters.");
      return;
    }
    if (effDest && effDest.length < 2) {
      setVValidationError("Travel destination must contain at least 2 characters.");
      return;
    }
    const parsedTime = Number(effTime);
    if (!Number.isInteger(parsedTime) || parsedTime < 1 || parsedTime > 1440) {
      setVValidationError(
        "Available time must be a whole number between 1 and 1440 minutes."
      );
      return;
    }
    const parsedBudget = Number(effBudget);
    if (String(effBudget).trim() === "" || Number.isNaN(parsedBudget) || parsedBudget < 0) {
      setVValidationError("Budget per person must be 0 or greater.");
      return;
    }
    const parsedGroup = Number(effGroup);
    if (!Number.isInteger(parsedGroup) || parsedGroup < 1 || parsedGroup > 50) {
      setVValidationError("Group size must be between 1 and 50 people.");
      return;
    }
    const parsedDist = Number(effDist);
    if (Number.isNaN(parsedDist) || parsedDist <= 0 || parsedDist > 200) {
      setVValidationError("Max distance must be between 0.1 and 200 km.");
      return;
    }

    const { preferredCategories, interests } = buildPlannerInterestsAndCategories();
    const targetDestination = effDest || effLocation;
    const useBelagaviEngine =
      !effSynthetic &&
      (isBelagaviScopeText(targetDestination) ||
        (!effDest && (useCoordinates || isBelagaviScopeText(effLocation))));

    setVLoading(true);
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 45000);

    try {
      let data;
      if (useBelagaviEngine) {
        // Keep starting location for route estimates; if user entered a Belagavi sub-destination
        // distinct from their origin (e.g. origin="Tilakwadi", destination="Gokak"), fold it into interests if helpful
        const originForEngine = isBelagaviScopeText(effLocation) || useCoordinates
          ? effLocation
          : targetDestination;

        const payload = {
          location: originForEngine,
          coordinates: useCoordinates
            ? {
                latitude: Number(latitude),
                longitude: Number(longitude),
                is_verified: coordsVerified,
              }
            : null,
          available_time_minutes: parsedTime,
          budget: String(effBudget).trim(),
          group_size: parsedGroup,
          interests,
          preferred_categories: vSurpriseMe ? [] : preferredCategories,
          surprise_me: vSurpriseMe,
          selected_offering_ids: parseCommaList(effOfferingsText, false),
          facility_filters: vFacilityFilters,
          max_distance_km: parsedDist,
          weather_condition: vWeatherCondition || null,
          include_unknown_prices: vIncludeUnknownPrices,
          experience_preference: (vExperiencePreference || "").trim() || null,
          departure_time: buildDepartureTimestamp(),
        };
        data = await postVenueDiscovery(
          "/belagavi-preview-recommendations",
          payload,
          controller.signal
        );
      } else {
        data = await postIndiaHeatmap(
          {
            destination: targetDestination,
            date: travelDate,
            hour: Number(visitingHour) || 11,
            preferred_categories: vSurpriseMe ? [] : preferredCategories,
            interests,
            origin_location: effLocation,
            origin_coordinates:
              useCoordinates && coordsVerified
                ? {
                    latitude: Number(latitude),
                    longitude: Number(longitude),
                    is_verified: true,
                  }
                : null,
            available_time_minutes: parsedTime,
            max_distance_km: parsedDist,
            departure_time: buildDepartureTimestamp(),
            include_synthetic_preview: Boolean(effSynthetic),
          },
          controller.signal
        );
      }

      setVResponse(data);
      setResultsMode("planner");
      setDeckIndex(0);
      setDetailModalTarget(null);
      const firstMapped = (data.recommendations || []).find(
        (r) =>
          r.venue?.coordinates &&
          typeof r.venue.coordinates.latitude === "number"
      );
      setSelectedVenueId(firstMapped ? firstMapped.venue.id : null);
      setPlannerModalOpen(false);
      setActiveView("results");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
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

  async function handlePlanExperienceSubmit(event) {
    if (event) event.preventDefault();
    if (vLoading) return;
    await runPlannerQuery();
  }

  async function handleToggleCardOffering(offeringId) {
    const current = parseCommaList(vSelectedOfferingsText, false);
    const updated = current.includes(offeringId)
      ? current.filter((item) => item !== offeringId)
      : [...current, offeringId];
    const nextText = updated.join(", ");
    setVSelectedOfferingsText(nextText);
    if (activeView === "about" && discoveryMode === "venue-recommendations") {
      await handleSampleVenueQuery({ selectedOfferingsText: nextText });
    } else {
      await runPlannerQuery({ selectedOfferingsText: nextText });
    }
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
          _savedOriginLabel:
            vResponse?.request_summary?.location ||
            exploreDestinationLabel ||
            vLocation,
        },
        ...prev,
      ];
    });
  }

  async function handleExploreNearSaved(areaLabel) {
    const cleanArea = (areaLabel || "").trim() || "Belagavi";
    setExploreDestination(cleanArea);
    await runExploreDestinationQuery(cleanArea);
  }

  // =========================================================================
  // ABOUT -> SAMPLE VENUES & LEGACY API DEMOS (Preserved)
  // =========================================================================
  async function handleSampleVenueQuery(overrides = {}) {
    if (vLoading) return;
    setVValidationError(null);
    setVApiError(null);
    const effOfferingsText =
      overrides.selectedOfferingsText ?? vSelectedOfferingsText;

    const payload = {
      location: (vLocation || "Sample Central Zone").trim(),
      coordinates: null,
      available_time_minutes: Number(vAvailableTime) || 120,
      budget: String(vBudget || "500").trim(),
      group_size: Number(vGroupSize) || 2,
      interests: parseCommaList(vInterestsText, true),
      preferred_categories: vSurpriseMe ? [] : vPreferredCategories,
      surprise_me: vSurpriseMe,
      selected_offering_ids: parseCommaList(effOfferingsText, false),
      facility_filters: vFacilityFilters,
      max_distance_km: Number(vMaxDistance) || 15,
      weather_condition: vWeatherCondition || null,
      include_unknown_prices: vIncludeUnknownPrices,
      experience_preference: (vExperiencePreference || "").trim() || null,
      departure_time:
        vDepartureMode === "custom" && vCustomDeparture.trim()
          ? vCustomDeparture.trim()
          : "now",
    };

    setVLoading(true);
    try {
      const data = await postVenueDiscovery("/venue-recommendations", payload);
      setSampleResponse(data);
    } catch (err) {
      setSampleResponse(null);
      setVApiError(err.message || "Failed to load sample recommendations.");
    } finally {
      setVLoading(false);
    }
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
      setLegacyValidationError("Available time must be between 1 and 1440 minutes.");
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

    setLegacyLoading(true);
    try {
      const data = await postLegacyRecommendations({
        location: legacyLocation.trim(),
        available_time_minutes: parsedTime,
        budget: parsedBudget,
        group_size: parsedGroup,
        interests: parseCommaList(legacyInterestsText, true),
        preferred_categories: legacyCategories,
        max_distance_km: parsedDist,
        weather_condition: legacyWeather || null,
      });
      setLegacyResponse(data);
    } catch (err) {
      setLegacyResponse(null);
      setLegacyApiError(err.message || "Failed to connect to FastAPI /recommendations.");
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

  const activeSelectedOfferings = parseCommaList(vSelectedOfferingsText, false);
  const activeLegacyInterests = parseCommaList(legacyInterestsText, true);
  const savedVenueIds = new Set(savedRecommendations.map((r) => r.venue.id));

  const zeroInterestOverlap =
    vResponse &&
    vResponse.total_matches > 0 &&
    vResponse.request_summary?.interests?.length > 0 &&
    (vResponse.extended_interest_matches || []).length === 0 &&
    vResponse.recommendations.every(
      (rec) => rec.interest_match_type === "general_fallback"
    );

  const activeDetailRec = detailModalTarget
    ? detailModalTarget.source === "saved"
      ? savedRecommendations.find(
          (r) => r.venue?.id === detailModalTarget.venueId
        ) || null
      : detailModalTarget.source === "sample"
      ? (sampleResponse?.recommendations || []).find(
          (r) => r.venue?.id === detailModalTarget.venueId
        ) || null
      : [
          ...(vResponse?.recommendations || []),
          ...(vResponse?.extended_interest_matches || []),
        ].find((r) => r.venue?.id === detailModalTarget.venueId) ||
        (() => {
          const ex = (vResponse?.excluded_interest_matches || []).find(
            (e) => e.venue_id === detailModalTarget.venueId
          );
          if (!ex?.venue) return null;
          return {
            venue: ex.venue,
            recommendation_mode: "venue_only",
            primary_offering: null,
            mandatory_offerings: [],
            selected_offerings: [],
            optional_offerings: [],
            cost_breakdown: {
              venue_entry_group_cost: "0.00",
              mandatory_offerings_group_cost: "0.00",
              selected_offerings_group_cost: "0.00",
              total_group_cost: "0.00",
              total_per_person_cost: "0.00",
              has_unknown_price_component:
                ex.venue.entry_charge?.verification_status !== "verified",
              is_final_total_confirmed:
                ex.venue.entry_charge?.verification_status === "verified",
              budget_fit_status: "conditional_unknown_prices",
            },
            distance_km: ex.distance_km ?? null,
            distance_type: ex.distance_type || "unavailable",
            approximate_proximity_km: ex.approximate_proximity_km ?? null,
            outbound_travel_minutes: ex.outbound_travel_minutes ?? null,
            expected_arrival_at_ist: ex.expected_arrival_at_ist ?? null,
            interest_match_type: "direct_match",
            constraint_warnings:
              Array.isArray(ex.constraint_warnings) &&
              ex.constraint_warnings.length > 0
                ? ex.constraint_warnings
                : ex.constraint_label
                ? [ex.constraint_label]
                : [],
            suitability_reasons: [ex.exclusion_reason],
          };
        })()
    : null;

  function handleLocateFromModal(venueId) {
    setSelectedVenueId(venueId);
    setRevealMapNonce((n) => n + 1);
    setTimeout(() => {
      const targetId =
        resultsMode === "planner" ||
        (typeof window !== "undefined" && window.innerWidth <= 1040)
          ? "results-map-panel"
          : `venue-${venueId}`;
      const el = document.getElementById(targetId);
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "center" });
      }
    }, 90);
  }

  const sharedSamplePlannerProps = {
    vLocation,
    setVLocation: handleManualLocationChange,
    locationLooksLikeActivity: hasActivityKeywordWithoutPlace(vLocation),
    useCoordinates,
    setUseCoordinates: () => {},
    latitude,
    setLatitude: () => {},
    longitude,
    setLongitude: () => {},
    coordsVerified,
    setCoordsVerified: () => {},
    gpsStatusMsg,
    gpsLoading,
    onUseBrowserGps: handleUseBrowserGps,
    onClearCoordinates: handleClearCoordinates,
    vAvailableTime,
    setVAvailableTime,
    shortTimeWarning:
      vAvailableTime.trim() !== "" &&
      Number(vAvailableTime) > 0 &&
      Number(vAvailableTime) < 15,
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
    activeVenueInterests: parseCommaList(vInterestsText, true),
    interestSuggestions:
      discoveryMode === "belagavi-preview"
        ? BELAGAVI_INTEREST_SUGGESTIONS
        : SAMPLE_INTEREST_SUGGESTIONS,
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
    offeringPresets:
      discoveryMode === "belagavi-preview"
        ? BELAGAVI_OFFERING_IDS
        : SAMPLE_OFFERING_IDS,
    vIncludeUnknownPrices,
    setVIncludeUnknownPrices,
    vLoading,
    onApply: (e) => {
      e.preventDefault();
      handleSampleVenueQuery();
    },
  };

  if (authChecking) {
    return (
      <div className="auth-gateway-screen" role="status">
        <div className="wander-modal-card auth-modal-card is-standalone-gate">
          <div className="wander-modal-header">
            <span className="wander-modal-eyebrow">WANDER-AI</span>
            <h2>Restoring your session...</h2>
            <p>Checking authentication and saved travel origin.</p>
          </div>
        </div>
      </div>
    );
  }

  if (!authUser) {
    return (
      <AuthModal
        isOpen
        standalone
        initialMode={authInitialMode}
        onAuthSuccess={handleAuthSuccess}
      />
    );
  }

  const onboardingIncomplete =
    onboardingModalOpen || !authUser.onboarding_completed;

  if (onboardingIncomplete) {
    return (
      <LocationOnboardingModal
        isOpen
        standalone
        initialOrigin={vLocation !== "Belagavi" ? vLocation : ""}
        gpsLoading={gpsLoading}
        gpsError={onboardingGpsError}
        onUseBrowserGps={async () => {
          const res = await requestBrowserLocation({
            persist: true,
            onboardingCompleted: true,
            onUserUpdated: setAuthUser,
          });
          if (res.ok) {
            setOnboardingModalOpen(false);
          }
        }}
        onSaveManualOrigin={async (manualOrigin) => {
          await setManualOrigin(manualOrigin, {
            persist: true,
            onboardingCompleted: true,
            onUserUpdated: setAuthUser,
          });
          setOnboardingModalOpen(false);
        }}
      />
    );
  }

  return (
    <div className="page-root">
      <Navbar
        activeView={activeView}
        scrollProgress={homeScrollProgress}
        onNavigate={handleNavigate}
        onOpenExploreModal={openExploreHub}
        onOpenAboutSection={handleOpenAboutSection}
        savedCount={savedRecommendations.length}
        authUser={authUser}
        liveCrowdState={liveCrowdState}
        onOpenAuthModal={(mode = "login") => {
          setAuthInitialMode(mode);
          setAuthModalOpen(true);
        }}
        onLogout={handleLogout}
      />

      {activeView === "home" ? (
        <main className="home-fullbleed">
          <LandingHome
            scrollProgress={homeScrollProgress}
            onOpenExploreModal={openExploreModal}
            onOpenPlannerModal={openPlannerModal}
            onOpenFullAbout={() => handleNavigate("about")}
          />
        </main>
      ) : (
        <main className="app-shell with-nav-offset">
          {activeView === "results" && (
            <div className="explore-stack">
              {vLoading && (
                <div className="loading-state" role="status">
                  Finding matching experiences and computing route estimates...
                </div>
              )}

              {!vLoading && vResponse && (
                <ResultsSection
                  vResponse={vResponse}
                  resultsMode={resultsMode}
                  exploreDestinationLabel={exploreDestinationLabel}
                  deckIndex={deckIndex}
                  onChangeDeckIndex={setDeckIndex}
                  revealMapNonce={revealMapNonce}
                  zeroInterestOverlap={zeroInterestOverlap}
                  activeSelectedOfferings={activeSelectedOfferings}
                  onToggleCardOffering={handleToggleCardOffering}
                  selectedVenueId={selectedVenueId}
                  onSelectVenueId={setSelectedVenueId}
                  onOpenDetails={(rec) =>
                    setDetailModalTarget({
                      source: "results",
                      venueId: rec.venue.id,
                    })
                  }
                  savedVenueIds={savedVenueIds}
                  onToggleSaveVenue={handleToggleSaveVenue}
                  showMap
                  liveCrowdState={liveCrowdState}
                  originLabel={vLocation}
                  onApplyOriginInExplore={async (nextOrigin) => {
                    const cleaned = (nextOrigin || "").trim();
                    await setManualOrigin(cleaned, {
                      persist: true,
                      onboardingCompleted: true,
                      onUserUpdated: setAuthUser,
                    });
                    await runExploreDestinationQuery(
                      exploreDestinationLabel || exploreDestination || "Belagavi",
                      syntheticPreview,
                      { originText: cleaned, useCoordinates: false, coordinates: null }
                    );
                  }}
                  onUseGpsInExplore={async () => {
                    const res = await requestBrowserLocation({
                      persist: true,
                      onboardingCompleted: true,
                      onUserUpdated: setAuthUser,
                    });
                    if (res.ok && res.coordinates) {
                      await runExploreDestinationQuery(
                        exploreDestinationLabel || exploreDestination || "Belagavi",
                        syntheticPreview,
                        {
                          originText: res.originLabel,
                          useCoordinates: true,
                          coordinates: res.coordinates,
                        }
                      );
                    }
                  }}
                  onUseBrowserGps={handleUseBrowserGps}
                  onApplyOriginInPlanner={async (nextOrigin) => {
                    const cleaned = (nextOrigin || "").trim();
                    await setManualOrigin(cleaned, {
                      persist: cleaned.length >= 2,
                      onboardingCompleted: true,
                      onUserUpdated: setAuthUser,
                    });
                    if (cleaned.length >= 2) {
                      await runPlannerQuery({ location: cleaned });
                    }
                  }}
                  onUseGpsInPlanner={async () => {
                    const res = await requestBrowserLocation({
                      persist: true,
                      onboardingCompleted: true,
                      onUserUpdated: setAuthUser,
                    });
                    if (res.ok && res.coordinates) {
                      await runPlannerQuery({ location: res.originLabel });
                    }
                  }}
                  gpsLoading={gpsLoading}
                  onOpenExploreModal={openExploreModal}
                  onSearchExploreDestination={(nextDest) =>
                    runExploreDestinationQuery(nextDest)
                  }
                  onOpenPlannerModal={openPlannerModal}
                  onExpandRadius={async (nextKm = 120) => {
                    setVMaxDistance(String(nextKm));
                    await runPlannerQuery({ maxDistance: nextKm });
                  }}
                  onBackHome={() => handleNavigate("home")}
                  onToggleSyntheticPreview={async () => {
                    const next = !syntheticPreview;
                    setSyntheticPreview(next);
                    if (resultsMode === "explore") {
                      await runExploreDestinationQuery(
                        exploreDestinationLabel || exploreDestination,
                        next
                      );
                    } else {
                      await runPlannerQuery({ syntheticPreview: next });
                    }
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
              onBackToExplore={() => handleNavigate("home")}
            />
          )}

          {activeView === "about" && (
            <AboutAndDemosView
              healthState={healthState}
              onRecheckHealth={checkHealth}
              demoProps={{
                onActivateSampleVenues: () => {
                  setDiscoveryMode("venue-recommendations");
                  setVLocation("Sample Central Zone");
                  setVAvailableTime("120");
                  setVBudget("500");
                  setVGroupSize("2");
                  setVMaxDistance("15");
                  setVInterestsText("board games, coffee");
                  setVIncludeUnknownPrices(false);
                },
                vValidationError,
                vApiError,
                vLoading,
                vResponse: sampleResponse,
                zeroInterestOverlap: false,
                activeSelectedOfferings,
                onToggleCardOffering: handleToggleCardOffering,
                selectedVenueId,
                onSelectVenueId: setSelectedVenueId,
                onOpenDetails: (rec) =>
                  setDetailModalTarget({
                    source: "sample",
                    venueId: rec.venue.id,
                  }),
                savedVenueIds,
                onToggleSaveVenue: handleToggleSaveVenue,
              }}
              sampleProps={sharedSamplePlannerProps}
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
      )}

      {activeView !== "home" && (
        <footer className="app-footer">
          <div className="footer-brand-col">
            <strong>WANDER-AI</strong>
            <p>
              Don&apos;t just travel. Discover what the world has waiting for you.
            </p>
          </div>
          <div className="footer-links-col">
            <button
              type="button"
              className="footer-link-btn"
              onClick={() => handleNavigate("home")}
            >
              Home
            </button>
            <button
              type="button"
              className="footer-link-btn"
              onClick={openExploreModal}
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
              About
            </button>
          </div>
          <div className="footer-meta-col">
            <span>
              OpenStreetMap · Geoapify Places · Belagavi Peak Crowd ML Model
            </span>
            <span>
              Road route estimates &amp; annual/modeled crowd insights are not live
              sensor feeds
            </span>
          </div>
        </footer>
      )}

      {/* Button 1 Modal: Quick Destination Discovery */}
      <ExploreDestinationsModal
        isOpen={exploreModalOpen}
        destination={exploreDestination}
        setDestination={setExploreDestination}
        loading={exploreLoading}
        error={exploreError}
        onSubmit={handleExploreDestinationsSubmit}
        onClose={() => setExploreModalOpen(false)}
      />

      {/* Button 2 Modal: Personalized Feature 1 Context Engine Planner */}
      <PlanExperienceModal
        isOpen={plannerModalOpen}
        onClose={() => setPlannerModalOpen(false)}
        onSubmit={handlePlanExperienceSubmit}
        vLocation={vLocation}
        setVLocation={handleManualLocationChange}
        travelDestination={travelDestination}
        setTravelDestination={setTravelDestination}
        useCoordinates={useCoordinates}
        gpsLoading={gpsLoading}
        gpsStatusMsg={gpsStatusMsg}
        onUseBrowserGps={handleUseBrowserGps}
        onClearCoordinates={handleClearCoordinates}
        selectedInterestIds={selectedInterestIds}
        onToggleInterestPill={handleToggleInterestPill}
        customInterestsText={customInterestsText}
        setCustomInterestsText={setCustomInterestsText}
        travelDate={travelDate}
        setTravelDate={setTravelDate}
        visitingHour={visitingHour}
        setVisitingHour={setVisitingHour}
        vAvailableTime={vAvailableTime}
        setVAvailableTime={setVAvailableTime}
        vBudget={vBudget}
        setVBudget={setVBudget}
        vGroupSize={vGroupSize}
        setVGroupSize={setVGroupSize}
        vMaxDistance={vMaxDistance}
        setVMaxDistance={setVMaxDistance}
        vWeatherCondition={vWeatherCondition}
        setVWeatherCondition={setVWeatherCondition}
        vExperiencePreference={vExperiencePreference}
        setVExperiencePreference={setVExperiencePreference}
        vSurpriseMe={vSurpriseMe}
        setVSurpriseMe={setVSurpriseMe}
        vFacilityFilters={vFacilityFilters}
        onSetFacilityFilter={setFacilityFilter}
        vIncludeUnknownPrices={vIncludeUnknownPrices}
        setVIncludeUnknownPrices={setVIncludeUnknownPrices}
        loading={vLoading}
        validationError={vValidationError}
        apiError={vApiError}
      />

      <AuthModal
        isOpen={authModalOpen}
        initialMode={authInitialMode}
        onAuthSuccess={handleAuthSuccess}
        onClose={() => setAuthModalOpen(false)}
      />

      <LiveCrowdInvitation
        isOpen={
          Boolean(authUser) &&
          !onboardingIncomplete &&
          authUser.crowd_consent_status === "unset" &&
          !crowdInviteDismissed &&
          !liveCrowdState.sharingActive
        }
        onEnableSharing={async () => {
          const updated = await updateCrowdConsent("accepted");
          setAuthUser(updated);
          setCrowdInviteDismissed(true);
          liveCrowdState.startSharing();
        }}
        onNotNow={async () => {
          const updated = await updateCrowdConsent("declined");
          setAuthUser(updated);
          setCrowdInviteDismissed(true);
        }}
      />

      <VenueDetailModal
        rec={activeDetailRec}
        liveCrowdState={liveCrowdState}
        originLabel={
          detailModalTarget?.source === "saved"
            ? activeDetailRec?._savedOriginLabel || "Saved origin"
            : vResponse?.request_summary?.location || vLocation
        }
        originCoordinates={
          detailModalTarget?.source === "saved"
            ? null
            : vResponse?.resolved_origin_coordinates || globalCoordinates
        }
        departureTime={
          resultsMode === "planner" ? buildDepartureTimestamp() : "now"
        }
        isSaved={
          activeDetailRec ? savedVenueIds.has(activeDetailRec.venue.id) : false
        }
        onToggleSave={handleToggleSaveVenue}
        onClose={() => setDetailModalTarget(null)}
      />
    </div>
  );
}

export default function App() {
  return (
    <LocationProvider>
      <AppContent />
    </LocationProvider>
  );
}
