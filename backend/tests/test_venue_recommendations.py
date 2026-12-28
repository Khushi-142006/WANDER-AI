"""Stage 8C tests for Decimal pricing, VenueRecommendationService, and POST /venue-recommendations."""

from decimal import Decimal
from typing import Optional

from fastapi.testclient import TestClient
import pytest

from data.venue_loader import VenueDataset
from models.schemas import (
    Coordinates,
    CostBreakdown,
    DiscoveryCategory,
    Offering,
    OfferingAvailabilityInfo,
    OfferingType,
    OperationalStatusInfo,
    PlaceType,
    PriceInfo,
    PricingUnit,
    Venue,
    VenueFacilities,
    VenueFacilityFilters,
    VenueRecommendationRequest,
    VerificationStatus,
    WeatherCondition,
)
from services.config import ExternalServicesConfig
from services.location_service import DistanceResult, LocationService
from services.pricing_service import evaluate_price_info
from services.venue_recommendation_service import (
    UnknownOfferingSelectionError,
    VenueRecommendationService,
    load_combined_sample_venue_dataset,
)


class _AsymmetricBidirectionalRouter:
    """Stub MapsRoutingProvider returning distinct outbound vs return travel times."""

    provider_name = "stub_bidirectional_router"

    def __init__(
        self,
        outbound_min: int,
        return_min: Optional[int] = None,
        is_live: bool = True,
    ) -> None:
        self.outbound_min = outbound_min
        self.return_min = return_min
        self.is_live = is_live

    def fetch_route_metrics(
        self,
        origin: Coordinates,
        destination: Coordinates,
        api_key: str,
    ) -> DistanceResult:
        # Origin lat 12.97 -> outbound leg; destination lat != 12.97 -> return leg
        is_outbound = abs(origin.latitude - 12.9716) < 0.001
        if is_outbound:
            return DistanceResult(
                available=True,
                distance_type="road_routing",
                road_distance_km=4.0,
                estimated_travel_time_minutes=self.outbound_min,
                is_live_maps_data=self.is_live,
                provider=self.provider_name,
                message="Stub outbound route.",
            )
        if self.return_min is None:
            return DistanceResult(
                available=False,
                distance_type="unavailable",
                is_live_maps_data=False,
                provider=self.provider_name,
                message="Return route unavailable.",
            )
        return DistanceResult(
            available=True,
            distance_type="road_routing",
            road_distance_km=4.2,
            estimated_travel_time_minutes=self.return_min,
            is_live_maps_data=self.is_live,
            provider=self.provider_name,
            message="Stub return route.",
        )


def test_combined_dataset_counts_and_uniqueness() -> None:
    """Combined dataset merges 6 native + 9 legacy venues (15) and 7 + 7 offerings (14)."""
    merged = load_combined_sample_venue_dataset()
    assert len(merged.venues) == 15
    assert len(merged.offerings) == 14
    assert len({v.id for v in merged.venues}) == 15
    assert len({o.id for o in merged.offerings}) == 14
    assert all(v.is_sample_data for v in merged.venues)
    assert all(o.is_sample_data for o in merged.offerings)


