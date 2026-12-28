import {
  ACTIVITY_WORDS_FOR_LOCATION_HINT,
  SCORE_DIMENSION_META,
} from "../constants/plannerConfig";

export function formatDurationReadable(rawMinutes) {
  const num = Number(rawMinutes);
  if (!Number.isFinite(num) || num <= 0) {
    return "Enter minutes (e.g. 120 = 2 hrs)";
  }
  const hrs = Math.floor(num / 60);
  const mins = num % 60;
  if (hrs === 0) return `${num} min`;
  if (mins === 0) return `${num} min = ${hrs} hr${hrs > 1 ? "s" : ""}`;
  return `${num} min = ${hrs} hr${hrs > 1 ? "s" : ""} ${mins} min`;
}

export function formatIstClock(isoValue) {
  if (!isoValue) return null;
  try {
    const dt = new Date(isoValue);
    if (Number.isNaN(dt.getTime())) return isoValue;
    return `${dt.toLocaleTimeString("en-IN", {
      timeZone: "Asia/Kolkata",
      hour: "2-digit",
      minute: "2-digit",
      hour12: true,
    })} IST`;
  } catch {
    return isoValue;
  }
}

export function formatDistanceLabel(rec) {
  if (rec.distance_km === null || rec.distance_type === "unavailable") {
    if (
      rec.approximate_proximity_km !== null &&
      rec.approximate_proximity_km !== undefined
    ) {
      return `Road route not calculated · ~${rec.approximate_proximity_km} km straight-line approx.`;
    }
    return "Road distance not calculated";
  }
  if (rec.distance_type === "road_routing") {
    const roundTripPart =
      rec.total_round_trip_distance_km !== null &&
      rec.total_round_trip_distance_km !== undefined
        ? ` (${rec.total_round_trip_distance_km} km round-trip)`
        : "";
    return `${rec.distance_km} km one-way by road${roundTripPart}`;
  }
  if (rec.distance_type === "straight_line_haversine") {
    return `~${rec.distance_km} km straight-line approx. (not a road route)`;
  }
  return "Road distance not calculated";
}

export function formatVisitTimeLabel(rec, isConfirmedOuting) {
  const hasOutbound =
    rec.outbound_travel_minutes !== null &&
    rec.outbound_travel_minutes !== undefined;
  const estimateTag = rec.travel_time_is_estimate
    ? "road route estimate, not live traffic"
    : "estimated travel time";
  const arrivalStr = formatIstClock(rec.expected_arrival_at_ist);
  const returnStr = formatIstClock(rec.expected_return_at_ist);
  const arrivalPart = arrivalStr ? ` · Est. arrival: ${arrivalStr}` : "";
  const returnPart = returnStr ? ` · Est. return: ${returnStr}` : "";

  if (isConfirmedOuting && rec.total_outing_minutes !== null) {
    return `${rec.outbound_travel_minutes}m out + ${rec.total_selected_duration_minutes}m stay + ${rec.return_travel_minutes}m back = ${rec.total_outing_minutes}m (${estimateTag})${arrivalPart}${returnPart}`;
  }
  if (rec.travel_time_status === "route_estimates_available") {
    const rem =
      rec.remaining_available_time_minutes !== null &&
      rec.remaining_available_time_minutes !== undefined
        ? ` · ${rec.remaining_available_time_minutes} min left to explore`
        : "";
    return `${rec.outbound_travel_minutes}m out + ${rec.return_travel_minutes}m return = ${rec.estimated_round_trip_travel_minutes}m round-trip (${estimateTag})${rem}${arrivalPart}`;
  }
  if (rec.travel_time_status === "partial_only" && hasOutbound) {
    return `One-way ~${rec.outbound_travel_minutes}m outbound (${estimateTag}); return estimate unavailable${arrivalPart}`;
  }
  if (rec.total_selected_duration_minutes !== null) {
    return `Stay ~${rec.total_selected_duration_minutes} min fits your time; road travel time not calculated`;
  }
  return "Enter a specific locality or allow GPS to calculate travel times (stay duration is up to you)";
}

export function formatOfferingPrice(item) {
  const unit = item.offering.price_info.pricing_unit;
  if (
    unit === "unknown" ||
    item.calculated_group_cost === null ||
    item.calculated_per_person_cost === null
  ) {
    return "Price unavailable";
  }
  if (unit === "free" || Number(item.calculated_group_cost) === 0) {
    return "Free (₹0.00)";
  }
  const currency = item.offering.price_info.currency;
  const unitLabel = unit.replaceAll("_", " ");
  return `${item.calculated_per_person_cost} ${currency}/person (${item.calculated_group_cost} ${currency} group · ${unitLabel})`;
}

