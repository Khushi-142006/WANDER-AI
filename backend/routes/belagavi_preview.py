"""
Stage 9F isolated Belagavi real-world preview recommendation route.

Exposes POST /belagavi-preview-recommendations exclusively backed by
load_real_world_venues_and_offerings(). Never merges or falls back to
sample/demo or legacy data, and keeps POST /venue-recommendations untouched.
"""

from decimal import Decimal
import re
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import ValidationError

from data.venue_loader import VenueDataset, load_real_world_venues_and_offerings
from models.schemas import (
    Coordinates,
    CostBreakdown,
    PlaceType,
    PricingUnit,
    RecommendedVenue,
    Venue,
    VenueRecommendationRequest,
    VenueRecommendationResponse,
    VerificationStatus,
    WeatherCondition,
    WeatherContext,
)
from services.crowd_predictor_service import CrowdPredictorService
from services.location_service import (
    BELAGAVI_GEOCODING_BOUNDS,
    GeocodingResult,
    LocationService,
)
from services.venue_recommendation_service import (
    UnknownOfferingSelectionError,
    VenueRecommendationService,
)

router = APIRouter(
    prefix="/belagavi-preview-recommendations",
    tags=["Belagavi Preview Recommendations"],
)


def _extract_belagavi_scope_terms(dataset: VenueDataset) -> set[str]:
    """Build normalized Belagavi district, taluk, and locality terms from the curated dataset."""
    terms: set[str] = {
        "belagavi",
        "belgaum",
        "belagavi district",
        "belgaum district",
        "savadatti",
        "saundatti",
        "bailhongal",
        "desur",
        "rakkasakoppa",
        "khanapur",
        "jamboti",
        "chorla",
        "chorla ghat",
        "kankumbi",
        "chikhale",
        "sadagundi",
        "betne",
        "amate",
        "kitwad",
        "sundi",
        "tilari",
        "tillari",
        "amboli",
        "chandgad",
        "sogal",
        "varavi",
    }
    for venue in dataset.venues:
        terms.add(venue.name.lower())
        if venue.location_details is not None:
            for raw_field in (
                venue.location_details.locality,
                venue.location_details.taluk,
                venue.location_details.district,
            ):
                if not raw_field:
                    continue
                for part in re.split(r"[,/]+", raw_field):
                    cleaned = part.strip().lower()
                    if len(cleaned) >= 3:
                        terms.add(cleaned)
    return terms


def _is_belagavi_scope_location(location_text: str, dataset: VenueDataset) -> bool:
    """Return True when the user's location string references Belagavi district or a curated locality."""
    normalized = re.sub(r"\s+", " ", location_text.strip().lower())
    for term in _extract_belagavi_scope_terms(dataset):
        if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", normalized):
            return True
    return False


def _summarize_preview_exclusions(
    dataset: VenueDataset,
    request: VenueRecommendationRequest,
    response: VenueRecommendationResponse,
) -> list[str]:
    """Summarize why curated real-world venues were excluded without duplicating scoring math."""
    returned_ids = {rec.venue.id for rec in response.recommendations}
    excluded = [venue for venue in dataset.venues if venue.id not in returned_ids]
    if not excluded:
        return []

    reasons: list[str] = []
    if not request.include_unknown_prices and any(
        venue.entry_charge.pricing_unit == PricingUnit.UNKNOWN for venue in excluded
    ):
        reasons.append(
            "excluded venue(s) with unknown entry prices (include_unknown_prices=False)"
        )

    if (
        request.weather_condition is not None
        and request.weather_condition != WeatherCondition.ANY
        and any(
            venue.weather_suitability is not None
            and WeatherCondition.ANY not in venue.weather_suitability
            and request.weather_condition not in venue.weather_suitability
            for venue in excluded
        )
    ):
        reasons.append(
            "excluded venue(s) unsuitable for the requested weather condition"
        )

    requested_facilities = [
        name
        for name in (
            "pet_friendly",
            "wheelchair_accessible",
            "parking_available",
            "wifi_available",
            "outdoor_seating",
        )
        if getattr(request.facility_filters, name) is not None
    ]
    if requested_facilities:
        reasons.append(
            "excluded venue(s) whose unknown facility attributes could not satisfy requested facility filters"
        )

    if request.coordinates is not None and request.coordinates.is_verified:
        if any(venue.coordinates is None or not venue.coordinates.is_verified for venue in excluded):
            reasons.append(
                "excluded venue(s) with missing or unverified coordinates under max_distance_km"
            )
        if any(venue.coordinates is not None and venue.coordinates.is_verified for venue in excluded):
            reasons.append(
                f"excluded venue(s) outside {request.max_distance_km} km radius or other filters"
            )

    return reasons


