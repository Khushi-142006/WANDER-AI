import React, { useState } from "react";
import { resolveVenueMedia } from "../constants/plannerConfig";
import BookmarkButton from "./BookmarkButton";

function CategoryVisualArtwork({ categories = [], placeType = "" }) {
  const joined = `${categories.join(" ")} ${placeType}`.toLowerCase();

  if (
    joined.includes("food") ||
    joined.includes("cafe") ||
    joined.includes("restaurant")
  ) {
    return (
      <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M17 8h1a4 4 0 1 1 0 8h-1" />
        <path d="M3 8h14v9a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4Z" />
        <line x1="6" y1="2" x2="6" y2="4" />
        <line x1="10" y1="2" x2="10" y2="4" />
        <line x1="14" y1="2" x2="14" y2="4" />
      </svg>
    );
  }
  if (
    joined.includes("adventure") ||
    joined.includes("kart") ||
    joined.includes("riding")
  ) {
    return (
      <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <circle cx="12" cy="12" r="9" />
        <polygon points="15.5 8.5 13.4 13.4 8.5 15.5 10.6 10.6 15.5 8.5" />
      </svg>
    );
  }
  if (
    joined.includes("unique") ||
    joined.includes("gaming") ||
    joined.includes("workshop")
  ) {
    return (
      <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="m12 3-1.9 5.8a2 2 0 0 1-1.3 1.3L3 12l5.8 1.9a2 2 0 0 1 1.3 1.3L12 21l1.9-5.8a2 2 0 0 1 1.3-1.3L21 12l-5.8-1.9a2 2 0 0 1-1.3-1.3Z" />
      </svg>
    );
  }
  if (
    joined.includes("fort") ||
    joined.includes("heritage") ||
    joined.includes("temple") ||
    joined.includes("landmark")
  ) {
    return (
      <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M3 21h18" />
        <path d="M5 21V9l7-4 7 4v12" />
        <path d="M9 21v-6h6v6" />
        <path d="M12 5V2" />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="m8 3 4 8 5-5 5 15H2L8 3z" />
    </svg>
  );
}

function getCategoryBannerTone(categories = []) {
  const first = (categories[0] || "").toLowerCase();
  if (first.includes("food")) return "tone-cafe";
  if (first.includes("adventure")) return "tone-adventure";
  if (first.includes("unique")) return "tone-unique";
  return "tone-nature";
}

function formatCollapsedEntryBadge(cost, entryCharge) {
  if (
    !cost.venue_entry_price_known ||
    cost.venue_entry_per_person_cost === null ||
    entryCharge?.pricing_unit === "unknown"
  ) {
    return { label: "Price unverified", tone: "warn" };
  }
  if (
    entryCharge?.pricing_unit === "free" ||
    Number(cost.venue_entry_group_cost) === 0
  ) {
    return { label: "Free entry", tone: "ok" };
  }
  return {
    label: `₹${cost.venue_entry_per_person_cost}/person`,
    tone: "neutral",
  };
}

export default function VenueCard({
  rec,
  isSelectedOnMap = false,
  onFocusMap,
  onOpenDetails,
  isSaved = false,
  onToggleSave,
  isTopMatch = false,
  compactExploreMode = false,
}) {
  const [imgFailed, setImgFailed] = useState(false);

  const { venue, cost_breakdown: cost } = rec;
  const media = !imgFailed ? resolveVenueMedia(venue) : null;
  const hasCoords =
    venue.coordinates && typeof venue.coordinates.latitude === "number";

  const isPartialKnownOnly =
    cost.has_unknown_price_component || !cost.is_final_total_confirmed;
  const isFallbackCard = rec.interest_match_type === "general_fallback";

  const primaryCategory = venue.discovery_categories?.[0] || "Destination";
  const placeTypeLabel = venue.place_type.replaceAll("_", " ");
  const entryBadge = formatCollapsedEntryBadge(cost, venue.entry_charge);
  const hasOfferingCosts =
    (rec.mandatory_offerings?.length || 0) > 0 ||
    (rec.selected_offerings?.length || 0) > 0 ||
    rec.primary_offering !== null;

  const shortCostHint =
    isPartialKnownOnly && Number(cost.total_group_cost) > 0
      ? `Known extras: ₹${cost.total_group_cost}`
      : isPartialKnownOnly && hasOfferingCosts
      ? "Some activity prices unknown"
      : !isPartialKnownOnly &&
        Number(cost.total_group_cost) > 0 &&
        cost.venue_entry_group_cost !== cost.total_group_cost
      ? `Est. ₹${cost.total_per_person_cost}/person total`
      : null;

  const roadSummary =
    rec.distance_type === "road_routing" && rec.outbound_distance_km !== null
      ? `${rec.outbound_distance_km} km road${
          rec.outbound_travel_minutes !== null
            ? ` · ~${rec.outbound_travel_minutes} min`
            : ""
        }`
      : hasCoords
      ? "Add locality or GPS for ETA"
      : "Location pin unverified";

  const primaryReason = rec.suitability_reasons?.[0] || null;

  return (
    <article
      id={`venue-${venue.id}`}
      className={`travel-card ${isFallbackCard ? "fallback" : ""} ${
        isTopMatch ? "top-match" : ""
      } ${isSelectedOnMap ? "selected" : ""}`}
    >
      {media ? (
        <div className="travel-card-media">
          <img
            src={media.src}
            alt={media.alt}
            loading="lazy"
            onError={() => setImgFailed(true)}
          />
          <span className="travel-media-category">{primaryCategory}</span>
          {isTopMatch && <span className="top-match-pill">Best Match</span>}
          {onToggleSave && (
            <BookmarkButton
              className="media-save-btn"
              isSaved={isSaved}
              onClick={() => onToggleSave(rec)}
              ariaLabel={
                isSaved
                  ? `Remove ${venue.name} from My Discoveries`
                  : `Save ${venue.name} to My Discoveries`
              }
            />
          )}
        </div>
      ) : (
        <div
          className={`travel-card-visual ${getCategoryBannerTone(
            venue.discovery_categories
          )}`}
        >
          <svg
            className="visual-card-contour"
            viewBox="0 0 360 110"
            fill="none"
            aria-hidden="true"
          >
            <path
              d="M-10 85 C65 40, 140 105, 220 55 C280 18, 320 42, 370 15"
              stroke="currentColor"
              strokeWidth="1.2"
            />
            <path
              d="M-10 105 C75 62, 150 120, 235 72 C295 36, 330 60, 370 35"
              stroke="currentColor"
              strokeWidth="1"
              strokeDasharray="4 5"
            />
            <circle cx="310" cy="30" r="24" stroke="currentColor" strokeWidth="0.9" />
          </svg>
          <div className="visual-artwork-badge">
            <CategoryVisualArtwork
              categories={venue.discovery_categories}
              placeType={venue.place_type}
            />
          </div>
          <div className="visual-banner-meta">
            <span className="visual-banner-category">{primaryCategory}</span>
            <span className="visual-banner-type">
              {venue.geographical_area || placeTypeLabel} · Photo unavailable
            </span>
          </div>
          {isTopMatch && (
            <span className="top-match-pill inline">Best Match</span>
          )}
          {onToggleSave && (
            <BookmarkButton
              className="media-save-btn inline"
              isSaved={isSaved}
              onClick={() => onToggleSave(rec)}
              ariaLabel={
                isSaved
                  ? `Remove ${venue.name} from My Discoveries`
                  : `Save ${venue.name} to My Discoveries`
              }
            />
          )}
        </div>
      )}

      <div className="travel-card-body">
        <div className="travel-card-top">
          <div className="travel-title-block">
            <h3 className="travel-card-title">{venue.name}</h3>
            <p className="travel-card-loc">{venue.location}</p>
          </div>
          {venue.is_sample_data && <span className="tag warn">Sample</span>}
        </div>

        <p className="travel-card-desc travel-card-desc-collapsed">
          {venue.description}
        </p>

        <div className="card-facts-strip">
          {!compactExploreMode && (
            <div className="card-fact-cell">
              <span className="card-fact-label">Travel</span>
              <strong className="card-fact-val">{roadSummary}</strong>
            </div>
          )}
          {!compactExploreMode && (
            <div className="card-fact-cell">
              <span className="card-fact-label">Entry</span>
              <strong
                className={`card-fact-val ${
                  entryBadge.tone === "ok"
                    ? "tone-ok"
                    : entryBadge.tone === "warn"
                    ? "tone-warn"
                    : ""
                }`}
              >
                {entryBadge.label}
                {shortCostHint ? ` · ${shortCostHint}` : ""}
              </strong>
            </div>
          )}
          {compactExploreMode && (
            <div className="card-fact-cell">
              <span className="card-fact-label">Place Type</span>
              <strong className="card-fact-val" style={{ textTransform: "capitalize" }}>
                {placeTypeLabel}
              </strong>
            </div>
          )}
          {compactExploreMode && (
            <div className="card-fact-cell">
              <span className="card-fact-label">Map Coordinates</span>
              <strong className="card-fact-val">
                {hasCoords
                  ? `${venue.coordinates.latitude.toFixed(3)}, ${venue.coordinates.longitude.toFixed(3)}`
                  : "Location details inside"}
              </strong>
            </div>
          )}
          {rec.crowd_estimate && (
            <div
              className="card-fact-cell"
              style={{
                gridColumn: "1 / -1",
                borderTop: "1px solid var(--border-subtle)",
                paddingTop: "0.4rem",
              }}
            >
              <span className="card-fact-label">Crowd Estimate</span>
              <strong
                className={`card-fact-val ${
                  rec.crowd_estimate.crowd_level === "Low"
                    ? "tone-ok"
                    : rec.crowd_estimate.crowd_level === "Very High" ||
                      rec.crowd_estimate.crowd_level === "High"
                    ? "tone-warn"
                    : ""
                }`}
              >
                {rec.crowd_estimate.annual_visitors !== null &&
                rec.crowd_estimate.annual_visitors !== undefined
                  ? `${rec.crowd_estimate.crowd_level} (${rec.crowd_estimate.annual_visitors.toLocaleString()} visits · ${rec.crowd_estimate.year} annual ref.)`
                  : rec.crowd_estimate.crowd_estimate_status === "synthetic_test"
                  ? `${rec.crowd_estimate.crowd_level} (synthetic_test · not real data)`
                  : "Insufficient data (no visitor dataset record)"}
              </strong>
            </div>
          )}
          {rec.belagavi_peak_crowd_prediction && (
            <div
              className="card-fact-cell"
              style={{
                gridColumn: "1 / -1",
                borderTop: "1px solid var(--border-subtle)",
                paddingTop: "0.4rem",
              }}
            >
              <span className="card-fact-label">
                ML Peak Crowd Forecast ({rec.belagavi_peak_crowd_prediction.year} ·{" "}
                {rec.belagavi_peak_crowd_prediction.peak_window})
              </span>
              <strong
                className={`card-fact-val ${
                  rec.belagavi_peak_crowd_prediction.crowd_level === "Low"
                    ? "tone-ok"
                    : rec.belagavi_peak_crowd_prediction.crowd_level === "Very High" ||
                      rec.belagavi_peak_crowd_prediction.crowd_level === "High"
                    ? "tone-warn"
                    : ""
                }`}
              >
                {rec.belagavi_peak_crowd_prediction.crowd_level} (~
                {rec.belagavi_peak_crowd_prediction.predicted_peak_crowd.toLocaleString()}{" "}
                predicted · {rec.belagavi_peak_crowd_prediction.peak_season})
              </strong>
            </div>
          )}
        </div>

        {primaryReason && (
          <p className="card-reason-teaser">{primaryReason}</p>
        )}

        <div className="travel-card-actions">
          {onOpenDetails && (
            <button
              type="button"
              className="btn-explore-details"
              onClick={() => onOpenDetails(rec)}
            >
              View Details
            </button>
          )}

          {onFocusMap && (
            <button
              type="button"
              className={`btn-outline-subtle ${
                isSelectedOnMap ? "active" : ""
              } ${!hasCoords ? "btn-map-unavailable" : ""}`}
              onClick={() => onFocusMap(venue.id)}
              disabled={!hasCoords}
              title={
                hasCoords
                  ? "Highlight this destination on the map"
                  : "Verified map location unavailable for this place"
              }
            >
              {!hasCoords
                ? "Verified map location unavailable"
                : isSelectedOnMap
                ? "Pinned on Map"
                : "Locate on Map"}
            </button>
          )}
        </div>
      </div>
    </article>
  );
}
