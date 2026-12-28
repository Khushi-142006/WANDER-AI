import React, { useState } from "react";
import { API_BASE_URL } from "../constants/plannerConfig";
import VenueCard from "./VenueCard";
import CustomizeDrawer from "./CustomizeDrawer";
import ResultsSection from "./ResultsSection";
import { LegacyDatasetView, LegacyFinderView } from "./LegacyWorkspace";

export function MyDiscoveriesView({
  savedRecommendations,
  onToggleSaveVenue,
  onOpenSavedDetails,
  onExploreNearSaved,
  onClearSaved,
  onBackToExplore,
}) {
  return (
    <section className="page-section">
      <div className="section-banner">
        <div>
          <span className="section-kicker">Your Saved Collection</span>
          <h2>
            My Discoveries{" "}
            <span className="result-count-badge">
              {savedRecommendations.length}{" "}
              {savedRecommendations.length === 1 ? "place" : "places"}
            </span>
          </h2>
          <p className="results-subtitle">
            Places you bookmarked from Belagavi discovery results. Entry prices
            and route estimates reflect the query snapshot when saved.
          </p>
        </div>
        <div className="inline-controls">
          {savedRecommendations.length > 0 && (
            <button
              type="button"
              className="btn-outline-subtle"
              onClick={onClearSaved}
            >
              Clear All
            </button>
          )}
          <button
            type="button"
            className="btn-primary-forest"
            onClick={onBackToExplore}
          >
            Back to Explore
          </button>
        </div>
      </div>

      {savedRecommendations.length === 0 ? (
        <div className="empty-discoveries">
          <h3>No saved places yet</h3>
          <p>
            Explore Belagavi destinations and click <strong>Save</strong> on any
            recommendation card to keep it here while comparing options.
          </p>
          <button
            type="button"
            className="btn-primary-forest"
            onClick={onBackToExplore}
          >
            Explore Belagavi Now
          </button>
        </div>
      ) : (
        <div className="travel-cards-grid">
          {savedRecommendations.map((rec) => {
            const areaHint =
              rec.venue?.location_details?.locality ||
              rec.venue?.location_details?.taluk ||
              (typeof rec.venue?.location === "string" &&
                rec.venue.location.trim()) ||
              "Belagavi";
            return (
              <div key={rec.venue.id} className="saved-discovery-wrap">
                <VenueCard
                  rec={rec}
                  onOpenDetails={onOpenSavedDetails}
                  isSaved
                  onToggleSave={onToggleSaveVenue}
                />
                {onExploreNearSaved && (
                  <div className="saved-revisit-bar">
                    <span>Explore more places near {areaHint}</span>
                    <button
                      type="button"
                      className="btn-outline-subtle btn-compact"
                      onClick={() => onExploreNearSaved(areaHint)}
                    >
                      Explore near here
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}

export function AboutAndDemosView({
  healthState,
  onRecheckHealth,
  demoProps,
  sampleProps,
  legacyFinderProps,
  legacyDatasetProps,
}) {
  const [activeSubMode, setActiveSubMode] = useState("overview");

  return (
    <section className="page-section">
      <div className="about-header">
        <div>
          <span className="section-kicker">WANDER-AI · The Living Atlas</span>
          <h2>Context-Aware Travel Discovery</h2>
          <p className="results-subtitle">
            Built to answer &ldquo;What can I do right now?&rdquo; around
            Belagavi using real route estimates, verified provenance, and
            transparent rule-based logic.
          </p>
        </div>

        <div className="about-tools-cluster">
          {healthState && (
            <button
              type="button"
              className={`api-dot-btn ${
                healthState.loading ? "" : healthState.ok ? "ok" : "error"
              }`}
              onClick={onRecheckHealth}
              title={
                healthState.ok
                  ? `FastAPI backend healthy (${API_BASE_URL}) — click to re-check`
                  : healthState.error || "Backend offline — click to retry"
              }
            >
              <span className="api-dot" aria-hidden="true" />
              <span>
                {healthState.loading
                  ? "Checking backend..."
                  : healthState.ok
                  ? "Backend Online"
                  : "Backend Offline"}
              </span>
            </button>
          )}

          <div className="mode-switcher" role="tablist" aria-label="About and Demo modes">
          <button
            type="button"
            role="tab"
            aria-selected={activeSubMode === "overview"}
            className={`mode-pill ${activeSubMode === "overview" ? "active" : ""}`}
            onClick={() => setActiveSubMode("overview")}
          >
            Overview &amp; Honesty
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeSubMode === "sample-venues"}
            className={`mode-pill ${activeSubMode === "sample-venues" ? "active" : ""}`}
            onClick={() => {
              setActiveSubMode("sample-venues");
              demoProps.onActivateSampleVenues();
            }}
          >
            Sample Venues (Demo)
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeSubMode === "legacy-finder"}
            className={`mode-pill ${activeSubMode === "legacy-finder" ? "active" : ""}`}
            onClick={() => setActiveSubMode("legacy-finder")}
          >
            Legacy Finder (Demo)
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeSubMode === "legacy-dataset"}
            className={`mode-pill ${activeSubMode === "legacy-dataset" ? "active" : ""}`}
            onClick={() => setActiveSubMode("legacy-dataset")}
          >
            Legacy Dataset
          </button>
        </div>
        </div>
      </div>

      {activeSubMode === "overview" && (
        <div className="about-grid">
          <article className="about-card">
            <span className="about-card-num">01</span>
            <h3>Rule-Based Context Engine</h3>
            <p>
              WANDER-AI filters and ranks destinations deterministically from
              your time, per-person budget, group size, radius, interests, and
              facility filters — scoring Interests (/30), Distance &amp; Weather
              (/20), Budget (/15), Time (/15), Opening Guidance (/10), Category
              (/5), and Facilities (/5). It uses transparent rules rather than
              trained machine learning.
            </p>
          </article>
          <article className="about-card">
            <span className="about-card-num">02</span>
            <h3>Browser GPS &amp; Locality Lookup</h3>
            <p>
              Enable Browser GPS for coordinate-based routing, or type any
              recognized Belagavi locality (such as Tilakwadi, Hindwadi, or
              Gokak) resolved via OpenStreetMap Nominatim. Entering a manual
              locality always overrides prior GPS coordinates.
            </p>
          </article>
          <article className="about-card">
            <span className="about-card-num">03</span>
            <h3>OpenRouteService Road Estimates</h3>
            <p>
              When both your starting spot and venue have verified coordinates,
              outbound and return road distances and durations are computed via
              HeiGIT OpenRouteService, leaving exact remaining exploration time
              clearly visible. Route times are estimates, never live traffic.
            </p>
          </article>
          <article className="about-card">
            <span className="about-card-num">04</span>
            <h3>Strict Data Integrity &amp; Demo Isolation</h3>
            <p>
              Real-world Belagavi listings carry source citations to official
              tourism portals, venue sites, and OpenStreetMap. Unknown fees,
              hours, or facilities are never guessed. Fictional sample and legacy
              testing tools remain cleanly isolated under the tabs above.
            </p>
          </article>
        </div>
      )}

      {activeSubMode === "sample-venues" && (
        <div className="workspace-stack">
          <div className="alert empty">
            <strong>Sample / Demo Mode Only</strong> — Uses fictional sample
            venues (<code>POST /venue-recommendations</code>). Never mixed with
            Belagavi real-world preview data.
          </div>
          <CustomizeDrawer {...sampleProps} isBelagaviTab={false} />
          {demoProps.vValidationError && (
            <div className="alert error" role="alert">
              <strong>Validation Error:</strong> {demoProps.vValidationError}
            </div>
          )}
          {demoProps.vApiError && (
            <div className="alert error" role="alert">
              <strong>Backend / API Error:</strong> {demoProps.vApiError}
            </div>
          )}
          {demoProps.vLoading && (
            <div className="loading-state" role="status">
              Evaluating sample dataset...
            </div>
          )}
          {!demoProps.vLoading && (
            <ResultsSection
              vResponse={demoProps.vResponse}
              zeroInterestOverlap={demoProps.zeroInterestOverlap}
              activeSelectedOfferings={demoProps.activeSelectedOfferings}
              onToggleCardOffering={demoProps.onToggleCardOffering}
              selectedVenueId={demoProps.selectedVenueId}
              onSelectVenueId={demoProps.onSelectVenueId}
              onOpenDetails={demoProps.onOpenDetails}
              savedVenueIds={demoProps.savedVenueIds}
              onToggleSaveVenue={demoProps.onToggleSaveVenue}
              showMap={false}
            />
          )}
        </div>
      )}

      {activeSubMode === "legacy-finder" && (
        <LegacyFinderView {...legacyFinderProps} />
      )}

      {activeSubMode === "legacy-dataset" && (
        <LegacyDatasetView {...legacyDatasetProps} />
      )}
    </section>
  );
}