def test_pricing_service_all_seven_units_and_pro_rata() -> None:
    """Verify exact Decimal math across all seven PricingUnit options."""
    free_eval = evaluate_price_info(
        PriceInfo(
            pricing_unit=PricingUnit.FREE,
            amount=Decimal("0.00"),
            verification_status=VerificationStatus.SAMPLE_DEMO,
        ),
        group_size=4,
    )
    assert free_eval.exact_group_cost == Decimal("0")
    assert free_eval.display_per_person_cost == Decimal("0.00")

    pp_eval = evaluate_price_info(
        PriceInfo(
            pricing_unit=PricingUnit.PER_PERSON,
            amount=Decimal("250.00"),
            verification_status=VerificationStatus.SAMPLE_DEMO,
        ),
        group_size=3,
    )
    assert pp_eval.exact_group_cost == Decimal("750.00")
    assert pp_eval.exact_per_person_cost == Decimal("250.00")

    grp_uncapped = evaluate_price_info(
        PriceInfo(
            pricing_unit=PricingUnit.PER_GROUP,
            amount=Decimal("900.00"),
            unit_capacity=None,
            verification_status=VerificationStatus.SAMPLE_DEMO,
        ),
        group_size=5,
    )
    assert grp_uncapped.units_required == 1
    assert grp_uncapped.exact_group_cost == Decimal("900.00")

    grp_capped = evaluate_price_info(
        PriceInfo(
            pricing_unit=PricingUnit.PER_GROUP,
            amount=Decimal("600.00"),
            unit_capacity=4,
            verification_status=VerificationStatus.SAMPLE_DEMO,
        ),
        group_size=9,
    )
    assert grp_capped.units_required == 3
    assert grp_capped.exact_group_cost == Decimal("1800.00")

    table_eval = evaluate_price_info(
        PriceInfo(
            pricing_unit=PricingUnit.PER_TABLE,
            amount=Decimal("500.00"),
            unit_capacity=6,
            verification_status=VerificationStatus.SAMPLE_DEMO,
        ),
        group_size=7,
    )
    assert table_eval.units_required == 2
    assert table_eval.exact_group_cost == Decimal("1000.00")

    flat_eval = evaluate_price_info(
        PriceInfo(
            pricing_unit=PricingUnit.FLAT_FEE,
            amount=Decimal("1000.00"),
            verification_status=VerificationStatus.SAMPLE_DEMO,
        ),
        group_size=3,
    )
    assert flat_eval.exact_per_person_cost == Decimal("1000.00") / Decimal("3")
    assert flat_eval.display_per_person_cost == Decimal("333.33")

    hour_ceil = evaluate_price_info(
        PriceInfo(
            pricing_unit=PricingUnit.PER_HOUR,
            amount=Decimal("400.00"),
            hourly_scope="per_person",
            hourly_rounding="ceil_hour",
            verification_status=VerificationStatus.SAMPLE_DEMO,
        ),
        group_size=2,
        duration_minutes=75,
    )
    assert hour_ceil.billable_hours == 2
    assert hour_ceil.exact_group_cost == Decimal("1600.00")

    hour_prorata = evaluate_price_info(
        PriceInfo(
            pricing_unit=PricingUnit.PER_HOUR,
            amount=Decimal("100.00"),
            hourly_scope="per_group",
            hourly_rounding="exact_pro_rata",
            verification_status=VerificationStatus.SAMPLE_DEMO,
        ),
        group_size=3,
        duration_minutes=50,
    )
    assert hour_prorata.billable_hours is None
    assert hour_prorata.exact_group_cost == Decimal("100.00") * (Decimal(50) / Decimal(60))
    assert hour_prorata.display_group_cost == Decimal("83.33")

    unk_eval = evaluate_price_info(
        PriceInfo(
            pricing_unit=PricingUnit.UNKNOWN,
            amount=None,
            verification_status=VerificationStatus.UNKNOWN,
        ),
        group_size=2,
    )
    assert unk_eval.is_known is False
    assert unk_eval.exact_group_cost is None
    assert unk_eval.display_group_cost is None


def test_cost_breakdown_defaults_not_evaluated_and_unrounded_budget_boundary(
    isolated_unconfigured_env: None,
) -> None:
    """
    CostBreakdown defaults to not_evaluated; budget check compares unrounded
    1000/3 (333.333...) against 333.33 vs 333.34, and budget=0 avoids div-by-zero.
    """
    cb = CostBreakdown(
        venue_entry_group_cost=Decimal("100.00"),
        venue_entry_per_person_cost=Decimal("50.00"),
        total_group_cost=Decimal("100.00"),
        total_per_person_cost=Decimal("50.00"),
    )
    assert cb.budget_fit_status == "not_evaluated"
    assert cb.is_final_total_confirmed is None

    # 1000/3 vs 333.33 and 333.34 using flat-fee heritage guide (VEN-SAMPLE-HER-001 entry is unknown;
    # test with a standalone-false venue having a 1000 flat_fee offering)
    venue = Venue(
        id="VEN-BOUNDARY",
        name="Sample Boundary Venue",
        place_type=PlaceType.POTTERY_STUDIO,
        discovery_categories=[DiscoveryCategory.UNIQUE_EXPERIENCES],
        description="Sample venue for exact budget boundary testing.",
        location="Sample Zone",
        indoor_outdoor="indoor",
        weather_suitability=[WeatherCondition.ANY],
        entry_charge=PriceInfo(
            pricing_unit=PricingUnit.FREE,
            amount=Decimal("0.00"),
            verification_status=VerificationStatus.SAMPLE_DEMO,
        ),
        supports_standalone_visit=False,
    )
    offering = Offering(
        id="OFF-BOUNDARY",
        venue_id="VEN-BOUNDARY",
        name="Sample Flat Fee Experience",
        offering_type=OfferingType.WORKSHOP,
        discovery_categories=[DiscoveryCategory.UNIQUE_EXPERIENCES],
        description="1000 INR flat fee split across 3 people.",
        interest_tags=["art"],
        price_info=PriceInfo(
            pricing_unit=PricingUnit.FLAT_FEE,
            amount=Decimal("1000.00"),
            verification_status=VerificationStatus.SAMPLE_DEMO,
        ),
        estimated_duration_minutes=60,
        min_group_size=1,
        max_group_size=5,
    )
    service = VenueRecommendationService(
        dataset=VenueDataset(
            venues=[venue],
            offerings=[offering],
            offerings_by_venue={venue.id: [offering]},
        )
    )

    tight_resp = service.recommend(
        VenueRecommendationRequest(
            location="Sample Zone",
            available_time_minutes=120,
            budget=Decimal("333.33"),
            group_size=3,
        )
    )
    assert tight_resp.total_matches == 0

    pass_resp = service.recommend(
        VenueRecommendationRequest(
            location="Sample Zone",
            available_time_minutes=120,
            budget=Decimal("333.34"),
            group_size=3,
        )
    )
    assert pass_resp.total_matches == 1
    assert pass_resp.recommendations[0].cost_breakdown.budget_fit_status == "confirmed_within_budget"
    assert pass_resp.recommendations[0].cost_breakdown.is_final_total_confirmed is True

    # budget=0 on full combined dataset must succeed cleanly without ZeroDivisionError
    zero_resp = VenueRecommendationService().recommend(
        VenueRecommendationRequest(
            location="Sample Zone",
            available_time_minutes=120,
            budget=Decimal("0"),
            group_size=2,
        )
    )
    assert zero_resp.total_matches >= 1
    for rec in zero_resp.recommendations:
        assert rec.cost_breakdown.total_per_person_cost == Decimal("0.00")
        assert rec.score_breakdown["budget_fit"] == 12.0  # free does not get automatic max 15