def _build_complete_waterfall_catalogue(
    dataset: VenueDataset,
    response: VenueRecommendationResponse,
    *,
    effective_max_distance_km: Optional[float] = None,
    origin_coords: Optional[Coordinates] = None,
) -> list[RecommendedVenue]:
    """Return all unique dataset waterfalls regardless of radius, time, budget, or data completeness."""
    by_id: dict[str, RecommendedVenue] = {}

    for rec in response.recommendations:
        if rec.venue.place_type == PlaceType.WATERFALL and rec.venue.id not in by_id:
            by_id[rec.venue.id] = rec

    for ext in response.extended_interest_matches:
        if ext.venue.place_type == PlaceType.WATERFALL and ext.venue.id not in by_id:
            by_id[ext.venue.id] = ext

    excluded_by_id = {
        ex.venue_id: ex
        for ex in response.excluded_interest_matches
        if ex.venue is not None and ex.venue.place_type == PlaceType.WATERFALL
    }

    from services.pricing_service import evaluate_price_info
    from services.location_service import haversine_km

    ordered_catalogue: list[RecommendedVenue] = []
    seen_ids: set[str] = set()

    # Keep qualifying matches first, then remaining dataset waterfalls
    dataset_waterfalls = [
        v for v in dataset.venues if v.place_type == PlaceType.WATERFALL
    ]
    dataset_by_id = {v.id: v for v in dataset_waterfalls}

    def _build_fallback_rec(v: Venue) -> RecommendedVenue:
        ex = excluded_by_id.get(v.id)
        price_eval = evaluate_price_info(
            v.entry_charge, group_size=response.request_summary.group_size or 2
        )
        entry_known = bool(price_eval.is_known and v.entry_charge.pricing_unit != PricingUnit.UNKNOWN)
        entry_per_person = (
            price_eval.display_per_person_cost
            if entry_known and price_eval.display_per_person_cost is not None
            else (Decimal("0.00") if v.entry_charge.pricing_unit == PricingUnit.FREE else None)
        )
        warnings: list[str] = list(ex.constraint_warnings) if ex else []
        approx_km = ex.approximate_proximity_km if ex else None
        if (
            approx_km is None
            and origin_coords is not None
            and origin_coords.is_verified
            and v.coordinates is not None
            and v.coordinates.is_verified
        ):
            approx_km = round(haversine_km(origin_coords, v.coordinates), 2)
        if (
            not warnings
            and effective_max_distance_km is not None
            and approx_km is not None
            and approx_km > effective_max_distance_km
        ):
            warnings.append("Outside selected radius.")

        return RecommendedVenue(
            venue=v,
            recommendation_mode="venue_only",
            cost_breakdown=CostBreakdown(
                venue_entry_group_cost=price_eval.display_group_cost if entry_known else None,
                venue_entry_per_person_cost=entry_per_person,
                total_group_cost=price_eval.display_group_cost or Decimal("0.00"),
                total_per_person_cost=entry_per_person or Decimal("0.00"),
                has_unknown_price_component=not entry_known,
                venue_entry_price_known=entry_known,
                budget_fit_status="not_evaluated"
                if entry_known
                else "conditional_partial_known_only",
                is_final_total_confirmed=entry_known,
            ),
            match_score=70.0 if not warnings else 52.0,
            distance_km=ex.distance_km if ex else None,
            distance_type=ex.distance_type if ex else "unavailable",
            approximate_proximity_km=approx_km,
            outbound_distance_km=ex.distance_km if ex else None,
            outbound_travel_minutes=ex.outbound_travel_minutes if ex else None,
            expected_arrival_at_ist=ex.expected_arrival_at_ist if ex else None,
            interest_match_type="direct_match",
            constraint_warnings=warnings,
            suitability_reasons=(
                [ex.exclusion_reason]
                if ex
                else ["Included from the complete waterfall dataset catalogue."]
            ),
        )

    # First append recommendations that already matched & passed constraints
    for rec in response.recommendations:
        if rec.venue.place_type == PlaceType.WATERFALL and rec.venue.id not in seen_ids:
            seen_ids.add(rec.venue.id)
            ordered_catalogue.append(rec)

    # Then append any remaining waterfalls from extended/excluded or directly from dataset
    remaining_items: list[RecommendedVenue] = []
    for v in dataset_waterfalls:
        if v.id in seen_ids:
            continue
        seen_ids.add(v.id)
        item = by_id.get(v.id) or _build_fallback_rec(dataset_by_id[v.id])
        remaining_items.append(item)

    remaining_items.sort(
        key=lambda item: (
            item.distance_km
            if item.distance_km is not None
            else (
                item.approximate_proximity_km
                if item.approximate_proximity_km is not None
                else 999999.0
            ),
            item.venue.id,
        )
    )
    return ordered_catalogue + remaining_items