export function formatEntryPrice(costBreakdown, entryCharge, facilities) {
  if (
    !costBreakdown.venue_entry_price_known ||
    costBreakdown.venue_entry_group_cost === null ||
    costBreakdown.venue_entry_per_person_cost === null ||
    entryCharge.pricing_unit === "unknown"
  ) {
    return "Entry price unavailable";
  }
  if (
    entryCharge.pricing_unit === "free" ||
    Number(costBreakdown.venue_entry_group_cost) === 0
  ) {
    const parkingUnknown = facilities?.parking_available?.available === null;
    return parkingUnknown
      ? "Free Entry (₹0.00) — parking & incidentals unknown"
      : "Free Entry (₹0.00)";
  }
  return `${costBreakdown.venue_entry_per_person_cost} ${costBreakdown.currency}/person (${costBreakdown.venue_entry_group_cost} ${costBreakdown.currency} group · counted once)`;
}

export function formatVisitTotalSummary(costBreakdown, isPartialKnownOnly, facilities) {
  if (isPartialKnownOnly) {
    if (Number(costBreakdown.total_group_cost) === 0) {
      return "Known costs: ₹0\nFinal cost: Unknown — some charges are not verified.";
    }
    return `Known costs: ₹${costBreakdown.total_group_cost} group (₹${costBreakdown.total_per_person_cost}/person)\nFinal cost: Unknown — some charges are not verified.`;
  }
  if (Number(costBreakdown.total_group_cost) === 0) {
    const parkingUnknown = facilities?.parking_available?.available === null;
    return parkingUnknown
      ? "₹0.00 (Entry + offerings confirmed; parking/incidental costs unknown)"
      : "Free (₹0.00)";
  }
  return `₹${costBreakdown.total_group_cost} group · ₹${costBreakdown.total_per_person_cost}/person`;
}

export function formatPublishedHoursAndArrival(rec, venue) {
  const arrivalStr = formatIstClock(rec.expected_arrival_at_ist);
  const schedule = venue.opening_hours?.schedule_text;
  const arrivalClause = arrivalStr ? `Est. arrival: ${arrivalStr}` : null;

  if (!schedule) {
    return arrivalClause
      ? `Opening hours: Unknown · ${arrivalClause} (live status unverified)`
      : "Opening hours: Unknown (live status unverified)";
  }

  let statusNote = "live open/closed status unverified";
  if (rec.published_hours_status === "within_published_hours") {
    statusNote = "within published hours (live status unverified)";
  } else if (rec.published_hours_status === "within_daylight_guidance") {
    statusNote = "daytime arrival under published daylight guidance (live status unverified)";
  } else if (rec.published_hours_status === "outside_daylight_guidance") {
    statusNote = "outside published daylight guidance (suitability unconfirmed; live status unverified)";
  } else if (rec.published_hours_status === "before_opening") {
    statusNote = "before published opening time (live status unverified)";
  } else if (rec.published_hours_status === "during_closed_interval") {
    statusNote = "during published midday break (live status unverified)";
  } else if (rec.published_hours_status === "after_closing") {
    statusNote = "AFTER published closing time (live status unverified)";
  } else if (rec.published_hours_status === "closed_on_day") {
    statusNote = "published schedule indicates closed on this day (live status unverified)";
  } else if (rec.published_hours_status === "unknown_or_indeterminate") {
    statusNote = "descriptive/indeterminate schedule — exact hours not parsed (live status unverified)";
  }

  return arrivalClause
    ? `Published: ${schedule} · ${arrivalClause} — ${statusNote}`
    : `Published: ${schedule} (${statusNote})`;
}

export function formatScoreBadgeText(key, pts) {
  const meta = SCORE_DIMENSION_META[key];
  if (meta) {
    return `${meta.label}: ${pts}/${meta.max}`;
  }
  return `${key}: ${pts}`;
}

export function formatSelectionSource(source) {
  if (source === "user_selected") return "User Selected";
  if (source === "mandatory") return "Mandatory";
  if (source === "optional") return "Optional";
  return "Default Top Ranked";
}

export function formatAvailabilityLabel(avail) {
  if (!avail || avail.status === "unknown") {
    return "Availability unverified (booking not connected)";
  }
  if (avail.status === "confirmed_available") {
    return `Confirmed available (${avail.booking_source || "verified source"})`;
  }
  if (avail.status === "sample_available") return "Sample available (demo only)";
  if (avail.status === "sample_limited") return "Sample limited (demo only)";
  return `${avail.status} (${avail.verification_status})`;
}

export function formatBudgetFitStatus(status) {
  if (status === "confirmed_within_budget") return "Entry + Offerings Within Budget";
  if (status === "conditional_partial_known_only") {
    return "Conditional (Known Subtotal Fits)";
  }
  if (status === "exceeds_budget") return "Exceeds Budget";
  return "Not Evaluated";
}

export function formatFacilityValue(facStatus) {
  if (!facStatus || facStatus.available === null) return "Unknown";
  return facStatus.available ? "Verified Available" : "Not Available";
}

export function parseCommaList(text, lowercase = false) {
  return text
    .split(",")
    .map((item) => {
      const trimmed = item.trim();
      return lowercase ? trimmed.toLowerCase() : trimmed;
    })
    .filter(Boolean);
}

export function hasActivityKeywordWithoutPlace(locationText) {
  const cleaned = locationText.trim().toLowerCase();
  if (!cleaned) return false;
  return ACTIVITY_WORDS_FOR_LOCATION_HINT.some(
    (kw) => cleaned === kw || cleaned.includes(kw)
  );
}