def test_mandatory_offerings_standalone_and_no_double_billing(
    isolated_unconfigured_env: None,
) -> None:
    """
    Standalone venue with mandatory offering uses venue_with_offering, bills entry + mandatory
    once, excludes if mandatory fails, and never double-bills mandatory ID in selected_offering_ids.
    """
    venue = Venue(
        id="VEN-MAND-STANDALONE",
        name="Sample Reserve With Mandatory Guide",
        place_type=PlaceType.HERITAGE_SITE,
        discovery_categories=[DiscoveryCategory.NATURE_AND_TOURIST],
        description="Supports visits but requires a mandatory safety escort.",
        location="Sample Reserve",
        indoor_outdoor="outdoor",
        weather_suitability=[WeatherCondition.SUNNY],
        entry_charge=PriceInfo(
            pricing_unit=PricingUnit.PER_PERSON,
            amount=Decimal("50.00"),
            verification_status=VerificationStatus.SAMPLE_DEMO,
        ),
        supports_standalone_visit=True,
        estimated_visit_duration_minutes=60,
        interest_tags=["nature"],
    )
    mandatory_off = Offering(
        id="OFF-MAND",
        venue_id="VEN-MAND-STANDALONE",
        name="Sample Mandatory Safety Escort",
        offering_type=OfferingType.GUIDED_TOUR,
        discovery_categories=[DiscoveryCategory.NATURE_AND_TOURIST],
        description="Mandatory escort fee.",
        interest_tags=["nature"],
        price_info=PriceInfo(
            pricing_unit=PricingUnit.PER_GROUP,
            amount=Decimal("200.00"),
            verification_status=VerificationStatus.SAMPLE_DEMO,
        ),
        estimated_duration_minutes=60,
        min_group_size=1,
        max_group_size=6,
        is_mandatory=True,
    )
    optional_off = Offering(
        id="OFF-OPT",
        venue_id="VEN-MAND-STANDALONE",
        name="Sample Optional Tea Break",
        offering_type=OfferingType.FOOD,
        discovery_categories=[DiscoveryCategory.FOOD_AND_CAFES],
        description="Optional refreshments.",
        interest_tags=["food"],
        price_info=PriceInfo(
            pricing_unit=PricingUnit.PER_PERSON,
            amount=Decimal("150.00"),
            verification_status=VerificationStatus.SAMPLE_DEMO,
        ),
        estimated_duration_minutes=30,
        min_group_size=1,
        max_group_size=10,
        is_mandatory=False,
    )
    service = VenueRecommendationService(
        dataset=VenueDataset(
            venues=[venue],
            offerings=[mandatory_off, optional_off],
            offerings_by_venue={venue.id: [mandatory_off, optional_off]},
        )
    )

    # Selecting mandatory ID explicitly must not double-bill it, and optional stays unbilled
    resp = service.recommend(
        VenueRecommendationRequest(
            location="Sample Reserve",
            available_time_minutes=120,
            budget=Decimal("500.00"),
            group_size=2,
            selected_offering_ids=["OFF-MAND"],
        )
    )
    assert resp.total_matches == 1
    rec = resp.recommendations[0]
    assert rec.recommendation_mode == "venue_with_offering"
    assert rec.primary_offering is not None
    assert rec.primary_offering.selection_source == "user_selected"
    assert [m.offering.id for m in rec.mandatory_offerings] == ["OFF-MAND"]
    assert rec.selected_offerings == []
    assert [o.offering.id for o in rec.optional_offerings] == ["OFF-OPT"]
    # Entry (50*2 = 100) + mandatory (200) = 300; optional 150*2 is NOT added!
    assert rec.cost_breakdown.total_group_cost == Decimal("300.00")
    assert rec.cost_breakdown.included_offering_ids == ["OFF-MAND"]

    # If group_size=8 exceeds mandatory max_group_size=6, venue must NOT fall back to venue_only
    too_big = service.recommend(
        VenueRecommendationRequest(
            location="Sample Reserve",
            available_time_minutes=120,
            budget=Decimal("500.00"),
            group_size=8,
        )
    )
    assert too_big.total_matches == 0


