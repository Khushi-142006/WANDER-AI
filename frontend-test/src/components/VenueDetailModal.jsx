import React, { useEffect, useState } from "react";
import { useGlobalLocation } from "../context/LocationContext";
import { resolveVenueMedia } from "../constants/plannerConfig";
import { postDirectionsRoute } from "../services/api";
import { formatIstClock } from "../utils/formatters";
import BelagaviMap from "./BelagaviMap";
import BookmarkButton from "./BookmarkButton";
import FieldVerificationGrid from "./FieldVerificationGrid";
import LiveCrowdOptInPanel from "./LiveCrowdOptInPanel";

function computeDetailPrice(rec) {
  const cost = rec.cost_breakdown;
  const entry = rec.venue?.entry_charge;
  if (!cost) {
    return { primary: "Price unavailable", note: null };
  }

  const entryKnown =
    cost.venue_entry_price_known &&
    cost.venue_entry_per_person_cost !== null &&
    entry?.pricing_unit !== "unknown";

  if (!entryKnown && !cost.has_unknown_price_component && Number(cost.total_per_person_cost) > 0) {
    return {
      primary: `₹${cost.total_per_person_cost}/person`,
      note: "Activity price only · transport not included",
    };
  }

  if (!entryKnown) {
    return {
      primary: "Price unavailable",
      note:
        Number(cost.total_per_person_cost) > 0
          ? `Known activity extras: ₹${cost.total_per_person_cost}/person (entry unverified)`
          : null,
    };
  }

  if (
    (entry?.pricing_unit === "free" || Number(cost.venue_entry_group_cost) === 0) &&
    Number(cost.total_per_person_cost) === 0
  ) {
    return {
      primary: "Free (₹0/person)",
      note: "Verified entry · transport not included",
    };
  }

  const amount =
    !cost.has_unknown_price_component && cost.total_per_person_cost !== null
      ? cost.total_per_person_cost
      : cost.venue_entry_per_person_cost;

  const isGroupSplit = entry?.pricing_unit === "per_group";
  return {
    primary: `₹${amount}/person`,
    note: isGroupSplit
      ? "Calculated from verified group price · transport not included"
      : "Verified venue/activity price · transport not included",
  };
}

function computeDetailCrowd(rec, arrivalClock) {
  const labelPrefix = arrivalClock
    ? `CROWD EXPECTED AT ${arrivalClock.replace(" IST", "")}`
    : "CROWD EXPECTED";

  const ml = rec.belagavi_peak_crowd_prediction;
  if (ml && ml.crowd_level) {
    return {
      label: labelPrefix,
      value: ml.crowd_level,
      sub: `Predicted from historical seasonal pattern (hourly data unavailable) · Peak: ${ml.peak_season} (${ml.peak_window}) · Confidence: Low`,
    };
  }

  const annual = rec.crowd_estimate;
  if (annual && annual.crowd_estimate_status === "annual_reference_only") {
    return {
      label: labelPrefix,
      value: annual.crowd_level,
      sub: `Predicted from ${annual.year} annual pattern (hourly data unavailable) · ${annual.data_source}`,
    };
  }

  return {
    label: labelPrefix,
    value: "Crowd data unavailable",
    sub: "No live footfall feed or historical visitor dataset for this destination",
  };
}

function computeOpeningHoursInfo(rec, venue, liveRoute = null) {
  const schedule = liveRoute?.schedule_text || venue?.opening_hours?.schedule_text;
  const status = liveRoute?.published_hours_status || rec.published_hours_status;
  let statusBadge = "Opening information unavailable";
  let warning = null;
  if (venue?.opening_hours?.verification_status === "verified") {
    statusBadge =
      status === "within_published_hours" || status === "within_daylight_guidance"
        ? "Open at estimated arrival"
        : status === "after_closing" ||
          status === "closed_on_day" ||
          status === "before_opening" ||
          status === "during_closed_interval"
        ? "Closed at estimated arrival"
        : status === "outside_daylight_guidance"
        ? "Closing time reached; visit not assured"
        : "Published hours verified (arrival ETA needed for arrival check)";
  }

  if (
    status === "after_closing" ||
    status === "closed_on_day" ||
    status === "before_opening" ||
    status === "during_closed_interval" ||
    status === "outside_daylight_guidance"
  ) {
    warning = "This destination is expected to be closed when you arrive.";
  }

  return {
    text: schedule || "Not available",
    statusBadge,
    warning,
  };
}

