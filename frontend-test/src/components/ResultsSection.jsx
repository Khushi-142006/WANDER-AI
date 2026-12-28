import React, { useEffect, useState } from "react";
import { fetchCrowdBenchmarks } from "../services/api";
import BelagaviMap from "./BelagaviMap";
import VenueCard from "./VenueCard";

export default function ResultsSection({
  vResponse,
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
}) {
  const [mapVisible, setMapVisible] = useState(true);
  const [suggestionsExpanded, setSuggestionsExpanded] = useState(false);
  const [benchmarksOpen, setBenchmarksOpen] = useState(false);
  const [benchmarksData, setBenchmarksData] = useState(null);
  const [benchmarksError, setBenchmarksError] = useState("");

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

  const onlySuggestionsFound =
    bestMatches.length === 0 &&
    neutralPlaces.length === 0 &&
    morePlaces.length === 0 &&
    otherSuggestions.length > 0;

  useEffect(() => {
    setSuggestionsExpanded(onlySuggestionsFound);
  }, [vResponse, onlySuggestionsFound]);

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
  const isGenericBelagaviOrigin =
    rawOrigin.toLowerCase() === "belagavi" &&
    vResponse.origin_resolution_status !== "user_coordinates";

  return (
    <section className="results-workspace" aria-live="polite">
      <div className="results-header">
        <div className="results-heading-group">
          <div className="results-title-row">
            <h2>Places worth exploring.</h2>
            <span className="result-count-badge">
              {vResponse.total_matches}{" "}
              {vResponse.total_matches === 1 ? "destination" : "destinations"}
            </span>
          </div>
          <p className="results-subtitle">
            {isSample
              ? "Sample demonstration results using fictional venues."
              : `Curated matches from ${
                  vResponse.request_summary?.location || "Belagavi"
                }${
                  vResponse.request_summary?.max_distance_km
                    ? ` within ${vResponse.request_summary.max_distance_km} km`
                    : ""
                }.`}
          </p>
        </div>

        <div className="results-header-actions">
          {onToggleSyntheticPreview && vResponse.total_matches > 0 && (
            <button
              type="button"
              className={`btn-outline-subtle ${vResponse.is_synthetic_preview ? "active" : ""}`}
              onClick={onToggleSyntheticPreview}
              title="Toggle deterministic synthetic_test heatmap preview for unrecorded places"
            >
              {vResponse.is_synthetic_preview ? "Real-Data Mode" : "Heatmap Preview"}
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

      {/* Visually secondary technical/provenance summary */}
      <details className="results-context-details">
        <summary>
          <span>
            {isSample ? "Sample Demo Dataset" : "WANDER-AI Living Atlas"} ·{" "}
            {vResponse.travel_time_data_available
              ? "Road route estimates included (not live traffic)"
              : "Add a specific locality or GPS for road-route estimates"}
          </span>
          <span className="context-toggle-hint">About these results</span>
        </summary>
        <div className="results-context-body">
          <p className="results-context-msg">{vResponse.message}</p>
          <div className="results-meta-pills">
            <span className={`tag ${isSample ? "warn" : "ok"}`}>
              {isSample ? "Sample / Demo Data" : "Real-World Provenance"}
            </span>
            <span className="tag neutral">
              {vResponse.travel_time_data_available
                ? "Road Route Estimates Only (Not Live Traffic)"
                : "Enter a locality or use GPS for available road estimates"}
            </span>
            {vResponse.origin_resolution_status === "geocoded_locality" &&
              vResponse.resolved_origin_coordinates && (
                <span className="tag ok">
                  Origin pinned:{" "}
                  {vResponse.resolved_origin_coordinates.latitude.toFixed(4)},{" "}
                  {vResponse.resolved_origin_coordinates.longitude.toFixed(4)}
                </span>
              )}
          </div>
        </div>
      </details>

      {/* Friendly starting location prompt when origin is only "Belagavi" or could not resolve */}
      {!isSample && isGenericBelagaviOrigin && (
        <div className="alert info origin-tip-banner">
          <div>
            <strong>Add a specific starting spot for route times:</strong>{" "}
            Searching from general <em>&ldquo;Belagavi&rdquo;</em> shows places
            across the district without road ETA calculations. Enter a locality
            like <strong>Tilakwadi</strong>, <strong>Hindwadi</strong>, or{" "}
            <strong>Sadashiva Nagar</strong> in <em>Starting from</em>, or allow
            Browser GPS.
          </div>
          {onUseBrowserGps && (
            <button
              type="button"
              className="btn-outline-subtle"
              onClick={onUseBrowserGps}
              disabled={gpsLoading}
            >
              {gpsLoading ? "Locating..." : "Use Browser GPS"}
            </button>
          )}
        </div>
      )}

      {!isSample &&
        !isGenericBelagaviOrigin &&
        vResponse.origin_resolution_status === "failed_or_missing" &&
        vResponse.origin_resolution_message && (
          <div className="alert info">
            <strong>Starting location note:</strong>{" "}
            {vResponse.origin_resolution_message}
          </div>
        )}

      {vResponse.is_synthetic_preview && (
        <div className="alert warn" role="status" style={{ marginTop: "0.75rem" }}>
          <strong>Synthetic Test Heatmap Preview Active:</strong> Places without real historical
          datasets display deterministic <code>synthetic_test</code> estimates for visual heatmap
          testing only (not random numbers, not real-world visitor counts).
        </div>
      )}

      {zeroInterestOverlap && (
        <div className="alert empty">
          <strong>
            No direct or related matches found for (
            {vResponse.request_summary.interests.join(", ")})
          </strong>{" "}
          within your current filters. Other suggestions in the area that fit
          your time, budget, and distance are shown below.
        </div>
      )}

      {vResponse.excluded_interest_matches &&
        vResponse.excluded_interest_matches.length > 0 && (
          <details className="excluded-drawer">
            <summary>
              {vResponse.excluded_interest_matches.length} matching{" "}
              {vResponse.excluded_interest_matches.length === 1
                ? "place was"
                : "places were"}{" "}
              filtered out by your radius, budget, or time limit
            </summary>
            <ul className="reasons-list" style={{ marginTop: "0.5rem" }}>
              {vResponse.excluded_interest_matches.map((ex) => (
                <li key={ex.venue_id}>
                  <strong>{ex.venue_name}</strong> (matched{" "}
                  {ex.matched_interests.join(", ")}): {ex.exclusion_reason}
                </li>
              ))}
            </ul>
          </details>
        )}

      {vResponse.total_matches === 0 ? (
        <div className="alert empty">
          <strong>No matching places found right now.</strong> Try widening
          your travel radius, increasing your time window, or clearing an
          interest filter.
        </div>
      ) : (
        <div
          className={`explore-split ${
            showMap && mapVisible ? "with-map" : "single-col"
          }`}
        >
          <div className="explore-cards-col">
            {bestMatches.length > 0 && (
              <section className="tier-section" aria-label="Best Matches">
                <div className="tier-header">
                  <div>
                    <h3 className="tier-title">
                      Best Matches{" "}
                      <span className="tier-count">({bestMatches.length})</span>
                    </h3>
                    <p className="tier-desc">
                      Places that directly match your selected interests and
                      context.
                    </p>
                  </div>
                </div>
                <div className="travel-cards-grid">
                  {bestMatches.map((rec, idx) => (
                    <VenueCard
                      key={rec.venue.id}
                      rec={rec}
                      isSelectedOnMap={selectedVenueId === rec.venue.id}
                      onFocusMap={handleLocateFromCard}
                      onOpenDetails={onOpenDetails}
                      isSaved={savedVenueIds.has(rec.venue.id)}
                      onToggleSave={onToggleSaveVenue}
                      isTopMatch={idx === 0}
                    />
                  ))}
                </div>
              </section>
            )}

            {neutralPlaces.length > 0 && (
              <section
                className="tier-section"
                aria-label="Places to Explore"
              >
                <div className="tier-header">
                  <div>
                    <h3 className="tier-title">
                      Places to Explore{" "}
                      <span className="tier-count">
                        ({neutralPlaces.length})
                      </span>
                    </h3>
                    <p className="tier-desc">
                      {hasInterestFilter
                        ? "Places matching your time, budget, and travel window."
                        : "Places matching your time, budget, and distance settings — add an interest above to highlight Best Matches."}
                    </p>
                  </div>
                </div>
                <div className="travel-cards-grid">
                  {neutralPlaces.map((rec) => (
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
              </section>
            )}

            {morePlaces.length > 0 && (
              <section
                className="tier-section"
                aria-label="More Places to Explore"
              >
                <div className="tier-header">
                  <div>
                    <h3 className="tier-title">
                      More Places to Explore{" "}
                      <span className="tier-count">({morePlaces.length})</span>
                    </h3>
                    <p className="tier-desc">
                      Related experiences with overlapping themes that also fit
                      your filters.
                    </p>
                  </div>
                </div>
                <div className="travel-cards-grid">
                  {morePlaces.map((rec, idx) => (
                    <VenueCard
                      key={rec.venue.id}
                      rec={rec}
                      isSelectedOnMap={selectedVenueId === rec.venue.id}
                      onFocusMap={handleLocateFromCard}
                      onOpenDetails={onOpenDetails}
                      isSaved={savedVenueIds.has(rec.venue.id)}
                      onToggleSave={onToggleSaveVenue}
                      isTopMatch={bestMatches.length === 0 && idx === 0}
                    />
                  ))}
                </div>
              </section>
            )}

            {otherSuggestions.length > 0 && (
              <details
                className="fallback-drawer"
                open={suggestionsExpanded}
                onToggle={(e) => setSuggestionsExpanded(e.currentTarget.open)}
              >
                <summary className="drawer-toggle">
                  <span>
                    Other Suggestions{" "}
                    <span className="tier-count">
                      ({otherSuggestions.length})
                    </span>
                  </span>
                  <span className="drawer-sub-note">
                    {suggestionsExpanded ? "Collapse" : "Show area suggestions"}
                  </span>
                </summary>
                <p className="tier-desc" style={{ marginTop: "0.45rem" }}>
                  These places fit your time, budget, and travel radius, though
                  they do not directly match &ldquo;
                  {vResponse.request_summary?.interests?.join(", ") ||
                    "your interest query"}
                  &rdquo;.
                </p>
                <div
                  className="travel-cards-grid"
                  style={{ marginTop: "0.85rem" }}
                >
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
          </div>

          {showMap && mapVisible && (
            <div className="explore-map-col">
              <BelagaviMap
                recommendations={vResponse.recommendations}
                heatmapPoints={vResponse.heatmap_points || []}
                originCoordinates={vResponse.resolved_origin_coordinates}
                originResolutionStatus={vResponse.origin_resolution_status}
                originLabel={vResponse.request_summary?.location}
                selectedVenueId={selectedVenueId}
                onSelectVenue={handleSelectFromMap}
                onJumpToVenue={scrollToVenueCard}
              />
            </div>
          )}
        </div>
      )}

      {vResponse.suggested_visiting_order &&
        vResponse.suggested_visiting_order.length > 0 && (
          <details className="results-context-details" style={{ marginTop: "1.1rem" }}>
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
                  Dataset: {vResponse.crowd_predictor_summary?.dataset_record_count || 37} official annual records (WR0001–WR0037)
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
              <div style={{ marginTop: "0.65rem", display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
                {onToggleSyntheticPreview && (
                  <button
                    type="button"
                    className={`btn-outline-subtle ${vResponse.is_synthetic_preview ? "active" : ""}`}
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
                        setBenchmarksError(err.message || "Failed to load benchmarks.");
                      }
                    }
                  }}
                >
                  {benchmarksOpen
                    ? "Hide Official Dataset Benchmarks"
                    : "View All 11 Belagavi & 12 ASI Karnataka Benchmarks (WR0001–WR0037)"}
                </button>
              </div>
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
                        {item.relative_crowd_level} · {item.total_visitors.toLocaleString()}{" "}
                        visits (2024)
                      </li>
                    ))}
                  </ul>
                  <p className="results-context-msg" style={{ marginTop: "0.65rem" }}>
                    <strong>ASI Karnataka Monuments (FY2024-25 &amp; FY2025-26):</strong>
                  </p>
                  <ul className="reasons-list" style={{ marginTop: "0.35rem" }}>
                    {benchmarksData.asi.monuments.map((item) => (
                      <li key={item.record_id}>
                        <strong>{item.attraction_name}</strong> ({item.record_id}, {item.reporting_period}) —{" "}
                        {item.relative_crowd_level} · {item.total_visitors.toLocaleString()} visits
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          </details>
        )}
    </section>
  );
}