def test_selected_offering_safeguards_and_optional_exclusion(
    isolated_unconfigured_env: None,
) -> None:
    """
    Verify unknown selected_offering_ids raise error, incompatible selected offerings
    are never silently swapped, and default primary vs user_selected are distinguishable.
    """
    service = VenueRecommendationService()

    with pytest.raises(UnknownOfferingSelectionError, match="OFF-DOES-NOT-EXIST"):
        service.recommend(
            VenueRecommendationRequest(
                location="Sample Central Zone",
                available_time_minutes=120,
                budget=Decimal("1000"),
                group_size=2,
                selected_offering_ids=["OFF-DOES-NOT-EXIST"],
            )
        )

    # Board-game offering has min_group_size=2. With group_size=1, cafe must NOT silently swap to food!
    resp_incompatible = service.recommend(
        VenueRecommendationRequest(
            location="Sample Central Zone",
            available_time_minutes=120,
            budget=Decimal("1000"),
            group_size=1,
            selected_offering_ids=["OFF-SAMPLE-CAFE-GAMES"],
        )
    )
    assert "VEN-SAMPLE-CAFE-001" not in [
        r.venue.id for r in resp_incompatible.recommendations
    ]

    # Default vs explicit selection on cafe
    resp_default = service.recommend(
        VenueRecommendationRequest(
            location="Sample Central Zone",
            available_time_minutes=120,
            budget=Decimal("1000"),
            group_size=4,
            preferred_categories=[DiscoveryCategory.FOOD_AND_CAFES, DiscoveryCategory.UNIQUE_EXPERIENCES],
            interests=["coffee"],
        )
    )
    cafe_default = next(
        r for r in resp_default.recommendations if r.venue.id == "VEN-SAMPLE-CAFE-001"
    )
    assert cafe_default.primary_offering is not None
    assert cafe_default.primary_offering.offering.id == "OFF-SAMPLE-CAFE-FOOD"
    assert cafe_default.primary_offering.selection_source == "default_top_ranked"
    assert [o.offering.id for o in cafe_default.optional_offerings] == ["OFF-SAMPLE-CAFE-GAMES"]
    # Only food (300*4=1200) is billed, board games (500) excluded
    assert cafe_default.cost_breakdown.total_group_cost == Decimal("1200.00")

    resp_explicit = service.recommend(
        VenueRecommendationRequest(
            location="Sample Central Zone",
            available_time_minutes=120,
            budget=Decimal("1000"),
            group_size=4,
            selected_offering_ids=["OFF-SAMPLE-CAFE-GAMES"],
        )
    )
    cafe_explicit = next(
        r for r in resp_explicit.recommendations if r.venue.id == "VEN-SAMPLE-CAFE-001"
    )
    assert cafe_explicit.primary_offering is not None
    assert cafe_explicit.primary_offering.offering.id == "OFF-SAMPLE-CAFE-GAMES"
    assert cafe_explicit.primary_offering.selection_source == "user_selected"
    assert cafe_explicit.cost_breakdown.total_group_cost == Decimal("500.00")


def test_unknown_prices_honest_handling(isolated_unconfigured_env: None) -> None:
    """Unknown entry prices stay None (distinct from FREE 0.00) and mark conditional totals."""
    service = VenueRecommendationService()

    default_resp = service.recommend(
        VenueRecommendationRequest(
            location="Sample Old Ridge",
            available_time_minutes=120,
            budget=Decimal("500"),
            group_size=2,
            include_unknown_prices=False,
        )
    )
    assert "VEN-SAMPLE-HER-001" not in [r.venue.id for r in default_resp.recommendations]

    # FREE entry (VEN-SAMPLE-WF-001) must explicitly keep Decimal("0.00")
    wf = next(
        r for r in default_resp.recommendations if r.venue.id == "VEN-SAMPLE-WF-001"
    )
    assert wf.cost_breakdown.venue_entry_price_known is True
    assert wf.cost_breakdown.venue_entry_group_cost == Decimal("0.00")
    assert wf.cost_breakdown.venue_entry_per_person_cost == Decimal("0.00")
    assert wf.cost_breakdown.has_unknown_price_component is False
    assert wf.cost_breakdown.budget_fit_status == "confirmed_within_budget"
    assert wf.cost_breakdown.is_final_total_confirmed is True

    opt_in_resp = service.recommend(
        VenueRecommendationRequest(
            location="Sample Old Ridge",
            available_time_minutes=120,
            budget=Decimal("500"),
            group_size=2,
            include_unknown_prices=True,
        )
    )
    fort = next(
        r for r in opt_in_resp.recommendations if r.venue.id == "VEN-SAMPLE-HER-001"
    )
    assert fort.recommendation_mode == "venue_only"
    assert fort.cost_breakdown.has_unknown_price_component is True
    assert fort.cost_breakdown.venue_entry_price_known is False
    assert fort.cost_breakdown.venue_entry_group_cost is None
    assert fort.cost_breakdown.venue_entry_per_person_cost is None
    assert fort.cost_breakdown.budget_fit_status == "conditional_partial_known_only"
    assert fort.cost_breakdown.is_final_total_confirmed is False
    assert any("known-cost subtotal" in n.lower() for n in fort.cost_breakdown.pricing_notes)
    assert fort.score_breakdown["budget_fit"] == 4.0

    # UNKNOWN entry + selected known offering (600 flat_fee for 2 -> 300/person known subtotal)
    fort_with_tour_resp = service.recommend(
        VenueRecommendationRequest(
            location="Sample Old Ridge",
            available_time_minutes=120,
            budget=Decimal("500"),
            group_size=2,
            selected_offering_ids=["OFF-SAMPLE-HER-TOUR"],
            include_unknown_prices=True,
        )
    )
    fort_tour = next(
        r for r in fort_with_tour_resp.recommendations if r.venue.id == "VEN-SAMPLE-HER-001"
    )
    assert fort_tour.cost_breakdown.venue_entry_price_known is False
    assert fort_tour.cost_breakdown.venue_entry_group_cost is None
    assert fort_tour.cost_breakdown.venue_entry_per_person_cost is None
    assert fort_tour.cost_breakdown.selected_offerings_group_cost == Decimal("600.00")
    assert fort_tour.cost_breakdown.total_group_cost == Decimal("600.00")
    assert fort_tour.cost_breakdown.total_per_person_cost == Decimal("300.00")
    assert fort_tour.cost_breakdown.budget_fit_status == "conditional_partial_known_only"
    assert fort_tour.cost_breakdown.is_final_total_confirmed is False

    # CostBreakdown must reject representing unknown entry as 0.00
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        CostBreakdown(
            venue_entry_price_known=False,
            venue_entry_group_cost=Decimal("0.00"),
            venue_entry_per_person_cost=Decimal("0.00"),
            total_group_cost=Decimal("0.00"),
            total_per_person_cost=Decimal("0.00"),
            has_unknown_price_component=True,
        )

    # If user selects the 600 flat_fee tour on budget=200 (group=2 -> 300/person > 200),
    # known subtotal alone exceeds budget, so it must be excluded even with include_unknown_prices=True!
    over_known_resp = service.recommend(
        VenueRecommendationRequest(
            location="Sample Old Ridge",
            available_time_minutes=120,
            budget=Decimal("200"),
            group_size=2,
            selected_offering_ids=["OFF-SAMPLE-HER-TOUR"],
            include_unknown_prices=True,
        )
    )
    assert "VEN-SAMPLE-HER-001" not in [r.venue.id for r in over_known_resp.recommendations]


