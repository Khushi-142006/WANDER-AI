import React from "react";
import { resolveVenueMedia } from "../constants/plannerConfig";

export function computeFieldStatuses({ rec, liveVenueAgg = null, liveRoute = null }) {
  const venue = rec?.venue || {};
  const hasCoords = Boolean(
    venue.coordinates &&
      venue.coordinates.is_verified &&
      typeof venue.coordinates.latitude === "number"
  );

  const hasRoadRoute =
    (liveRoute?.available && liveRoute.road_distance_km !== null) ||
    (rec?.distance_type === "road_routing" && rec?.distance_km !== null);

  const hoursVerified = venue.opening_hours?.verification_status === "verified";
  const priceVerified =
    venue.entry_charge?.verification_status === "verified" ||
    Boolean(rec?.cost_breakdown?.venue_entry_price_known);
  const photoVerified = Boolean(resolveVenueMedia(venue));

  const liveCount = liveVenueAgg?.active_participating_devices ?? 0;
  const hasHistorical = Boolean(
    rec?.belagavi_peak_crowd_prediction?.crowd_level ||
      rec?.crowd_estimate?.crowd_estimate_status === "annual_reference_only"
  );

  let crowdStatus = "Unavailable";
  let crowdTone = "muted";
  if (liveCount > 0) {
    crowdStatus = hasHistorical
      ? "Live opt-in + Historical"
      : "Live participating-device data";
    crowdTone = "ok";
  } else if (hasHistorical) {
    crowdStatus = "Historical prediction";
    crowdTone = "info";
  }

  return [
    {
      key: "coords",
      label: "Coordinates",
      status: hasCoords ? "Verified" : "Unverified",
      tone: hasCoords ? "ok" : "warn",
    },
    {
      key: "route",
      label: "Road route",
      status: hasRoadRoute ? "Available" : "Unavailable",
      tone: hasRoadRoute ? "ok" : "muted",
    },
    {
      key: "hours",
      label: "Opening hours",
      status: hoursVerified ? "Verified" : "Unknown",
      tone: hoursVerified ? "ok" : "muted",
    },
    {
      key: "price",
      label: "Entry price",
      status: priceVerified ? "Verified" : "Unknown",
      tone: priceVerified ? "ok" : "muted",
    },
    {
      key: "photo",
      label: "Photograph",
      status: photoVerified ? "Verified" : "Placeholder",
      tone: photoVerified ? "ok" : "muted",
    },
    {
      key: "crowd",
      label: "Crowd data",
      status: crowdStatus,
      tone: crowdTone,
    },
  ];
}

export default function FieldVerificationGrid({
  rec,
  liveVenueAgg = null,
  liveRoute = null,
  compact = false,
  darkTheme = false,
}) {
  const items = computeFieldStatuses({ rec, liveVenueAgg, liveRoute });
  return (
    <div
      className={`field-verif-strip ${compact ? "compact" : ""} ${
        darkTheme ? "dark" : ""
      }`}
      aria-label="Field verification statuses"
    >
      {items.map((item) => (
        <span key={item.key} className={`field-verif-chip tone-${item.tone}`}>
          <span className="fv-k">{item.label}:</span>{" "}
          <strong className="fv-v">{item.status}</strong>
        </span>
      ))}
    </div>
  );
}
