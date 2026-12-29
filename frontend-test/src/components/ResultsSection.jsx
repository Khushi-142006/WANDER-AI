import React, { useEffect, useState } from "react";
import { fetchBelagaviModelForecast, fetchCrowdBenchmarks } from "../services/api";
import { resolveVenueMedia } from "../constants/plannerConfig";
import BelagaviMap from "./BelagaviMap";
import ExploreCatalogView from "./ExploreCatalogView";
import LiveCrowdOptInPanel from "./LiveCrowdOptInPanel";
import StackedRecommendationDeck from "./StackedRecommendationDeck";
import VenueCard from "./VenueCard";

const CONSTRAINT_BADGE_META = {
  radius: { label: "Outside Radius", tone: "radius" },
  budget: { label: "Budget Constraint", tone: "budget" },
  available_time: { label: "Exceeds Time Limit", tone: "time" },
  missing_coordinates: { label: "Missing Coordinates", tone: "coords" },
  other: { label: "Other Constraint", tone: "other" },
};

function resolveExcludedConstraintMeta(ex) {
  const cat = ex?.constraint_category;
  if (cat && CONSTRAINT_BADGE_META[cat]) {
    return {
      key: cat,
      label: ex.constraint_label || CONSTRAINT_BADGE_META[cat].label,
      tone: CONSTRAINT_BADGE_META[cat].tone,
    };
  }
  const lower = String(ex?.exclusion_reason || "").toLowerCase();
  if (lower.includes("coordinate") && (lower.includes("missing") || lower.includes("unverified"))) {
    return { key: "missing_coordinates", ...CONSTRAINT_BADGE_META.missing_coordinates };
  }
  if (lower.includes("max_distance_km") || (lower.includes("exceeds") && lower.includes("km"))) {
    return { key: "radius", ...CONSTRAINT_BADGE_META.radius };
  }
  if (lower.includes("available_time") || lower.includes("minutes") || lower.includes("round-trip")) {
    return { key: "available_time", ...CONSTRAINT_BADGE_META.available_time };
  }
  if (lower.includes("budget") || lower.includes("unknown price")) {
    return { key: "budget", ...CONSTRAINT_BADGE_META.budget };
  }
  return { key: "other", ...CONSTRAINT_BADGE_META.other };
}

function buildExcludedDetailRec(ex, extendedById) {
  if (extendedById.has(ex.venue_id)) {
    return extendedById.get(ex.venue_id);
  }
  if (!ex.venue) return null;
  const v = ex.venue;
  return {
    venue: v,
    recommendation_mode: "venue_only",
    primary_offering: null,
    mandatory_offerings: [],
    selected_offerings: [],
    optional_offerings: [],
    cost_breakdown: {
      venue_entry_group_cost:
        v.entry_charge?.pricing_unit === "free" ? "0.00" : "0.00",
      mandatory_offerings_group_cost: "0.00",
      selected_offerings_group_cost: "0.00",
      total_group_cost: "0.00",
      total_per_person_cost: "0.00",
      has_unknown_price_component:
        v.entry_charge?.verification_status !== "verified",
      is_final_total_confirmed:
        v.entry_charge?.verification_status === "verified",
      budget_fit_status: "conditional_unknown_prices",
    },
    distance_km: ex.distance_km ?? null,
    distance_type: ex.distance_type || "unavailable",
    approximate_proximity_km: ex.approximate_proximity_km ?? null,
    outbound_travel_minutes: ex.outbound_travel_minutes ?? null,
    expected_arrival_at_ist: ex.expected_arrival_at_ist ?? null,
    interest_match_type: "direct_match",
    constraint_warnings:
      Array.isArray(ex.constraint_warnings) && ex.constraint_warnings.length > 0
        ? ex.constraint_warnings
        : [resolveExcludedConstraintMeta(ex).label],
    suitability_reasons: [ex.exclusion_reason],
  };
}