def test_bidirectional_travel_time_and_missing_return_leg(
    isolated_unconfigured_env: None,
) -> None:
    """Both outbound and return legs are required for confirmed_complete_outing."""
    dataset = load_combined_sample_venue_dataset()
    base_wf = next(v for v in dataset.venues if v.id == "VEN-SAMPLE-WF-001")
    verified_wf = base_wf.model_copy(
        update={
            "coordinates": Coordinates(latitude=12.9900, longitude=77.6100, is_verified=True),
        }
    )
    origin = Coordinates(latitude=12.9716, longitude=77.5946, is_verified=True)

    # Outbound=15m, Return=25m, Visit=75m -> Total=115m
    router_asym = LocationService(
        config=ExternalServicesConfig(None, None, "stub_bidirectional_router", "key"),
        routing_provider=_AsymmetricBidirectionalRouter(outbound_min=15, return_min=25),
    )
    svc = VenueRecommendationService(
        dataset=VenueDataset(
            venues=[verified_wf],
            offerings=[],
            offerings_by_venue={verified_wf.id: []},
        ),
        location_service=router_asym,
    )

    # Fits 120m (75 + 15 + 25 = 115)
    ok_resp = svc.recommend(
        VenueRecommendationRequest(
            location="Origin",
            coordinates=origin,
            available_time_minutes=120,
            budget=Decimal("500"),
            group_size=2,
        )
    )
    assert ok_resp.total_matches == 1
    assert ok_resp.recommendations[0].travel_time_status == "route_estimates_available"
    assert ok_resp.recommendations[0].time_fit_status == "confirmed_complete_outing"
    assert ok_resp.recommendations[0].estimated_round_trip_travel_minutes == 40
    assert ok_resp.recommendations[0].total_outing_minutes == 115

    # Fails 105m (even though 75 + 15*2 = 105 would fit if return had been assumed equal!)
    too_short_resp = svc.recommend(
        VenueRecommendationRequest(
            location="Origin",
            coordinates=origin,
            available_time_minutes=105,
            budget=Decimal("500"),
            group_size=2,
        )
    )
    assert too_short_resp.total_matches == 0

    # Missing return leg -> conditional_activity_only (never assumes return == outbound)
    router_one_way = LocationService(
        config=ExternalServicesConfig(None, None, "stub_bidirectional_router", "key"),
        routing_provider=_AsymmetricBidirectionalRouter(outbound_min=15, return_min=None),
    )
    svc_one_way = VenueRecommendationService(
        dataset=VenueDataset(
            venues=[verified_wf],
            offerings=[],
            offerings_by_venue={verified_wf.id: []},
        ),
        location_service=router_one_way,
    )
    one_way_resp = svc_one_way.recommend(
        VenueRecommendationRequest(
            location="Origin",
            coordinates=origin,
            available_time_minutes=105,
            budget=Decimal("500"),
            group_size=2,
        )
    )
    assert one_way_resp.total_matches == 1
    assert one_way_resp.recommendations[0].travel_time_status == "partial_only"
    assert one_way_resp.recommendations[0].time_fit_status == "conditional_activity_only"