function buildGoogleMapsDirectionsUrl(originCoords, originLabel, destCoords, destName) {
  if (!destCoords || typeof destCoords.latitude !== "number") return null;
  const params = new URLSearchParams({
    api: "1",
    destination: `${destCoords.latitude},${destCoords.longitude}`,
    travelmode: "driving",
  });
  if (originCoords && typeof originCoords.latitude === "number") {
    params.set("origin", `${originCoords.latitude},${originCoords.longitude}`);
  } else if (originLabel && originLabel.trim() && originLabel.trim().toLowerCase() !== "belagavi") {
    params.set("origin", originLabel.trim());
  }
  return `https://www.google.com/maps/dir/?${params.toString()}`;
}

export default function VenueDetailModal({
  rec,
  liveCrowdState = null,
  originLabel,
  originCoordinates = null,
  departureTime = null,
  isSaved = false,
  onToggleSave,
  onClose,
}) {
  const globalLoc = useGlobalLocation();
  const effectiveOriginLabel = originLabel || globalLoc.originLabel;
  const effectivePassedOriginCoords =
    originCoordinates || globalLoc.coordinates || null;
  const [imgFailed, setImgFailed] = useState(false);
  const [directionsMode, setDirectionsMode] = useState(false);
  const [routeLoading, setRouteLoading] = useState(false);
  const [liveRoute, setLiveRoute] = useState(null);
  const [routeError, setRouteError] = useState(null);

  useEffect(() => {
    setImgFailed(false);
    setDirectionsMode(false);
    setRouteLoading(false);
    setLiveRoute(null);
    setRouteError(null);

    // Auto-calculate road route, ETA, and arrival opening-hours validation when an origin exists
    const v = rec?.venue;
    const hasCoords =
      v?.coordinates &&
      v.coordinates.is_verified &&
      typeof v.coordinates.latitude === "number";
    const needsRoute =
      hasCoords &&
      !(rec.distance_type === "road_routing" && rec.distance_km !== null) &&
      ((effectivePassedOriginCoords && effectivePassedOriginCoords.is_verified) ||
        (effectiveOriginLabel &&
          effectiveOriginLabel.trim().length >= 2 &&
          effectiveOriginLabel.trim().toLowerCase() !== "belagavi"));

    if (!needsRoute) return;

    let cancelled = false;
    setRouteLoading(true);
    postDirectionsRoute({
      origin_text: effectiveOriginLabel || null,
      origin_coordinates:
        effectivePassedOriginCoords && effectivePassedOriginCoords.is_verified
          ? effectivePassedOriginCoords
          : null,
      destination_coordinates: v.coordinates,
      departure_time: departureTime || "now",
      venue_id: v.id,
    })
      .then((res) => {
        if (cancelled) return;
        setLiveRoute(res);
        if (!res.available) {
          setRouteError(res.message || "Route unavailable");
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setRouteError(err.message || "Route unavailable");
        }
      })
      .finally(() => {
        if (!cancelled) setRouteLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [rec?.venue?.id, effectiveOriginLabel, effectivePassedOriginCoords, departureTime]);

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

  const { venue } = rec;
  const media = !imgFailed ? resolveVenueMedia(venue) : null;
  const hasDestCoords =
    venue.coordinates && typeof venue.coordinates.latitude === "number";

  // Effective distance & arrival time (use liveRoute if user clicked View Directions and fetched fresher route)
  const effectiveRoadDist =
    liveRoute?.available && liveRoute.road_distance_km !== null
      ? liveRoute.road_distance_km
      : rec.distance_type === "road_routing" && rec.distance_km !== null
      ? rec.distance_km
      : null;

  const effectiveDurationMin =
    liveRoute?.available && liveRoute.estimated_travel_time_minutes !== null
      ? liveRoute.estimated_travel_time_minutes
      : rec.outbound_travel_minutes !== null && rec.outbound_travel_minutes !== undefined
      ? rec.outbound_travel_minutes
      : null;

  const effectiveArrivalIso =
    liveRoute?.available && liveRoute.expected_arrival_at_ist
      ? liveRoute.expected_arrival_at_ist
      : rec.expected_arrival_at_ist || null;

  const effectiveArrivalClock = formatIstClock(effectiveArrivalIso);
  const effectiveOriginCoords =
    liveRoute?.origin_coordinates || effectivePassedOriginCoords || null;
  const effectiveGeometry =
    liveRoute?.route_geometry || rec.outbound_route_geometry || null;

  const priceInfo = computeDetailPrice(rec);
  const crowdInfo = computeDetailCrowd(rec, effectiveArrivalClock);
  const hoursInfo = computeOpeningHoursInfo(rec, venue, liveRoute);
  const liveVenueAgg = liveCrowdState?.aggregatesById?.[venue.id] || null;
  const seasonalStatus =
    venue.seasonal_availability ||
    (venue.place_type === "waterfall"
      ? "Seasonal waterfall — current flow status unavailable."
      : null);
  const locationEyebrow = [
    venue.location,
    venue.location_details?.state &&
    !String(venue.location || "")
      .toLowerCase()
      .includes(venue.location_details.state.toLowerCase())
      ? venue.location_details.state
      : null,
  ]
    .filter(Boolean)
    .join(" · ");

  const googleMapsUrl = buildGoogleMapsDirectionsUrl(
    effectiveOriginCoords,
    effectiveOriginLabel,
    venue.coordinates,
    venue.name
  );

  async function handleViewDirections() {
    setDirectionsMode(true);
    setRouteError(null);

    if (!hasDestCoords) {
      setRouteError("Verified destination coordinates are unavailable for routing.");
      return;
    }

    // If we already have road geometry and origin coordinates from the planner response, show immediately
    if (
      rec.distance_type === "road_routing" &&
      Array.isArray(rec.outbound_route_geometry) &&
      rec.outbound_route_geometry.length >= 2 &&
      effectiveOriginCoords
    ) {
      return;
    }

    setRouteLoading(true);
    try {
      const res = await postDirectionsRoute({
        origin_text: originLabel || null,
        origin_coordinates:
          originCoordinates && originCoordinates.is_verified
            ? originCoordinates
            : null,
        destination_coordinates: venue.coordinates,
        departure_time: departureTime || "now",
        venue_id: venue.id,
      });
      setLiveRoute(res);
      if (!res.available) {
        setRouteError(res.message || "Road route unavailable between these locations.");
      }
    } catch (err) {
      setRouteError(err.message || "Unable to compute road route right now.");
    } finally {
      setRouteLoading(false);
    }
  }

  return (
    <div
      className="fs-detail-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="fs-detail-overlay"
        role="dialog"
        aria-modal="true"
        aria-labelledby="fs-detail-title"
      >
        {/* Full-bleed destination background photograph */}
        {media ? (
          <img
            src={media.src}
            alt={media.alt}
            className="fs-detail-bg-img"
            onError={() => setImgFailed(true)}
          />
        ) : (
          <div className="fs-detail-bg-fallback neutral-placeholder" aria-hidden="true" />
        )}
        <div className="fs-detail-readability-grad" aria-hidden="true" />

        {/* Top Bar Actions */}
        <div className="fs-detail-topbar">
          {directionsMode ? (
            <button
              type="button"
              className="fs-detail-pill-btn"
              onClick={() => setDirectionsMode(false)}
            >
              ← Back to Details
            </button>
          ) : (
            <span className="fs-detail-loc-eyebrow">
              {locationEyebrow}
              {!media
                ? " · Verified photograph unavailable"
                : media.isIllustrative
                  ? " · Illustrative landscape photo"
                  : ""}
            </span>
          )}

          <div className="fs-detail-top-actions">
            {onToggleSave && (
              <BookmarkButton
                className="fs-detail-save-btn"
                isSaved={isSaved}
                onClick={() => onToggleSave(rec)}
                labelSave="Save"
                labelSaved="Saved"
              />
            )}
            <button
              type="button"
              className="fs-detail-close-btn"
              onClick={onClose}
              aria-label="Close destination details"
            >
              ✕
            </button>
          </div>
        </div>

        {/* Main View vs Live Directions View */}
        {!directionsMode ? (
          <div className="fs-detail-content">
            <h2 id="fs-detail-title" className="fs-detail-title">
              {venue.name}
            </h2>

            {Array.isArray(rec.constraint_warnings) &&
              rec.constraint_warnings.length > 0 && (
                <div className="fs-constraint-warnings">
                  {rec.constraint_warnings.map((warnText) => (
                    <span key={warnText} className="fs-warning-chip">
                      {warnText}
                    </span>
                  ))}
                </div>
              )}

            <dl className="fs-detail-metrics">
              <div className="fs-metric-line">
                <dt>PRICE:</dt>
                <dd>
                  <span>{priceInfo.primary}</span>
                  {priceInfo.note && <small>{priceInfo.note}</small>}
                </dd>
              </div>

              <div className="fs-metric-line">
                <dt>DISTANCE:</dt>
                <dd>
                  {routeLoading ? (
                    <>
                      <span>Calculating road route...</span>
                      <small>Fetching road distance from {originLabel || "origin"}</small>
                    </>
                  ) : effectiveRoadDist !== null ? (
                    <>
                      <span>{effectiveRoadDist} km</span>
                      <small>
                        Road distance from {originLabel || "your starting point"} · Route source: {liveRoute?.provider || rec.route_provider || "OSRM / ORS"}
                      </small>
                    </>
                  ) : (
                    <>
                      <span>Route unavailable</span>
                      <small>
                        {routeError ||
                          "Allow GPS or enter a specific starting locality to calculate a road route"}
                      </small>
                    </>
                  )}
                </dd>
              </div>

              <div className="fs-metric-line">
                <dt>ESTIMATED ARRIVAL:</dt>
                <dd>
                  {effectiveArrivalClock ? (
                    <>
                      <span>{effectiveArrivalClock}</span>
                      <small>
                        Est. ~{effectiveDurationMin} min drive · live traffic not included
                      </small>
                    </>
                  ) : (
                    <>
                      <span>Not available</span>
                      <small>Requires active road route calculation</small>
                    </>
                  )}
                </dd>
              </div>

              <div className="fs-metric-line">
                <dt>LIVE CROWD (OPT-IN):</dt>
                <dd>
                  {liveVenueAgg ? (
                    <>
                      <span>
                        {liveVenueAgg.crowd_density_classification} (
                        {liveVenueAgg.active_participating_devices} active
                        device
                        {liveVenueAgg.active_participating_devices === 1 ? "" : "s"}
                        )
                      </span>
                      <small>
                        Consenting WANDER-AI participants only ·{" "}
                        {liveVenueAgg.geofence_boundary_type === "verified_polygon"
                          ? "Verified GeoJSON polygon"
                          : liveVenueAgg.geofence_boundary_type === "approximate_radius"
                          ? `Approximate radius geofence (~${liveVenueAgg.approximate_radius_meters}m)`
                          : "Coordinates unverified"}
                      </small>
                    </>
                  ) : (
                    <>
                      <span>Insufficient location coverage</span>
                      <small>Opt-in live device observations only</small>
                    </>
                  )}
                </dd>
              </div>

              <div className="fs-metric-line">
                <dt>{crowdInfo.label} (HISTORICAL):</dt>
                <dd>
                  <span>{crowdInfo.value}</span>
                  {crowdInfo.sub && <small>{crowdInfo.sub}</small>}
                </dd>
              </div>

              <div className="fs-metric-line">
                <dt>OPENING HOURS:</dt>
                <dd>
                  <span>{hoursInfo.text}</span>
                  <small>{hoursInfo.statusBadge}</small>
                  {hoursInfo.warning && (
                    <small className="fs-hours-warning">{hoursInfo.warning}</small>
                  )}
                </dd>
              </div>

              {seasonalStatus && (
                <div className="fs-metric-line">
                  <dt>SEASONAL STATUS:</dt>
                  <dd>
                    <span>{seasonalStatus}</span>
                    {venue.accessibility_info && (
                      <small>{venue.accessibility_info}</small>
                    )}
                  </dd>
                </div>
              )}
            </dl>

            <FieldVerificationGrid
              rec={rec}
              liveVenueAgg={liveVenueAgg}
              liveRoute={liveRoute}
              darkTheme
            />

            {liveCrowdState && !venue.is_sample_data && (
              <LiveCrowdOptInPanel
                liveState={liveCrowdState}
                venueId={venue.id}
                compact
              />
            )}

            <div className="fs-detail-cta-row">
              <button
                type="button"
                className="fs-directions-btn"
                onClick={handleViewDirections}
              >
                VIEW DIRECTIONS
              </button>
            </div>
          </div>
        ) : (
          <div className="fs-directions-panel">
            <div className="fs-directions-header">
              <div>
                <h2>Directions to {venue.name}</h2>
                <p>
                  {routeLoading
                    ? "Calculating road route from your starting location..."
                    : effectiveRoadDist !== null
                    ? `${effectiveRoadDist} km by road · ~${effectiveDurationMin} min estimate (not live traffic)${
                        effectiveArrivalClock ? ` · Est. arrival ${effectiveArrivalClock}` : ""
                      }`
                    : routeError || "Road route could not be calculated."}
                </p>
              </div>

              {googleMapsUrl && (
                <a
                  href={googleMapsUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="fs-gmaps-link"
                >
                  Open in Google Maps ↗
                </a>
              )}
            </div>

            {hasDestCoords ? (
              <div className="fs-directions-map-box">
                <BelagaviMap
                  recommendations={[rec]}
                  heatmapPoints={[]}
                  originCoordinates={effectiveOriginCoords}
                  originResolutionStatus={
                    effectiveOriginCoords ? "user_coordinates" : "failed_or_missing"
                  }
                  originLabel={originLabel}
                  selectedVenueId={venue.id}
                  activeRouteGeometry={effectiveGeometry}
                  onSelectVenue={() => {}}
                />
              </div>
            ) : (
              <div className="fs-directions-unavailable">
                Verified destination coordinates are unavailable for map routing.
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