function ExcludedDestinationCard({ ex, detailRec, onOpenDetails, portraitVariant = false }) {
  const [imgFailed, setImgFailed] = useState(false);
  const venue = detailRec?.venue || ex.venue || {
    id: ex.venue_id,
    name: ex.venue_name,
    location: "",
    place_type: "",
  };
  const media = !imgFailed ? resolveVenueMedia(venue) : null;
  const constraintMeta = resolveExcludedConstraintMeta(ex);
  const warnings =
    Array.isArray(ex.unavailable_warnings) && ex.unavailable_warnings.length > 0
      ? ex.unavailable_warnings
      : [];
  const constraintLabels =
    Array.isArray(ex.constraint_warnings) && ex.constraint_warnings.length > 0
      ? ex.constraint_warnings
      : [constraintMeta.label];
  const hasRoadMetrics =
    ex.distance_type === "road_routing" && ex.distance_km !== null;

  return (
    <article
      className={`more-excluded-card ${portraitVariant ? "waterfall-portrait-card" : ""}`}
      onClick={() => detailRec && onOpenDetails && onOpenDetails(detailRec)}
      role={detailRec && onOpenDetails ? "button" : undefined}
      tabIndex={detailRec && onOpenDetails ? 0 : undefined}
      onKeyDown={(e) => {
        if (detailRec && onOpenDetails && (e.key === "Enter" || e.key === " ")) {
          e.preventDefault();
          onOpenDetails(detailRec);
        }
      }}
    >
      <div className="more-excluded-media">
        {media ? (
          <img
            src={media.src}
            alt={media.alt}
            loading="lazy"
            onError={() => setImgFailed(true)}
          />
        ) : (
          <div className="more-excluded-placeholder">
            <strong>{venue.name}</strong>
            <small>Verified photograph unavailable</small>
          </div>
        )}
        <span className={`constraint-pill tone-${constraintMeta.tone}`}>
          {constraintMeta.label}
        </span>
      </div>

      <div className="more-excluded-body">
        <div className="more-excluded-head">
          <h4>{venue.name}</h4>
          {(venue.geographical_area || venue.location) && (
            <p className="more-excluded-loc">
              {venue.geographical_area || venue.location}
              {venue.location_details?.state &&
              venue.location_details.state !== "Karnataka"
                ? ` · ${venue.location_details.state}`
                : ""}
            </p>
          )}
        </div>

        <div className="more-excluded-metrics">
          {hasRoadMetrics ? (
            <span className="more-excluded-metric-line">
              {ex.distance_km} km road
              {ex.outbound_travel_minutes !== null &&
              ex.outbound_travel_minutes !== undefined
                ? ` · ~${ex.outbound_travel_minutes} min`
                : ""}
            </span>
          ) : (
            <span className="more-excluded-metric-line muted">
              Road distance &amp; ETA: unavailable
            </span>
          )}
        </div>

        <div className="more-excluded-constraint-list">
          {constraintLabels.map((lbl) => (
            <span key={lbl} className="more-excluded-constraint-chip">
              {lbl}
            </span>
          ))}
        </div>

        <p className="more-excluded-reason">{ex.exclusion_reason}</p>

        {!portraitVariant && ex.matched_interests && ex.matched_interests.length > 0 && (
          <div className="more-excluded-tags">
            <span className="more-excluded-interest-pill">
              Matched: {ex.matched_interests.join(", ")}
            </span>
          </div>
        )}

        {!portraitVariant && warnings.length > 0 && (
          <div className="more-excluded-warnings" role="note">
            {warnings.map((w) => (
              <span key={w} className="more-excluded-warn-item">
                {w}
              </span>
            ))}
          </div>
        )}

        {detailRec && onOpenDetails && (
          <div className="more-excluded-actions">
            <button
              type="button"
              className="btn-outline-subtle"
              onClick={(e) => {
                e.stopPropagation();
                onOpenDetails(detailRec);
              }}
            >
              View Details
            </button>
          </div>
        )}
      </div>
    </article>
  );
}