def test_facility_filters_surprise_me_and_api_endpoint(
    client: TestClient, isolated_unconfigured_env: None
) -> None:
    """Verify POST /venue-recommendations, Surprise Me diversity, tri-state facilities, and OpenAPI."""
    # Tri-state pet_friendly=True returns only VEN-SAMPLE-CAFE-001 (unknown/False excluded)
    fac_resp = client.post(
        "/venue-recommendations",
        json={
            "location": "Sample Central Zone",
            "available_time_minutes": 180,
            "budget": "1000.00",
            "group_size": 2,
            "facility_filters": {"pet_friendly": True},
        },
    )
    assert fac_resp.status_code == 200
    fac_data = fac_resp.json()
    assert fac_data["total_matches"] == 1
    assert fac_data["recommendations"][0]["venue"]["id"] == "VEN-SAMPLE-CAFE-001"
    assert fac_data["recommendations"][0]["opening_hours_verified_live"] is False

    # Surprise Me searches across all 4 categories with zero duplicate venues
    surprise_resp = client.post(
        "/venue-recommendations",
        json={
            "location": "Sample City",
            "available_time_minutes": 180,
            "budget": "1000.00",
            "group_size": 2,
            "surprise_me": True,
        },
    )
    assert surprise_resp.status_code == 200
    surprise_data = surprise_resp.json()
    assert surprise_data["surprise_me_applied"] is True
    assert surprise_data["total_matches"] > 1
    venue_ids = [r["venue"]["id"] for r in surprise_data["recommendations"]]
    assert len(set(venue_ids)) == len(venue_ids)
    # First 4 slots should represent diverse primary categories when all 4 categories qualify
    top4_cats = []
    for rec in surprise_data["recommendations"][:4]:
        if rec["primary_offering"] is not None:
            top4_cats.append(rec["primary_offering"]["offering"]["discovery_categories"][0])
        else:
            top4_cats.append(rec["venue"]["discovery_categories"][0])
    assert len(set(top4_cats)) == 4

    # Nonexistent selected_offering_ids returns HTTP 422
    bad_sel = client.post(
        "/venue-recommendations",
        json={
            "location": "Sample City",
            "available_time_minutes": 120,
            "budget": "500.00",
            "group_size": 2,
            "selected_offering_ids": ["OFF-UNKNOWN-999"],
        },
    )
    assert bad_sel.status_code == 422

    # OpenAPI includes new endpoint while preserving all existing endpoints
    openapi_paths = client.get("/openapi.json").json()["paths"]
    for expected in ("/", "/health", "/activities", "/recommendations", "/venue-recommendations"):
        assert expected in openapi_paths


def test_non_live_route_results_remain_conditional(
    isolated_unconfigured_env: None,
) -> None:
    """Route results with is_live_maps_data=False must never claim verified timing."""
    dataset = load_combined_sample_venue_dataset()
    base_wf = next(v for v in dataset.venues if v.id == "VEN-SAMPLE-WF-001")
    verified_wf = base_wf.model_copy(
        update={
            "coordinates": Coordinates(latitude=12.9900, longitude=77.6100, is_verified=True),
        }
    )
    origin = Coordinates(latitude=12.9716, longitude=77.5946, is_verified=True)

    non_live_router = LocationService(
        config=ExternalServicesConfig(None, None, "stub_non_live_router", "key"),
        routing_provider=_AsymmetricBidirectionalRouter(
            outbound_min=15, return_min=15, is_live=False
        ),
    )
    svc = VenueRecommendationService(
        dataset=VenueDataset(
            venues=[verified_wf],
            offerings=[],
            offerings_by_venue={verified_wf.id: []},
        ),
        location_service=non_live_router,
    )
    resp = svc.recommend(
        VenueRecommendationRequest(
            location="Origin",
            coordinates=origin,
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=2,
        )
    )
    assert resp.travel_time_data_available is False
    assert resp.total_matches == 1
    rec = resp.recommendations[0]
    assert rec.travel_time_status == "unavailable"
    assert rec.time_fit_status == "conditional_activity_only"
    assert rec.estimated_round_trip_travel_minutes is None
    assert rec.total_outing_minutes is None


