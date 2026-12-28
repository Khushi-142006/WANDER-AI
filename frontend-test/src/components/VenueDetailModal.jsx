import React, { useEffect, useState } from "react";
import { FACILITY_FIELDS, resolveVenueMedia } from "../constants/plannerConfig";
import {
  formatAvailabilityLabel,
  formatDistanceLabel,
  formatEntryPrice,
  formatFacilityValue,
  formatIstClock,
  formatOfferingPrice,
  formatPublishedHoursAndArrival,
  formatSelectionSource,
  formatVisitTimeLabel,
  formatVisitTotalSummary,
} from "../utils/formatters";
import RouteVisual from "./RouteVisual";
import ScoreBreakdownPanel from "./ScoreBreakdownPanel";
import BookmarkButton from "./BookmarkButton";

function formatReadableLocation(venue) {
  const ld = venue.location_details;
  if (!ld) return venue.location;
  const parts = [
    ld.address,
    ld.locality,
    ld.taluk ? `${ld.taluk} Taluk` : null,
    ld.district ? `${ld.district} District` : null,
    ld.state,
    ld.pincode,
  ].filter(Boolean);
  const deduped = [...new Set(parts)];
  return deduped.length > 0 ? deduped.join(", ") : venue.location;
}

function getCategoryBannerTone(categories = []) {
  const first = (categories[0] || "").toLowerCase();
  if (first.includes("food")) return "tone-cafe";
  if (first.includes("adventure")) return "tone-adventure";
  if (first.includes("unique")) return "tone-unique";
  return "tone-nature";
}