@router.get(
    "/waterfalls",
    summary="Complete waterfall dataset catalogue (unfiltered)",
)
def get_all_waterfalls_catalogue() -> dict:
    """Return all waterfalls from the verified dataset without recommendation filtering."""
    dataset = load_real_world_venues_and_offerings()
    waterfalls = [v for v in dataset.venues if v.place_type == PlaceType.WATERFALL]
    return {
        "total_waterfalls": len(waterfalls),
        "waterfall_ids": [v.id for v in waterfalls],
        "waterfalls": [v.model_dump() for v in waterfalls],
    }


@router.post(
    "",
    response_model=VenueRecommendationResponse,
    summary="Preview real-world Belagavi attraction recommendations (isolated)",
    description=(
        "Isolated Stage 9F preview backed solely by the curated Belagavi real-world dataset. "
        "Does not use sample/demo data and does not return production-confirmed itineraries."
    ),
)
def get_belagavi_preview_recommendations(
    request: VenueRecommendationRequest,
) -> VenueRecommendationResponse:
    """Evaluate user context exclusively against the curated Belagavi real-world dataset."""
    try:
        dataset = load_real_world_venues_and_offerings()
    except (FileNotFoundError, ValueError, ValidationError) as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Real-world Belagavi preview dataset failed validation or loading: {exc}",
        ) from exc

    if not dataset.venues:
        raise HTTPException(
            status_code=503,
            detail="Real-world Belagavi preview dataset is empty; sample fallback is disabled.",
        )

    if any(venue.is_sample_data for venue in dataset.venues) or any(
        offering.is_sample_data for offering in dataset.offerings
    ):
        raise HTTPException(
            status_code=500,
            detail="Real-world Belagavi preview dataset cannot contain sample records.",
        )

    all_offering_ids = {offering.id for offering in dataset.offerings}
    unknown_selected_ids = [
        oid for oid in request.selected_offering_ids if oid not in all_offering_ids
    ]
    if unknown_selected_ids:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown selected_offering_ids: {', '.join(unknown_selected_ids)}",
        )

    if (
        (request.coordinates is None or not request.coordinates.is_verified)
        and not _is_belagavi_scope_location(request.location, dataset)
    ):
        service = VenueRecommendationService(dataset=dataset)
        weather_ctx: WeatherContext = service._resolve_weather_context(request)
        empty_resp = VenueRecommendationResponse(
            request_summary=request,
            weather_context=weather_ctx,
            travel_time_data_available=False,
            surprise_me_applied=request.surprise_me,
            total_matches=0,
            recommendations=[],
            origin_resolution_status="not_attempted",
            origin_resolution_message=(
                "Location is outside curated Belagavi district scope."
            ),
            contains_sample_data=False,
            message=(
                "Real-world Belagavi preview (not a production-confirmed itinerary). "
                f"Matching verified data for '{request.location}' is not currently available. "
                "This experimental preview currently covers curated locations in Belagavi district only "
                "(such as Belagavi, Tilakwadi, Sadashiv Nagar, Hindwadi, Khade Bazar, Gokak, Kittur, "
                "Saundatti, or Khanapur). Enter a Belagavi district starting location or supply verified GPS coordinates."
            ),
        )
        return empty_resp.model_copy(
            update={
                "all_waterfalls_catalogue": _build_complete_waterfall_catalogue(
                    dataset, empty_resp, effective_max_distance_km=request.max_distance_km
                )
            }
        )

    origin_resolution_status = "user_coordinates"
    resolved_origin_coordinates: Coordinates | None = request.coordinates
    origin_coordinates_source: str | None = (
        "User / Browser GPS"
        if request.coordinates is not None and request.coordinates.is_verified
        else None
    )
    origin_resolution_message: str | None = None
    effective_request = request

    if request.coordinates is None or not request.coordinates.is_verified:
        loc_service = LocationService()
        geo: GeocodingResult = loc_service.geocode_location(
            request.location, scope_bounds=BELAGAVI_GEOCODING_BOUNDS
        )
        if geo.resolved and geo.coordinates is not None:
            origin_resolution_status = "geocoded_locality"
            resolved_origin_coordinates = geo.coordinates
            origin_coordinates_source = geo.source_name or geo.provider
            origin_resolution_message = geo.message
            effective_request = request.model_copy(update={"coordinates": geo.coordinates})
        else:
            origin_resolution_status = "failed_or_missing"
            resolved_origin_coordinates = None
            origin_coordinates_source = None
            origin_resolution_message = geo.message

    try:
        service = VenueRecommendationService(dataset=dataset)
        response = service.recommend(effective_request)
    except UnknownOfferingSelectionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to generate real-world Belagavi preview recommendations: {exc}",
        ) from exc

    if response.contains_sample_data or any(
        rec.venue.is_sample_data for rec in response.recommendations
    ):
        raise HTTPException(
            status_code=500,
            detail="Belagavi preview response unexpectedly contained sample records.",
        )

    notes: list[str] = [
        "Real-world Belagavi preview (not a production-confirmed itinerary).",
    ]
    if origin_resolution_status == "geocoded_locality" and resolved_origin_coordinates is not None:
        notes.append(
            f"Resolved '{request.location}' to origin coordinates "
            f"({resolved_origin_coordinates.latitude:.5f}, {resolved_origin_coordinates.longitude:.5f}) "
            f"via {origin_coordinates_source or 'geocoder'}."
        )
    notes.append(response.message)
    if effective_request.coordinates is None or not effective_request.coordinates.is_verified:
        notes.append(
            f"Radius filtering (max_distance_km={request.max_distance_km} km) could not be "
            "performed because verified origin coordinates were not supplied."
        )
        if origin_resolution_message:
            notes.append(origin_resolution_message)
    exclusion_notes = _summarize_preview_exclusions(dataset, effective_request, response)
    if exclusion_notes:
        notes.append("Filtered out: " + "; ".join(exclusion_notes) + ".")

    waterfall_catalogue = _build_complete_waterfall_catalogue(
        dataset,
        response,
        effective_max_distance_km=request.max_distance_km,
        origin_coords=resolved_origin_coordinates,
    )

    final_response = response.model_copy(
        update={
            "request_summary": request,
            "contains_sample_data": False,
            "origin_resolution_status": origin_resolution_status,
            "resolved_origin_coordinates": resolved_origin_coordinates,
            "origin_coordinates_source": origin_coordinates_source,
            "origin_resolution_message": origin_resolution_message,
            "all_waterfalls_catalogue": waterfall_catalogue,
            "message": " ".join(notes),
        }
    )
    return CrowdPredictorService().enrich_recommendation_response(final_response)