def test_weather_unsuitable_and_operational_closures_excluded(
    isolated_unconfigured_env: None,
) -> None:
    """Weather-unsuitable, temporarily_closed, and seasonally_closed venues are excluded."""
    dataset = load_combined_sample_venue_dataset()
    base_wf = next(v for v in dataset.venues if v.id == "VEN-SAMPLE-WF-001")
    base_cafe = next(v for v in dataset.venues if v.id == "VEN-SAMPLE-CAFE-001")
    cafe_offerings = list(dataset.offerings_by_venue[base_cafe.id])

    # 1. Known rainy weather excludes outdoor sunny/cloudy-only waterfall while keeping cafe
    svc_full = VenueRecommendationService()
    rainy_resp = svc_full.recommend(
        VenueRecommendationRequest(
            location="Sample Forest",
            available_time_minutes=180,
            budget=Decimal("1000"),
            group_size=2,
            weather_condition=WeatherCondition.RAINY,
        )
    )
    rainy_ids = {r.venue.id for r in rainy_resp.recommendations}
    assert "VEN-SAMPLE-WF-001" not in rainy_ids
    assert "VEN-SAMPLE-CAFE-001" in rainy_ids

    # 2. Temporarily closed and seasonally closed venues are excluded
    temp_closed = base_wf.model_copy(
        update={
            "id": "VEN-TEMP-CLOSED",
            "operational_status": OperationalStatusInfo(
                status="temporarily_closed",
                verification_status=VerificationStatus.SAMPLE_DEMO,
                reason="Maintenance",
            ),
        }
    )
    seasonal_closed = base_cafe.model_copy(
        update={
            "id": "VEN-SEASONAL-CLOSED",
            "operational_status": OperationalStatusInfo(
                status="seasonally_closed",
                verification_status=VerificationStatus.SAMPLE_DEMO,
                reason="Off-season",
            ),
        }
    )
    seasonal_offerings = [
        o.model_copy(update={"venue_id": "VEN-SEASONAL-CLOSED"})
        for o in cafe_offerings
    ]
    svc_closed = VenueRecommendationService(
        dataset=VenueDataset(
            venues=[temp_closed, seasonal_closed],
            offerings=seasonal_offerings,
            offerings_by_venue={
                "VEN-TEMP-CLOSED": [],
                "VEN-SEASONAL-CLOSED": seasonal_offerings,
            },
        )
    )
    closed_resp = svc_closed.recommend(
        VenueRecommendationRequest(
            location="Sample City",
            available_time_minutes=180,
            budget=Decimal("1000"),
            group_size=2,
        )
    )
    assert closed_resp.total_matches == 0


def test_sold_out_and_unavailable_offerings_excluded(
    isolated_unconfigured_env: None,
) -> None:
    """Sold-out and unavailable offerings must be excluded and never silently substituted."""
    dataset = load_combined_sample_venue_dataset()
    cafe = next(v for v in dataset.venues if v.id == "VEN-SAMPLE-CAFE-001")
    food_orig, games_orig = dataset.offerings_by_venue[cafe.id]

    sold_out_food = food_orig.model_copy(
        update={
            "availability": OfferingAvailabilityInfo(
                status="sold_out",
                verification_status=VerificationStatus.SAMPLE_DEMO,
            )
        }
    )
    unavailable_games = games_orig.model_copy(
        update={
            "availability": OfferingAvailabilityInfo(
                status="unavailable",
                verification_status=VerificationStatus.SAMPLE_DEMO,
            )
        }
    )
    svc = VenueRecommendationService(
        dataset=VenueDataset(
            venues=[cafe],
            offerings=[sold_out_food, unavailable_games],
            offerings_by_venue={cafe.id: [sold_out_food, unavailable_games]},
        )
    )

    resp_all_down = svc.recommend(
        VenueRecommendationRequest(
            location="Sample Central Zone",
            available_time_minutes=180,
            budget=Decimal("1000"),
            group_size=2,
        )
    )
    assert resp_all_down.total_matches == 0

    # When one offering is available and another is sold_out, selecting the sold_out one
    # must exclude the venue instead of silently replacing it with the available one.
    svc_mixed = VenueRecommendationService(
        dataset=VenueDataset(
            venues=[cafe],
            offerings=[sold_out_food, games_orig],
            offerings_by_venue={cafe.id: [sold_out_food, games_orig]},
        )
    )
    resp_selected_sold_out = svc_mixed.recommend(
        VenueRecommendationRequest(
            location="Sample Central Zone",
            available_time_minutes=180,
            budget=Decimal("1000"),
            group_size=2,
            selected_offering_ids=[sold_out_food.id],
        )
    )
    assert resp_selected_sold_out.total_matches == 0


class _FlexibleLegRouter:
    """Stub router allowing independent distance/time/availability per leg."""

    provider_name = "stub_flexible_router"

    def __init__(
        self,
        outbound_result: DistanceResult,
        return_result: DistanceResult,
    ) -> None:
        self.outbound_result = outbound_result
        self.return_result = return_result

    def fetch_route_metrics(
        self,
        origin: Coordinates,
        destination: Coordinates,
        api_key: str,
    ) -> DistanceResult:
        is_outbound = abs(origin.latitude - 12.9716) < 0.001
        return self.outbound_result if is_outbound else self.return_result