function ModalOfferingSection({
  title,
  items,
  isOptional = false,
  selectedOfferingIds,
  onToggleOffering,
}) {
  if (!items || items.length === 0) return null;

  return (
    <div className="detail-subsection">
      <h5 className="detail-subheading">{title}</h5>
      <div className="offering-list">
        {items.map((item) => {
          const isSelected = selectedOfferingIds.includes(item.offering.id);
          const priceNote = item.offering.price_info?.price_note;

          return (
            <div
              key={item.offering.id}
              className={`offering-item ${isOptional ? "optional" : ""}`}
            >
              <div className="offering-top">
                <span>{item.offering.name}</span>
                <div className="offering-actions">
                  <span>{formatOfferingPrice(item)}</span>
                  {onToggleOffering && !item.offering.is_mandatory && (
                    <button
                      type="button"
                      className="btn-outline-subtle btn-compact"
                      onClick={() => onToggleOffering(item.offering.id)}
                    >
                      {isSelected ? "Remove" : "+ Add to Visit"}
                    </button>
                  )}
                </div>
              </div>
              <div className="offering-meta">
                {item.offering.offering_type.replaceAll("_", " ")} ·{" "}
                {item.offering.estimated_duration_minutes} min ·{" "}
                {formatSelectionSource(item.selection_source)} ·{" "}
                {formatAvailabilityLabel(item.offering.availability)}
                {item.units_required > 1 ? ` · ${item.units_required} units` : ""}
                {item.billable_hours !== null
                  ? ` · ${item.billable_hours} billed hr(s)`
                  : ""}
              </div>
              {priceNote && (
                <div className="offering-note">
                  <strong>Pricing note:</strong> {priceNote}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

export default function VenueDetailModal({
  rec,
  originLabel,
  activeSelectedOfferings = [],
  onToggleOffering,
  isSaved = false,
  onToggleSave,
  onLocateOnMap,
  onClose,
}) {
  const [imgFailed, setImgFailed] = useState(false);

  useEffect(() => {
    setImgFailed(false);
  }, [rec?.venue?.id]);

  useEffect(() => {
    if (!rec) return undefined;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    function onKeyDown(e) {
      if (e.key === "Escape") {
        onClose();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [rec, onClose]);

  if (!rec) return null;

  const { venue, cost_breakdown: cost } = rec;
  const media = !imgFailed ? resolveVenueMedia(venue) : null;
  const hasCoords =
    venue.coordinates && typeof venue.coordinates.latitude === "number";
  const isPartialKnownOnly =
    cost.has_unknown_price_component || !cost.is_final_total_confirmed;
  const isConfirmedOuting =
    rec.time_fit_status === "confirmed_complete_outing" &&
    rec.travel_time_status === "route_estimates_available";
  const primaryCategory = venue.discovery_categories?.[0] || "Destination";
  const placeTypeLabel = venue.place_type.replaceAll("_", " ");

  const osmHref = hasCoords
    ? `https://www.openstreetmap.org/?mlat=${venue.coordinates.latitude}&mlon=${venue.coordinates.longitude}#map=15/${venue.coordinates.latitude}/${venue.coordinates.longitude}`
    : null;

  const dedupedSourceMap = new Map();
  for (const src of [
    ...(venue.sources || []),
    ...(venue.coordinates?.sources || []),
    ...(venue.entry_charge?.sources || []),
    ...(venue.opening_hours?.sources || []),
  ]) {
    if (src && src.source_url && !dedupedSourceMap.has(src.source_url)) {
      dedupedSourceMap.set(src.source_url, src);
    }
  }
  const sourceLinks = Array.from(dedupedSourceMap.values());

  const knownFacilities = FACILITY_FIELDS.map((fac) => ({
    ...fac,
    formatted: formatFacilityValue(venue.facilities?.[fac.key]),
  })).filter((item) => item.formatted && item.formatted !== "Unknown");

  return (
    <div
      className="detail-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="detail-modal-sheet"
        role="dialog"
        aria-modal="true"
        aria-labelledby="detail-modal-title"
      >
        <div className="detail-modal-topbar">
          <div className="detail-modal-eyebrow">
            <span className="modal-category-pill">{primaryCategory}</span>
            <span className="modal-type-text">{placeTypeLabel}</span>
            {venue.is_sample_data && (
              <span className="tag warn">Sample Demo</span>
            )}
          </div>
          <button
            type="button"
            className="modal-close-btn"
            onClick={onClose}
            aria-label="Close destination details"
          >
            ✕ Close
          </button>
        </div>

        <div className="detail-modal-scroll">
          {media ? (
            <div className="detail-modal-hero">
              <img
                src={media.src}
                alt={media.alt}
                onError={() => setImgFailed(true)}
              />
              <div className="detail-modal-hero-overlay" />
              <div className="detail-modal-hero-text">
                <h2 id="detail-modal-title">{venue.name}</h2>
                <p>{venue.location}</p>
              </div>
            </div>
          ) : (
            <div
              className={`detail-modal-hero editorial ${getCategoryBannerTone(
                venue.discovery_categories
              )}`}
            >
              <div className="detail-modal-hero-text dark">
                <span className="editorial-hero-kicker">{primaryCategory}</span>
                <h2 id="detail-modal-title">{venue.name}</h2>
                <p>{venue.location}</p>
              </div>
            </div>
          )}

          <div className="detail-modal-actionstrip">
            <div className="detail-actionstrip-meta">
              {rec.interest_match_type === "direct_match" && (
                <span className="tag gold">Best Match</span>
              )}
              {rec.interest_match_type === "related_match" && (
                <span className="tag info">Related Exploration</span>
              )}
              <span className="tag neutral">
                Match score: {rec.match_score}/100
              </span>
            </div>

            <div className="detail-actionstrip-btns">
              {onLocateOnMap && (
                <button
                  type="button"
                  className="btn-outline-subtle"
                  disabled={!hasCoords}
                  onClick={() => {
                    onLocateOnMap(venue.id);
                    onClose();
                  }}
                >
                  {hasCoords
                    ? "Show Pin on Map"
                    : "Verified map location unavailable"}
                </button>
              )}
              {onToggleSave && (
                <BookmarkButton
                  className="modal-bookmark-btn"
                  isSaved={isSaved}
                  onClick={() => onToggleSave(rec)}
                  labelSave="Save to My Discoveries"
                  labelSaved="Saved to My Discoveries"
                />
              )}
            </div>
          </div>

          <div className="detail-modal-grid">
            {/* Left Editorial Narrative Column */}
            <div className="detail-modal-maincol">
              <section className="detail-section">
                <h3 className="detail-heading">About this destination</h3>
                <p className="detail-copy lead">{venue.description}</p>
                <div className="travel-tags">
                  {(venue.discovery_categories || []).map((cat) => (
                    <span key={cat} className="tag neutral">
                      {cat}
                    </span>
                  ))}
                  <span
                    className="tag neutral"
                    style={{ textTransform: "capitalize" }}
                  >
                    {placeTypeLabel} · {venue.indoor_outdoor}
                  </span>
                  <span className="tag neutral">
                    Group: {venue.min_group_size}+
                    {venue.max_group_size ? ` (max ${venue.max_group_size})` : ""}
                  </span>
                  <span className="tag neutral">
                    Weather:{" "}
                    {venue.weather_suitability &&
                    venue.weather_suitability.length > 0
                      ? venue.weather_suitability.join(", ")
                      : "Suitability unknown"}
                  </span>
                </div>
              </section>

              <section className="detail-section">
                <h3 className="detail-heading">Location &amp; map status</h3>
                <p className="detail-copy">{formatReadableLocation(venue)}</p>
                {hasCoords ? (
                  <p className="detail-meta-line">
                    Coordinates: {venue.coordinates.latitude.toFixed(4)},{" "}
                    {venue.coordinates.longitude.toFixed(4)}
                    {osmHref && (
                      <>
                        {" · "}
                        <a
                          href={osmHref}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="source-link"
                        >
                          View on OpenStreetMap
                        </a>
                      </>
                    )}
                  </p>
                ) : (
                  <p className="detail-meta-line">
                    Verified map location unavailable — not pinned on the map
                    and cannot calculate road-route estimates.
                  </p>
                )}
              </section>

              <section className="detail-section">
                <h3 className="detail-heading">Opening hours &amp; schedule</h3>
                <p className="detail-copy">
                  {formatPublishedHoursAndArrival(rec, venue)}
                </p>
                {rec.published_hours_warning && (
                  <div className="schedule-warning" role="status">
                    <strong>Schedule notice:</strong> {rec.published_hours_warning}
                    {rec.expected_arrival_at_ist
                      ? ` (Est. arrival: ${formatIstClock(
                          rec.expected_arrival_at_ist
                        )}.)`
                      : ""}
                  </div>
                )}
                <p className="detail-meta-line">
                  Live operational status:{" "}
                  {venue.operational_status?.status === "unknown"
                    ? "Unverified (live hours & temporary closures are not connected)"
                    : venue.operational_status?.status || "Unverified"}
                </p>
              </section>

              {rec.crowd_estimate && (
                <section className="detail-section">
                  <h3 className="detail-heading">Crowd estimate &amp; data provenance</h3>
                  <div className="travel-tags" style={{ marginBottom: "0.45rem" }}>
                    <span
                      className={`tag ${
                        rec.crowd_estimate.crowd_level === "Low"
                          ? "ok"
                          : rec.crowd_estimate.crowd_level === "High" ||
                            rec.crowd_estimate.crowd_level === "Very High"
                          ? "warn"
                          : "neutral"
                      }`}
                    >
                      {rec.crowd_estimate.crowd_level}
                    </span>
                    {rec.crowd_estimate.annual_visitors !== null &&
                      rec.crowd_estimate.annual_visitors !== undefined && (
                        <span className="tag neutral">
                          {rec.crowd_estimate.annual_visitors.toLocaleString()} annual visits (
                          {rec.crowd_estimate.reporting_period})
                        </span>
                      )}
                    {rec.crowd_estimate.record_id && (
                      <span className="tag neutral">
                        Dataset ID: {rec.crowd_estimate.record_id}
                      </span>
                    )}
                  </div>
                  <p className="detail-copy">{rec.crowd_estimate.limitations}</p>
                  {rec.crowd_estimate.data_source && (
                    <p className="detail-meta-line">
                      Source: {rec.crowd_estimate.data_source}
                      {rec.crowd_estimate.source_url && (
                        <>
                          {" · "}
                          <a
                            href={rec.crowd_estimate.source_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="source-link"
                          >
                            Official listing
                          </a>
                        </>
                      )}
                    </p>
                  )}
                  {rec.crowd_estimate.data_notes && (
                    <p className="detail-meta-line">{rec.crowd_estimate.data_notes}</p>
                  )}
                </section>
              )}

              <section className="detail-section">
                <h3 className="detail-heading">Facilities</h3>
                {knownFacilities.length === 0 ? (
                  <p className="detail-copy muted">
                    Verified facility information is not yet available.
                  </p>
                ) : (
                  <div className="travel-tags">
                    {knownFacilities.map((item) => (
                      <span
                        key={item.key}
                        className={`tag ${
                          item.formatted === "Verified Available"
                            ? "ok"
                            : "neutral"
                        }`}
                      >
                        {item.label}:{" "}
                        {item.formatted === "Verified Available"
                          ? "Available"
                          : item.formatted}
                      </span>
                    ))}
                  </div>
                )}
              </section>

              <section className="detail-section">
                <h3 className="detail-heading">Why it fits your outing</h3>
                {rec.related_match_reason && (
                  <p className="detail-meta-line">{rec.related_match_reason}</p>
                )}
                {rec.suitability_reasons?.length > 0 && (
                  <ul className="reasons-list">
                    {rec.suitability_reasons.map((reason, idx) => (
                      <li key={idx}>{reason}</li>
                    ))}
                  </ul>
                )}
                <details className="nested-details">
                  <summary>View score breakdown ({rec.match_score}/100)</summary>
                  <div className="nested-details-body">
                    <ScoreBreakdownPanel
                      rec={rec}
                      showReasons={false}
                      showFacts={false}
                    />
                  </div>
                </details>
              </section>

              <section className="detail-section">
                <details className="nested-details">
                  <summary>
                    Sources &amp; data verification ({rec.data_confidence_level}{" "}
                    confidence · {rec.data_confidence_score}%)
                  </summary>
                  <div className="nested-details-body">
                    <p className="detail-meta-line">
                      Record source:{" "}
                      {venue.is_sample_data
                        ? "Fictional sample / demo dataset"
                        : "Curated real-world Belagavi record"}
                      {media ? ` · Photo: ${media.caption}` : ""}
                    </p>
                    {rec.verified_facts?.length > 0 && (
                      <p className="field-hint">
                        <strong>Verified facts:</strong>{" "}
                        {rec.verified_facts.join(" · ")}
                      </p>
                    )}
                    {rec.unknown_or_unverified_facts?.length > 0 && (
                      <p className="field-hint">
                        <strong>Unknown / unverified:</strong>{" "}
                        {rec.unknown_or_unverified_facts.join(" · ")}
                      </p>
                    )}
                    {sourceLinks.length > 0 && (
                      <ul className="reasons-list">
                        {sourceLinks.map((src, idx) => (
                          <li key={`${src.source_url}-${idx}`}>
                            <a
                              href={src.source_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="source-link"
                            >
                              {src.source_name}
                            </a>{" "}
                            ({src.source_type.replaceAll("_", " ")})
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                </details>
              </section>
            </div>

            {/* Right Sticky Trip Logistics Card */}
            <aside className="detail-modal-sidecol">
              <div className="detail-logistics-card">
                <h3 className="detail-heading">Route &amp; travel estimates</h3>
                <p className="detail-copy small">
                  {formatDistanceLabel(rec)} ·{" "}
                  {formatVisitTimeLabel(rec, isConfirmedOuting)}
                </p>
                <RouteVisual originLabel={originLabel} rec={rec} />
              </div>

              <div className="detail-logistics-card">
                <h3 className="detail-heading">Entry price &amp; activities</h3>
                <div className="cost-summary-box">
                  <div className="cost-row">
                    <span className="strip-label">Venue Entry</span>
                    <span className="strip-val">
                      {formatEntryPrice(cost, venue.entry_charge, venue.facilities)}
                    </span>
                  </div>
                  <div className="cost-row">
                    <span className="strip-label">
                      {isPartialKnownOnly
                        ? "Known-Cost Subtotal"
                        : "Estimated Visit Cost"}
                    </span>
                    <span
                      className="strip-val"
                      style={{ whiteSpace: "pre-line" }}
                    >
                      {formatVisitTotalSummary(
                        cost,
                        isPartialKnownOnly,
                        venue.facilities
                      )}
                    </span>
                  </div>
                  {cost.max_group_budget !== null &&
                    cost.max_group_budget !== undefined && (
                      <div className="detail-meta-line">
                        Group budget limit: ₹{cost.max_group_budget}
                      </div>
                    )}
                </div>

                {cost.pricing_notes?.length > 0 && (
                  <ul className="reasons-list">
                    {cost.pricing_notes.map((note, idx) => (
                      <li key={idx}>{note}</li>
                    ))}
                  </ul>
                )}

                <ModalOfferingSection
                  title="Mandatory Offerings (Included)"
                  items={rec.mandatory_offerings}
                  selectedOfferingIds={activeSelectedOfferings}
                  onToggleOffering={null}
                />
                <ModalOfferingSection
                  title="Selected Offerings (Included)"
                  items={
                    rec.selected_offerings.length > 0
                      ? rec.selected_offerings
                      : rec.primary_offering &&
                        rec.mandatory_offerings.every(
                          (m) =>
                            m.offering.id !== rec.primary_offering.offering.id
                        )
                      ? [rec.primary_offering]
                      : []
                  }
                  selectedOfferingIds={activeSelectedOfferings}
                  onToggleOffering={onToggleOffering}
                />
                <ModalOfferingSection
                  title="Optional Add-ons (Not in Subtotal)"
                  items={rec.optional_offerings}
                  isOptional
                  selectedOfferingIds={activeSelectedOfferings}
                  onToggleOffering={onToggleOffering}
                />
              </div>
            </aside>
          </div>
        </div>
      </div>
    </div>
  );
}
