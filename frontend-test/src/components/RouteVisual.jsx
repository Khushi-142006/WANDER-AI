import React from "react";
import { formatIstClock } from "../utils/formatters";

export default function RouteVisual({ originLabel, rec }) {
  const { venue } = rec;
  const arrivalStr = formatIstClock(rec.expected_arrival_at_ist);
  const returnStr = formatIstClock(rec.expected_return_at_ist);
  const hasVenueCoords =
    venue.coordinates &&
    typeof venue.coordinates.latitude === "number" &&
    typeof venue.coordinates.longitude === "number";

  const osmVenueHref = hasVenueCoords
    ? `https://www.openstreetmap.org/?mlat=${venue.coordinates.latitude}&mlon=${venue.coordinates.longitude}#map=15/${venue.coordinates.latitude}/${venue.coordinates.longitude}`
    : null;

  return (
    <div className="route-strip">
      <div className="route-strip-head">
        <span>Estimated Route &amp; Time</span>
        <span className="route-disclaimer">
          {rec.travel_time_status === "route_estimates_available"
            ? "Road route estimate (not live traffic or guaranteed times)"
            : rec.travel_time_status === "partial_only"
            ? "One-way road estimate only (not live traffic)"
            : "Add a specific locality or GPS for road estimates"}
        </span>
      </div>

      <div className="route-nodes">
        <div className="route-node">
          <span className="node-tag">Start</span>
          <strong>{originLabel || "Starting Location"}</strong>
        </div>

        <div className="route-leg">
          <span className="leg-arrow">Outbound →</span>
          <strong>
            {rec.outbound_distance_km !== null &&
            rec.outbound_distance_km !== undefined
              ? `${rec.outbound_distance_km} km`
              : rec.distance_type === "straight_line_haversine" &&
                rec.distance_km !== null
              ? `~${rec.distance_km} km straight-line`
              : "Unavailable"}
            {rec.outbound_travel_minutes !== null &&
            rec.outbound_travel_minutes !== undefined
              ? ` · ${rec.outbound_travel_minutes} min`
              : ""}
          </strong>
        </div>

        <div className="route-node">
          <span className="node-tag">Destination</span>
          <strong>{venue.name}</strong>
          {arrivalStr && <span className="node-sub">Arrives ~{arrivalStr}</span>}
        </div>

        <div className="route-leg">
          <span className="leg-arrow">← Return</span>
          <strong>
            {rec.return_distance_km !== null &&
            rec.return_distance_km !== undefined
              ? `${rec.return_distance_km} km`
              : "Unavailable"}
            {rec.return_travel_minutes !== null &&
            rec.return_travel_minutes !== undefined
              ? ` · ${rec.return_travel_minutes} min`
              : ""}
          </strong>
        </div>
      </div>

      <div className="route-footer">
        {rec.travel_time_status === "route_estimates_available" ? (
          <>
            <span>
              Round-trip:{" "}
              <strong>
                {rec.total_round_trip_distance_km} km ·{" "}
                {rec.estimated_round_trip_travel_minutes} min
              </strong>
            </span>
            {rec.remaining_available_time_minutes !== null &&
              rec.remaining_available_time_minutes !== undefined && (
                <span>
                  Remaining for exploration:{" "}
                  <strong>{rec.remaining_available_time_minutes} min</strong>{" "}
                  (stay duration is user-controlled)
                </span>
              )}
            {returnStr && <span>Est. return: {returnStr}</span>}
          </>
        ) : (
          <span>
            {rec.approximate_proximity_km !== null &&
            rec.approximate_proximity_km !== undefined
              ? `Approximate straight-line distance is ~${rec.approximate_proximity_km} km (not a road route). Travel times require starting & destination road coordinates.`
              : "Road distances and travel times are unavailable here. Enter a specific Belagavi locality or enable Browser GPS when destination coordinates exist."}
          </span>
        )}

        {osmVenueHref && (
          <a
            href={osmVenueHref}
            target="_blank"
            rel="noopener noreferrer"
            className="source-link"
          >
            View Pin on OpenStreetMap ({venue.coordinates.latitude.toFixed(4)},{" "}
            {venue.coordinates.longitude.toFixed(4)})
          </a>
        )}
      </div>
    </div>
  );
}