def test_separated_road_distance_vs_bidirectional_time_validation(
    isolated_unconfigured_env: None,
) -> None:
    """
    Verify distance validation uses available road distance before Haversine fallback,
    even when travel time is missing or one leg is incomplete.
    """
    dataset = load_combined_sample_venue_dataset()
    base_wf = next(v for v in dataset.venues if v.id == "VEN-SAMPLE-WF-001")
    # Straight-line distance from (12.9716, 77.5946) to (12.9900, 77.6100) is ~2.64 km (<< 15 km)
    verified_wf = base_wf.model_copy(
        update={
            "coordinates": Coordinates(latitude=12.9900, longitude=77.6100, is_verified=True),
        }
    )
    origin = Coordinates(latitude=12.9716, longitude=77.5946, is_verified=True)
    wf_dataset = VenueDataset(
        venues=[verified_wf],
        offerings=[],
        offerings_by_venue={verified_wf.id: []},
    )
    unavail_leg = DistanceResult(
        available=False,
        distance_type="unavailable",
        is_live_maps_data=False,
        provider="stub_flexible_router",
        message="Unavailable leg.",
    )

    # 1. Outbound road distance (20 km > 15 km) with missing travel time -> MUST exclude (no Haversine fallback)
    svc_out_far = VenueRecommendationService(
        dataset=wf_dataset,
        location_service=LocationService(
            config=ExternalServicesConfig(None, None, "stub_flexible_router", "key"),
            routing_provider=_FlexibleLegRouter(
                outbound_result=DistanceResult(
                    available=True,
                    distance_type="road_routing",
                    road_distance_km=20.0,
                    estimated_travel_time_minutes=None,
                    is_live_maps_data=True,
                    provider="stub_flexible_router",
                    message="Road distance only.",
                ),
                return_result=unavail_leg,
            ),
        ),
    )
    assert (
        svc_out_far.recommend(
            VenueRecommendationRequest(
                location="Origin",
                coordinates=origin,
                available_time_minutes=180,
                budget=Decimal("500"),
                group_size=2,
                max_distance_km=15.0,
            )
        ).total_matches
        == 0
    )

    # 2. Return road distance (22 km > 15 km) while outbound is incomplete -> MUST exclude
    svc_ret_far = VenueRecommendationService(
        dataset=wf_dataset,
        location_service=LocationService(
            config=ExternalServicesConfig(None, None, "stub_flexible_router", "key"),
            routing_provider=_FlexibleLegRouter(
                outbound_result=unavail_leg,
                return_result=DistanceResult(
                    available=True,
                    distance_type="road_routing",
                    road_distance_km=22.0,
                    estimated_travel_time_minutes=None,
                    is_live_maps_data=True,
                    provider="stub_flexible_router",
                    message="Return road distance only.",
                ),
            ),
        ),
    )
    assert (
        svc_ret_far.recommend(
            VenueRecommendationRequest(
                location="Origin",
                coordinates=origin,
                available_time_minutes=180,
                budget=Decimal("500"),
                group_size=2,
                max_distance_km=15.0,
            )
        ).total_matches
        == 0
    )

    # 3. Configured routing failed on both legs -> road distance & ETA strictly unavailable,
    #    approximate straight-line proximity (~2.64 km <= 15 km) retains venue conditionally without claiming road distance
    svc_haversine = VenueRecommendationService(
        dataset=wf_dataset,
        location_service=LocationService(
            config=ExternalServicesConfig(None, None, "stub_flexible_router", "key"),
            routing_provider=_FlexibleLegRouter(
                outbound_result=unavail_leg,
                return_result=unavail_leg,
            ),
        ),
    )
    hav_resp = svc_haversine.recommend(
        VenueRecommendationRequest(
            location="Origin",
            coordinates=origin,
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=2,
            max_distance_km=15.0,
        )
    )
    assert hav_resp.total_matches == 1
    assert hav_resp.recommendations[0].distance_type == "unavailable"
    assert hav_resp.recommendations[0].distance_km is None
    assert hav_resp.recommendations[0].approximate_proximity_km is not None
    assert hav_resp.recommendations[0].approximate_proximity_km <= 15.0
    assert hav_resp.recommendations[0].travel_time_status == "unavailable"
    assert hav_resp.recommendations[0].time_fit_status == "conditional_activity_only"

    # 4. Both live route legs available -> confirmed complete outing
    svc_both_live = VenueRecommendationService(
        dataset=wf_dataset,
        location_service=LocationService(
            config=ExternalServicesConfig(None, None, "stub_flexible_router", "key"),
            routing_provider=_FlexibleLegRouter(
                outbound_result=DistanceResult(
                    available=True,
                    distance_type="road_routing",
                    road_distance_km=6.0,
                    estimated_travel_time_minutes=12,
                    is_live_maps_data=True,
                    provider="stub_flexible_router",
                    message="Live outbound.",
                ),
                return_result=DistanceResult(
                    available=True,
                    distance_type="road_routing",
                    road_distance_km=6.5,
                    estimated_travel_time_minutes=18,
                    is_live_maps_data=True,
                    provider="stub_flexible_router",
                    message="Live return.",
                ),
            ),
        ),
    )
    live_resp = svc_both_live.recommend(
        VenueRecommendationRequest(
            location="Origin",
            coordinates=origin,
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=2,
            max_distance_km=15.0,
        )
    )
    assert live_resp.total_matches == 1
    assert live_resp.recommendations[0].distance_type == "road_routing"
    assert live_resp.recommendations[0].distance_km == 6.0  # uses outbound distance
    assert live_resp.recommendations[0].travel_time_status == "route_estimates_available"
    assert live_resp.recommendations[0].time_fit_status == "confirmed_complete_outing"
    assert live_resp.recommendations[0].estimated_round_trip_travel_minutes == 30
    assert live_resp.recommendations[0].total_outing_minutes == 105