export default function ResultsSection({
  vResponse,
  resultsMode = "planner",
  exploreDestinationLabel = "",
  deckIndex = 0,
  onChangeDeckIndex,
  revealMapNonce = 0,
  zeroInterestOverlap,
  activeSelectedOfferings,
  onToggleCardOffering,
  selectedVenueId,
  onSelectVenueId,
  onOpenDetails,
  savedVenueIds,
  onToggleSaveVenue,
  showMap = true,
  onUseBrowserGps,
  gpsLoading = false,
  onToggleSyntheticPreview,
  onOpenExploreModal,
  onSearchExploreDestination,
  onOpenPlannerModal,
  onExpandRadius,
  onBackHome,
  liveCrowdState,
  originLabel,
  onApplyOriginInExplore,
  onUseGpsInExplore,
  onApplyOriginInPlanner,
  onUseGpsInPlanner,
}) {
  const [mapVisible, setMapVisible] = useState(resultsMode === "explore");
  const [suggestionsExpanded, setSuggestionsExpanded] = useState(false);
  const [morePlacesOpen, setMorePlacesOpen] = useState(false);
  const [allWaterfallsDeckIdx, setAllWaterfallsDeckIdx] = useState(0);
  const [locationCrowdOpen, setLocationCrowdOpen] = useState(false);
  const [plannerOriginDraft, setPlannerOriginDraft] = useState(originLabel || "");
  const [benchmarksOpen, setBenchmarksOpen] = useState(false);
  const [benchmarksData, setBenchmarksData] = useState(null);
  const [benchmarksError, setBenchmarksError] = useState("");
  const [mlForecastOpen, setMlForecastOpen] = useState(false);
  const [mlYear, setMlYear] = useState(2026);
  const [mlData, setMlData] = useState(null);
  const [mlError, setMlError] = useState("");

  const isSample = Boolean(vResponse?.contains_sample_data);
  const hasInterestFilter =
    (vResponse?.request_summary?.interests?.length || 0) > 0;

  const bestMatches = [];
  const neutralPlaces = [];
  const morePlaces = [];
  const otherSuggestions = [];

  for (const rec of vResponse?.recommendations || []) {
    if (rec.interest_match_type === "direct_match") {
      bestMatches.push(rec);
    } else if (rec.interest_match_type === "related_match") {
      morePlaces.push(rec);
    } else if (rec.interest_match_type === "general_fallback") {
      otherSuggestions.push(rec);
    } else {
      neutralPlaces.push(rec);
    }
  }

  const extendedMatches = vResponse?.extended_interest_matches || [];
  const extendedById = new Map(
    extendedMatches.map((item) => [item.venue?.id, item])
  );
  const excludedInterestMatches = vResponse?.excluded_interest_matches || [];

  const isWaterfallSearch = (vResponse?.request_summary?.interests || []).some(
    (item) => /\b(waterfall|waterfalls|water fall|water falls|falls)\b/i.test(item)
  );

  // Main cards strictly respect backend filtering (only items passing constraints appear in main recommended matches)
  const rawDeckRecs = hasInterestFilter
    ? [...bestMatches, ...morePlaces]
    : vResponse?.recommendations || [];
  const qualifyingWaterfallRecs = isWaterfallSearch
    ? rawDeckRecs.filter((r) => r.venue?.place_type === "waterfall")
    : [];

  // Complete deduplicated waterfall catalogue (never drops any dataset waterfall)
  const allWaterfallCatalogueCards = [];
  if (isWaterfallSearch) {
    const wfSeen = new Set();
    const candidates = [
      ...qualifyingWaterfallRecs,
      ...(vResponse?.all_waterfalls_catalogue || []),
      ...extendedMatches.filter((r) => r.venue?.place_type === "waterfall"),
      ...excludedInterestMatches
        .filter((ex) => ex.venue?.place_type === "waterfall")
        .map((ex) => buildExcludedDetailRec(ex, extendedById))
        .filter(Boolean),
    ];
    for (const item of candidates) {
      const vid = item?.venue?.id;
      if (vid && !wfSeen.has(vid)) {
        wfSeen.add(vid);
        allWaterfallCatalogueCards.push(item);
      }
    }
  }

  const deckRecommendations = isWaterfallSearch
    ? qualifyingWaterfallRecs
    : rawDeckRecs;

  const deckIds = new Set(
    [
      ...deckRecommendations.map((r) => r.venue?.id),
      ...allWaterfallCatalogueCards.map((r) => r.venue?.id),
    ].filter(Boolean)
  );
  const seenExcludedIds = new Set();
  const dedupedExcluded = [];
  for (const ex of excludedInterestMatches) {
    if (!ex.venue_id || deckIds.has(ex.venue_id) || seenExcludedIds.has(ex.venue_id)) {
      continue;
    }
    seenExcludedIds.add(ex.venue_id);
    dedupedExcluded.push(ex);
  }

  const remainingExcluded = isWaterfallSearch
    ? dedupedExcluded.filter((ex) => ex.venue?.place_type !== "waterfall")
    : dedupedExcluded;

  const mapRecommendations =
    hasInterestFilter && deckRecommendations.length > 0
      ? deckRecommendations
      : vResponse?.recommendations || [];
  const hasAnyMainMatches = deckRecommendations.length > 0;
  const hasRadiusExcluded =
    dedupedExcluded.some((ex) => resolveExcludedConstraintMeta(ex).key === "radius") ||
    (isWaterfallSearch &&
      allWaterfallCatalogueCards.some((c) =>
        (c.constraint_warnings || []).some((w) => w.toLowerCase().includes("radius"))
      ));

  const onlySuggestionsFound =
    bestMatches.length === 0 &&
    neutralPlaces.length === 0 &&
    morePlaces.length === 0 &&
    otherSuggestions.length > 0;

  useEffect(() => {
    setSuggestionsExpanded(onlySuggestionsFound);
    setAllWaterfallsDeckIdx(0);
    setMorePlacesOpen(
      deckRecommendations.length === 0 && remainingExcluded.length > 0
    );
  }, [vResponse, onlySuggestionsFound, deckRecommendations.length, remainingExcluded.length]);

  useEffect(() => {
    setMapVisible(resultsMode === "explore");
  }, [resultsMode, vResponse]);

  useEffect(() => {
    if (revealMapNonce > 0) {
      setMapVisible(true);
    }
  }, [revealMapNonce]);

  if (!vResponse) return null;

  function scrollToVenueCard(venueId) {
    setTimeout(() => {
      const el = document.getElementById(`venue-${venueId}`);
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    }, 60);
  }

  function handleSelectFromMap(venueId) {
    onSelectVenueId(venueId);
    const inSuggestions = otherSuggestions.some((r) => r.venue.id === venueId);
    if (inSuggestions) {
      setSuggestionsExpanded(true);
    }
    scrollToVenueCard(venueId);
  }

  function handleLocateFromCard(venueId) {
    onSelectVenueId(venueId);
    if (showMap && !mapVisible) {
      setMapVisible(true);
    }
    if (typeof window !== "undefined" && window.innerWidth <= 1040) {
      setTimeout(() => {
        const mapEl = document.getElementById("results-map-panel");
        if (mapEl) {
          mapEl.scrollIntoView({ behavior: "smooth", block: "start" });
        }
      }, 60);
    }
  }

  const rawOrigin = (vResponse.request_summary?.location || "").trim();
  const isExploreMode = resultsMode === "explore";
  const isGenericBelagaviOrigin =
    !isExploreMode &&
    rawOrigin.toLowerCase() === "belagavi" &&
    vResponse.origin_resolution_status !== "user_coordinates";

  const displayDestination =
    exploreDestinationLabel || rawOrigin || "Belagavi";

  const crowdPredictorSection =
    vResponse.suggested_visiting_order &&
    vResponse.suggested_visiting_order.length > 0 ? (
      <details
        className="results-context-details"
        style={{ marginTop: "1.1rem" }}
      >
        <summary>
          <span>
            Tourist Crowd Predictor &amp; Suggested Visiting Order (
            {vResponse.suggested_visiting_order.length} stops) ·{" "}
            {vResponse.crowd_predictor_summary
              ? `${vResponse.crowd_predictor_summary.matched_venues_with_annual_data} with annual crowd ref.`
              : "Crowd Predictor"}
          </span>
          <span className="context-toggle-hint">Crowd Estimates &amp; Order</span>
        </summary>
        <div className="results-context-body">
          <div className="results-meta-pills" style={{ marginBottom: "0.55rem" }}>
            <span className="tag neutral">
              Dataset:{" "}
              {vResponse.crowd_predictor_summary?.dataset_record_count || 37}{" "}
              official annual records (WR0001–WR0037)
            </span>
            <span className="tag warn">
              Hourly ML model: Not trained (hourly_training_eligible=FALSE)
            </span>
          </div>
          {vResponse.crowd_predictor_summary?.state_annual_trend_note && (
            <p className="results-context-msg">
              {vResponse.crowd_predictor_summary.state_annual_trend_note}
            </p>
          )}
          {vResponse.crowd_predictor_summary?.methodology_note && (
            <p className="results-context-msg">
              {vResponse.crowd_predictor_summary.methodology_note}
            </p>
          )}
          <ol className="reasons-list" style={{ marginTop: "0.55rem" }}>
            {vResponse.suggested_visiting_order.map((stop) => (
              <li key={stop.venue_id}>
                <strong>{stop.venue_name}</strong> — {stop.order_reason}
              </li>
            ))}
          </ol>
          <div
            style={{
              marginTop: "0.65rem",
              display: "flex",
              flexWrap: "wrap",
              gap: "0.5rem",
            }}
          >
            {onToggleSyntheticPreview && (
              <button
                type="button"
                className={`btn-outline-subtle ${
                  vResponse.is_synthetic_preview ? "active" : ""
                }`}
                onClick={onToggleSyntheticPreview}
              >
                {vResponse.is_synthetic_preview
                  ? "Disable Synthetic Heatmap Preview (Return to Real Data)"
                  : "Preview Heatmap for Insufficient-Data Places (Synthetic Test Only)"}
              </button>
            )}
            <button
              type="button"
              className="btn-outline-subtle"
              onClick={async () => {
                const next = !benchmarksOpen;
                setBenchmarksOpen(next);
                if (next && !benchmarksData) {
                  try {
                    setBenchmarksError("");
                    const res = await fetchCrowdBenchmarks();
                    setBenchmarksData(res);
                  } catch (err) {
                    setBenchmarksError(
                      err.message || "Failed to load benchmarks."
                    );
                  }
                }
              }}
            >
              {benchmarksOpen
                ? "Hide Official Dataset Benchmarks"
                : "View All 11 Belagavi & 12 ASI Karnataka Benchmarks (WR0001–WR0037)"}
            </button>
            <button
              type="button"
              className="btn-outline-subtle"
              onClick={async () => {
                const next = !mlForecastOpen;
                setMlForecastOpen(next);
                if (next && !mlData) {
                  try {
                    setMlError("");
                    const res = await fetchBelagaviModelForecast(mlYear);
                    setMlData(res);
                  } catch (err) {
                    setMlError(err.message || "Failed to load ML forecast.");
                  }
                }
              }}
            >
              {mlForecastOpen
                ? "Hide Belagavi ML Peak Crowd Forecast"
                : "View Belagavi ML Peak Crowd Forecast (2010–2030 Model)"}
            </button>
          </div>
          {mlError && (
            <p className="results-context-msg" style={{ marginTop: "0.5rem" }}>
              {mlError}
            </p>
          )}
          {mlForecastOpen && mlData && (
            <div style={{ marginTop: "0.75rem" }}>
              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  alignItems: "center",
                  gap: "0.5rem",
                  marginBottom: "0.45rem",
                }}
              >
                <strong style={{ fontSize: "0.9rem" }}>
                  {mlData.info.model_name} (Train{" "}
                  {mlData.info.training_years} · Test 2027–2030 R²{" "}
                  {
                    mlData.info.evaluation_metrics
                      ?.observed_to_projected_2027_2030?.r2
                  }{" "}
                  · MAPE{" "}
                  {
                    mlData.info.evaluation_metrics
                      ?.observed_to_projected_2027_2030?.mape_pct
                  }
                  %)
                </strong>
                <label style={{ fontSize: "0.85rem" }}>
                  Forecast Year:{" "}
                  <select
                    value={mlYear}
                    onChange={async (e) => {
                      const nextYear = Number(e.target.value);
                      setMlYear(nextYear);
                      try {
                        setMlError("");
                        const res = await fetchBelagaviModelForecast(nextYear);
                        setMlData(res);
                      } catch (err) {
                        setMlError(
                          err.message || "Failed to load ML forecast."
                        );
                      }
                    }}
                  >
                    {[2024, 2025, 2026, 2027, 2028, 2029, 2030, 2031].map(
                      (yr) => (
                        <option key={yr} value={yr}>
                          {yr}
                        </option>
                      )
                    )}
                  </select>
                </label>
              </div>
              <ul className="reasons-list" style={{ marginTop: "0.35rem" }}>
                {mlData.forecast.predictions.map((item) => (
                  <li key={item.site}>
                    <strong>{item.site}</strong> ({item.peak_season},{" "}
                    {item.peak_window}) — {item.crowd_level} · Predicted:{" "}
                    <strong>
                      {item.predicted_peak_crowd.toLocaleString()}
                    </strong>{" "}
                    (95% CI:{" "}
                    {item.prediction_interval_95.lower.toLocaleString()}–
                    {item.prediction_interval_95.upper.toLocaleString()})
                    {item.dataset_reference
                      ? ` · CSV (${
                          item.dataset_reference.data_status
                        }): ${item.dataset_reference.modeled_peak_crowd.toLocaleString()}`
                      : ""}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {benchmarksError && (
            <p className="results-context-msg" style={{ marginTop: "0.5rem" }}>
              {benchmarksError}
            </p>
          )}
          {benchmarksOpen && benchmarksData && (
            <div style={{ marginTop: "0.75rem" }}>
              <p className="results-context-msg">
                <strong>Belagavi District 2024 Tourist Places (11 records):</strong>
              </p>
              <ul className="reasons-list" style={{ marginTop: "0.35rem" }}>
                {benchmarksData.belagavi.attractions.map((item) => (
                  <li key={item.record_id}>
                    <strong>{item.attraction_name}</strong> ({item.record_id}) —{" "}
                    {item.relative_crowd_level} ·{" "}
                    {item.total_visitors.toLocaleString()} visits (2024)
                  </li>
                ))}
              </ul>
              <p className="results-context-msg" style={{ marginTop: "0.65rem" }}>
                <strong>
                  ASI Karnataka Monuments (FY2024-25 &amp; FY2025-26):
                </strong>
              </p>
              <ul className="reasons-list" style={{ marginTop: "0.35rem" }}>
                {benchmarksData.asi.monuments.map((item) => (
                  <li key={item.record_id}>
                    <strong>{item.attraction_name}</strong> ({item.record_id},{" "}
                    {item.reporting_period}) — {item.relative_crowd_level} ·{" "}
                    {item.total_visitors.toLocaleString()} visits
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </details>
    ) : null;

  if (isExploreMode) {
    return (
      <section
        className="results-workspace explore-results-mode"
        aria-live="polite"
      >
        <ExploreCatalogView
          vResponse={vResponse}
          destinationLabel={displayDestination}
          liveCrowdState={liveCrowdState}
          originLabel={originLabel}
          onApplyOriginInExplore={onApplyOriginInExplore}
          onUseGpsInExplore={onUseGpsInExplore}
          gpsLoading={gpsLoading}
          onOpenDetails={onOpenDetails}
          onOpenExploreModal={onOpenExploreModal}
          onSearchDestination={onSearchExploreDestination}
          onBackHome={onBackHome}
          showMap={showMap}
          mapVisible={mapVisible}
          onToggleMap={() => setMapVisible((prev) => !prev)}
          crowdPredictorElement={crowdPredictorSection}
          mapElement={
            <BelagaviMap
              recommendations={vResponse.recommendations}
              heatmapPoints={vResponse.heatmap_points || []}
              originCoordinates={vResponse.resolved_origin_coordinates}
              originResolutionStatus={vResponse.origin_resolution_status}
              originLabel={vResponse.request_summary?.location}
              selectedVenueId={selectedVenueId}
              onSelectVenue={(venueId) => onSelectVenueId(venueId)}
              onJumpToVenue={(venueId) => {
                const matchRec = (vResponse.recommendations || []).find(
                  (r) => r.venue?.id === venueId
                );
                if (matchRec && onOpenDetails) onOpenDetails(matchRec);
              }}
            />
          }
        />
      </section>
    );
  }

  return (
    <section
      className="results-workspace planner-results-mode"
      aria-live="polite"
    >
      <div className="planner-results-bg-wrap" aria-hidden="true">
        <img
          src="/images/venues/godachinmalki-falls.jpg"
          alt=""
          className="planner-results-bg-img"
        />
        <div className="planner-results-bg-veil" />
      </div>

      <div className="results-header">
        <div className="results-heading-group">
          <div className="results-title-row">
            <h2>Your Personalized Experiences</h2>
            <span className="result-count-badge">
              {hasInterestFilter
                ? `${deckRecommendations.length} matching`
                : `${vResponse.total_matches} ${
                    vResponse.total_matches === 1 ? "destination" : "destinations"
                  }`}
            </span>
          </div>
          <p className="results-subtitle">
            {isSample
              ? "Sample demonstration results using fictional venues."
              : `Tailored to ${
                  vResponse.request_summary?.location || "Belagavi"
                }${
                  vResponse.request_summary?.max_distance_km
                    ? ` within ${vResponse.request_summary.max_distance_km} km`
                    : ""
                }.`}
          </p>
        </div>

        <div className="results-header-actions">
          {onBackHome && (
            <button
              type="button"
              className="btn-outline-subtle"
              onClick={onBackHome}
            >
              ← Home
            </button>
          )}
          {onOpenPlannerModal && (
            <button
              type="button"
              className="btn-outline-subtle"
              onClick={onOpenPlannerModal}
            >
              Edit Preferences
            </button>
          )}
          <button
            type="button"
            className={`btn-outline-subtle ${locationCrowdOpen ? "active" : ""}`}
            aria-expanded={locationCrowdOpen}
            onClick={() => setLocationCrowdOpen((prev) => !prev)}
          >
            ⚙ Location &amp; Crowd Settings
          </button>
          {!isSample &&
            (isGenericBelagaviOrigin ||
              vResponse.origin_resolution_status === "failed_or_missing") &&
            !locationCrowdOpen && (
              <button
                type="button"
                className="btn-outline-subtle compact-origin-prompt-btn"
                onClick={() => setLocationCrowdOpen(true)}
              >
                Add starting location for road distance
              </button>
            )}
          {liveCrowdState?.sharingActive && (
            <button
              type="button"
              className="btn-outline-subtle live-optin-stop-mini"
              onClick={liveCrowdState.stopSharing}
            >
              ● Sharing Active · Stop Sharing
            </button>
          )}
          {showMap && vResponse.total_matches > 0 && (
            <button
              type="button"
              className={`btn-outline-subtle ${mapVisible ? "active" : ""}`}
              onClick={() => setMapVisible((prev) => !prev)}
              aria-pressed={mapVisible}
            >
              {mapVisible ? "Hide Map" : "Show Map"}
            </button>
          )}
        </div>
      </div>

      {/* Collapsible Location & Crowd Settings drawer — hidden by default so recommendations appear immediately at top */}
      {locationCrowdOpen && !isSample && (
        <div className="planner-location-crowd-drawer" role="region" aria-label="Location and Crowd Settings">
          <div className="planner-settings-row">
            <form
              className="planner-origin-form"
              onSubmit={(e) => {
                e.preventDefault();
                if (onApplyOriginInPlanner) {
                  onApplyOriginInPlanner(plannerOriginDraft);
                }
              }}
            >
              <label htmlFor="plannerDrawerOriginInput">Starting Locality</label>
              <div className="exp-origin-inputs">
                <input
                  id="plannerDrawerOriginInput"
                  type="text"
                  value={plannerOriginDraft}
                  onChange={(e) => setPlannerOriginDraft(e.target.value)}
                  placeholder="e.g. Tilakwadi, Hindwadi, Sadashiva Nagar"
                />
                <button type="submit" className="btn-outline-subtle">
                  Apply Location
                </button>
                {vResponse.origin_resolution_status !== "user_coordinates" &&
                  (onUseGpsInPlanner || onUseBrowserGps) && (
                    <button
                      type="button"
                      className="btn-outline-subtle"
                      onClick={onUseGpsInPlanner || onUseBrowserGps}
                      disabled={gpsLoading}
                    >
                      {gpsLoading ? "Locating..." : "Refresh Location"}
                    </button>
                  )}
              </div>
              <small className="exp-origin-status">
                {vResponse.origin_resolution_status === "user_coordinates"
                  ? "Using verified Browser GPS coordinates for road distances and ETAs."
                  : vResponse.origin_resolution_status === "geocoded_locality"
                  ? `Using locality: ${vResponse.request_summary?.location}`
                  : vResponse.origin_resolution_message ||
                    "Starting locality is unset — add one or allow GPS to calculate road distances and ETAs."}
              </small>
            </form>
          </div>

          <div className="planner-secondary-settings-toggles">
            {onToggleSyntheticPreview && vResponse.total_matches > 0 && (
              <button
                type="button"
                className={`btn-outline-subtle ${vResponse.is_synthetic_preview ? "active" : ""}`}
                onClick={onToggleSyntheticPreview}
              >
                {vResponse.is_synthetic_preview ? "Switch to Real-Data Mode" : "Enable Synthetic Heatmap Preview"}
              </button>
            )}
            <span className="tag neutral">
              {vResponse.travel_time_data_available
                ? "Road Route Estimates Only (Not Live Traffic)"
                : "Set origin for road ETA estimates"}
            </span>
          </div>

          {liveCrowdState && (
            <LiveCrowdOptInPanel liveState={liveCrowdState} compact />
          )}
        </div>
      )}

      {vResponse.is_synthetic_preview && (
        <div className="alert warn" role="status" style={{ marginTop: "0.75rem" }}>
          <strong>Synthetic Test Heatmap Preview Active:</strong> Places without real historical
          datasets display deterministic <code>synthetic_test</code> estimates for visual heatmap
          testing only (not random numbers, not real-world visitor counts).
        </div>
      )}

      {zeroInterestOverlap && !hasAnyMainMatches && excludedInterestMatches.length === 0 && (
        <div className="alert empty">
          <strong>
            No direct or related matches found for (
            {vResponse.request_summary.interests.join(", ")})
          </strong>{" "}
          within your current filters. Other suggestions in the area that fit
          your time, budget, and distance are shown below.
        </div>
      )}

      {/* MAIN RECOMMENDATION CARDS */}
      {!hasAnyMainMatches ? (
        <div className="alert empty" style={{ marginTop: "1rem" }}>
          <div className="empty-with-expand">
            <div>
              <strong>
                {isWaterfallSearch
                  ? `No waterfalls fit your selected ${
                      vResponse.request_summary?.max_distance_km || 15
                    } km radius and constraints.`
                  : `No destinations${
                      hasInterestFilter
                        ? ` matching (${vResponse.request_summary.interests.join(
                            ", "
                          )})`
                        : ""
                    } fit all your current travel constraints.`}
              </strong>
              {remainingExcluded.length > 0 && (
                <span>
                  {" "}
                  See {remainingExcluded.length} matching destination
                  {remainingExcluded.length === 1 ? "" : "s"} in{" "}
                  <strong>MORE PLACES TO EXPLORE</strong> below with exact
                  constraint explanations.
                </span>
              )}
            </div>
            {hasRadiusExcluded && onExpandRadius && (
              <button
                type="button"
                className="btn-outline-subtle expand-radius-btn"
                onClick={() => onExpandRadius(120)}
              >
                Expand Radius to 120 km
              </button>
            )}
          </div>
        </div>
      ) : (
        <div className="planner-deck-shell">
          <StackedRecommendationDeck
            recommendations={deckRecommendations}
            activeIndex={deckIndex}
            onChangeIndex={(nextIdx) => {
              if (onChangeDeckIndex) onChangeDeckIndex(nextIdx);
              const nextRec = deckRecommendations[nextIdx];
              if (nextRec?.venue?.id) {
                onSelectVenueId(nextRec.venue.id);
              }
            }}
            onSelectCard={onOpenDetails}
            savedVenueIds={savedVenueIds}
            onToggleSaveVenue={onToggleSaveVenue}
          />

          {showMap && mapVisible && (
            <div id="results-map-panel" className="planner-map-drawer">
              <BelagaviMap
                recommendations={mapRecommendations}
                heatmapPoints={vResponse.heatmap_points || []}
                originCoordinates={vResponse.resolved_origin_coordinates}
                originResolutionStatus={vResponse.origin_resolution_status}
                originLabel={vResponse.request_summary?.location}
                selectedVenueId={selectedVenueId}
                onSelectVenue={(venueId) => {
                  onSelectVenueId(venueId);
                  const idx = deckRecommendations.findIndex(
                    (r) => r.venue?.id === venueId
                  );
                  if (idx >= 0 && onChangeDeckIndex) {
                    onChangeDeckIndex(idx);
                  }
                }}
                onJumpToVenue={(venueId) => {
                  const idx = deckRecommendations.findIndex(
                    (r) => r.venue?.id === venueId
                  );
                  if (idx >= 0 && onChangeDeckIndex) {
                    onChangeDeckIndex(idx);
                  }
                }}
              />
            </div>
          )}
        </div>
      )}

      {/* COMPLETE WATERFALL CATALOGUE — Below main recommendation cards, over blurred waterfall backdrop */}
      {isWaterfallSearch && allWaterfallCatalogueCards.length > 0 && (
        <section
          className="all-waterfalls-backdrop-section"
          aria-label="All Waterfalls Catalogue"
        >
          <div className="all-waterfalls-bg-wrap" aria-hidden="true">
            <img
              src="/images/venues/godachinmalki-falls.jpg"
              alt=""
              className="all-waterfalls-bg-img"
            />
            <div className="all-waterfalls-bg-veil" />
          </div>

          <div className="all-waterfalls-inner">
            <h3 className="all-waterfalls-heading">
              ALL WATERFALLS ({allWaterfallCatalogueCards.length})
            </h3>

            <StackedRecommendationDeck
              recommendations={allWaterfallCatalogueCards}
              activeIndex={allWaterfallsDeckIdx}
              onChangeIndex={(nextIdx) => {
                setAllWaterfallsDeckIdx(nextIdx);
                const nextRec = allWaterfallCatalogueCards[nextIdx];
                if (nextRec?.venue?.id) {
                  onSelectVenueId(nextRec.venue.id);
                }
              }}
              onSelectCard={onOpenDetails}
              savedVenueIds={savedVenueIds}
              onToggleSaveVenue={onToggleSaveVenue}
            />
          </div>
        </section>
      )}

      {/* OTHER CONSTRAINTS-PASSING SUGGESTIONS (when interest filter excludes fallback places from main deck) */}
      {hasInterestFilter && otherSuggestions.length > 0 && (
        <details
          className="fallback-drawer nearby-alternatives-drawer"
          open={suggestionsExpanded}
          onToggle={(e) => setSuggestionsExpanded(e.currentTarget.open)}
        >
          <summary className="drawer-toggle">
            <span>
              OTHER AREA SUGGESTIONS{" "}
              <span className="tier-count">({otherSuggestions.length})</span>
            </span>
            <span className="drawer-sub-note">
              Places fitting your constraints that do not directly match &ldquo;
              {vResponse.request_summary?.interests?.join(", ")}&rdquo;
            </span>
          </summary>
          <div className="travel-cards-grid" style={{ marginTop: "0.85rem" }}>
            {otherSuggestions.map((rec) => (
              <VenueCard
                key={rec.venue.id}
                rec={rec}
                isSelectedOnMap={selectedVenueId === rec.venue.id}
                onFocusMap={handleLocateFromCard}
                onOpenDetails={onOpenDetails}
                isSaved={savedVenueIds.has(rec.venue.id)}
                onToggleSave={onToggleSaveVenue}
              />
            ))}
          </div>
        </details>
      )}

      {/* MORE PLACES TO EXPLORE — Strictly BELOW all main recommendation cards for non-waterfall excluded matches */}
      {remainingExcluded.length > 0 && (
        <section
          className="more-places-section"
          aria-label="More Places to Explore"
        >
          <div className="more-places-header">
            <div className="more-places-title-group">
              <div className="more-places-title-row">
                <h3>MORE PLACES TO EXPLORE</h3>
                <span className="more-places-count-badge">
                  {remainingExcluded.length} filtered destination
                  {remainingExcluded.length === 1 ? "" : "s"}
                </span>
              </div>
              <p className="more-places-supporting">
                Some destinations matched your interests but did not meet all
                your selected travel constraints.
              </p>
            </div>

            <div className="more-places-actions">
              {hasRadiusExcluded && onExpandRadius && (
                <button
                  type="button"
                  className="btn-outline-subtle expand-radius-btn"
                  onClick={() => onExpandRadius(120)}
                >
                  Expand Radius to 120 km
                </button>
              )}
              <button
                type="button"
                className="more-places-toggle-btn"
                aria-expanded={morePlacesOpen}
                onClick={() => setMorePlacesOpen((prev) => !prev)}
              >
                {morePlacesOpen
                  ? "Collapse"
                  : `Expand (${remainingExcluded.length})`}
              </button>
            </div>
          </div>

          {morePlacesOpen && (
            <div className="more-places-grid">
              {remainingExcluded.map((ex) => (
                <ExcludedDestinationCard
                  key={`${ex.venue_id}-${ex.exclusion_reason}`}
                  ex={ex}
                  detailRec={buildExcludedDetailRec(ex, extendedById)}
                  onOpenDetails={onOpenDetails}
                />
              ))}
            </div>
          )}
        </section>
      )}

      {crowdPredictorSection}
    </section>
  );
}
