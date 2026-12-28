"""Focused unit tests for Stage 8A additive Venue + Offering Pydantic schemas."""

import math
from decimal import Decimal

from pydantic import ValidationError
import pytest

from models import (
    CostBreakdown,
    DiscoveryCategory,
    FacilityStatus,
    Offering,
    OfferingAvailabilityInfo,
    OfferingType,
    OpeningHoursInfo,
    OperationalStatusInfo,
    PlaceType,
    PriceInfo,
    PricingUnit,
    RecommendedOffering,
    RecommendedVenue,
    Venue,
    VenueFacilities,
    VenueFacilityFilters,
    VenueRecommendationRequest,
    VenueRecommendationResponse,
    VerificationStatus,
    WeatherCondition,
    WeatherContext,
)


def _sample_waterfall_venue() -> Venue:
    return Venue(
        id="VEN-SAMPLE-WF-001",
        name="Sample Cascade Waterfall",
        place_type=PlaceType.WATERFALL,
        discovery_categories=[DiscoveryCategory.NATURE_AND_TOURIST],
        description="Free-to-visit natural waterfall (sample/demo venue).",
        location="Sample Forest Zone",
        indoor_outdoor="outdoor",
        weather_suitability=[WeatherCondition.SUNNY, WeatherCondition.CLOUDY],
        entry_charge=PriceInfo(
            pricing_unit=PricingUnit.FREE,
            amount=Decimal("0.00"),
            verification_status=VerificationStatus.SAMPLE_DEMO,
        ),
        supports_standalone_visit=True,
        estimated_visit_duration_minutes=75,
        interest_tags=["waterfall", "nature"],
    )


def _sample_cafe_venue() -> Venue:
    return Venue(
        id="VEN-SAMPLE-CAFE-001",
        name="Sample Courtyard Board-Game Café",
        place_type=PlaceType.CAFE,
        discovery_categories=[
            DiscoveryCategory.FOOD_AND_CAFES,
            DiscoveryCategory.UNIQUE_EXPERIENCES,
        ],
        description="Garden café offering snacks and board games (sample/demo).",
        location="Sample Central Zone",
        indoor_outdoor="mixed",
        weather_suitability=[WeatherCondition.SUNNY, WeatherCondition.RAINY],
        opening_hours=OpeningHoursInfo(
            schedule_text="Sample demo hours: 10:00 - 22:00",
            verification_status=VerificationStatus.SAMPLE_DEMO,
        ),
        operational_status=OperationalStatusInfo(
            status="open_normally",
            verification_status=VerificationStatus.SAMPLE_DEMO,
        ),
        entry_charge=PriceInfo(
            pricing_unit=PricingUnit.PER_PERSON,
            amount=Decimal("50.00"),
            verification_status=VerificationStatus.SAMPLE_DEMO,
        ),
        facilities=VenueFacilities(
            pet_friendly=FacilityStatus(
                available=True, verification_status=VerificationStatus.SAMPLE_DEMO
            ),
            wheelchair_accessible=FacilityStatus(),
        ),
        supports_standalone_visit=False,
        min_group_size=1,
        max_group_size=12,
        interest_tags=["cafe", "board games"],
    )


def _sample_offering(
    offering_id: str = "OFF-SAMPLE-001",
    venue_id: str = "VEN-SAMPLE-CAFE-001",
    is_mandatory: bool = False,
) -> Offering:
    return Offering(
        id=offering_id,
        venue_id=venue_id,
        name="Sample Board-Game Table Rental",
        offering_type=OfferingType.BOARD_GAMES,
        discovery_categories=[DiscoveryCategory.UNIQUE_EXPERIENCES],
        description="Board-game table for up to 6 players (sample/demo).",
        interest_tags=["board games", "indoor"],
        price_info=PriceInfo(
            pricing_unit=PricingUnit.PER_TABLE,
            amount=Decimal("500.00"),
            unit_capacity=6,
            verification_status=VerificationStatus.SAMPLE_DEMO,
        ),
        estimated_duration_minutes=60,
        min_group_size=2,
        max_group_size=12,
        is_mandatory=is_mandatory,
        availability=OfferingAvailabilityInfo(
            status="sample_available",
            verification_status=VerificationStatus.SAMPLE_DEMO,
        ),
    )


def test_price_info_free_and_unknown_invariants() -> None:
    """Free prices require Decimal 0; unknown prices forbid numeric amounts."""
    free_price = PriceInfo(
        pricing_unit=PricingUnit.FREE,
        amount=Decimal("0.00"),
        verification_status=VerificationStatus.SAMPLE_DEMO,
    )
    assert free_price.amount == Decimal("0.00")

    unknown_price = PriceInfo(
        pricing_unit=PricingUnit.UNKNOWN,
        amount=None,
        verification_status=VerificationStatus.UNKNOWN,
    )
    assert unknown_price.amount is None

    with pytest.raises(ValidationError):
        PriceInfo(
            pricing_unit=PricingUnit.UNKNOWN,
            amount=Decimal("0"),
            verification_status=VerificationStatus.UNKNOWN,
        )

    with pytest.raises(ValidationError):
        PriceInfo(
            pricing_unit=PricingUnit.FREE,
            amount=Decimal("50"),
            verification_status=VerificationStatus.SAMPLE_DEMO,
        )


def test_price_info_shared_and_hourly_rules() -> None:
    """Validate per_table capacity, flat_fee no capacity, and required hourly_scope."""
    table_price = PriceInfo(
        pricing_unit=PricingUnit.PER_TABLE,
        amount=Decimal("500.00"),
        unit_capacity=6,
        verification_status=VerificationStatus.SAMPLE_DEMO,
    )
    assert table_price.unit_capacity == 6

    hourly_table = PriceInfo(
        pricing_unit=PricingUnit.PER_HOUR,
        amount=Decimal("400.00"),
        hourly_scope="per_table",
        unit_capacity=4,
        hourly_rounding="ceil_hour",
        verification_status=VerificationStatus.SAMPLE_DEMO,
    )
    assert hourly_table.hourly_scope == "per_table"

    flat_price = PriceInfo(
        pricing_unit=PricingUnit.FLAT_FEE,
        amount=Decimal("1000.00"),
        verification_status=VerificationStatus.SAMPLE_DEMO,
    )
    assert flat_price.unit_capacity is None

    with pytest.raises(ValidationError):
        PriceInfo(
            pricing_unit=PricingUnit.PER_TABLE,
            amount=Decimal("500.00"),
            verification_status=VerificationStatus.SAMPLE_DEMO,
        )

    with pytest.raises(ValidationError):
        PriceInfo(
            pricing_unit=PricingUnit.PER_HOUR,
            amount=Decimal("400.00"),
            verification_status=VerificationStatus.SAMPLE_DEMO,
        )

    with pytest.raises(ValidationError):
        PriceInfo(
            pricing_unit=PricingUnit.FLAT_FEE,
            amount=Decimal("500.00"),
            unit_capacity=4,
            verification_status=VerificationStatus.SAMPLE_DEMO,
        )


def test_availability_and_facility_honesty_validators() -> None:
    """Unknown facility stays None, and sample/unknown data cannot claim live booking."""
    unknown_facility = FacilityStatus()
    assert unknown_facility.available is None
    assert unknown_facility.verification_status == VerificationStatus.UNKNOWN

    with pytest.raises(ValidationError):
        FacilityStatus(available=False, verification_status=VerificationStatus.UNKNOWN)

    with pytest.raises(ValidationError):
        OfferingAvailabilityInfo(
            status="confirmed_available",
            verification_status=VerificationStatus.SAMPLE_DEMO,
        )

    with pytest.raises(ValidationError):
        OpeningHoursInfo(
            schedule_text="09:00 - 18:00",
            verification_status=VerificationStatus.UNKNOWN,
        )

    with pytest.raises(ValidationError):
        OperationalStatusInfo(
            status="open_normally",
            verification_status=VerificationStatus.UNKNOWN,
        )


def test_venue_and_offering_constraints() -> None:
    """Validate standalone duration, duplicate categories, group bounds, and sample flags."""
    wf = _sample_waterfall_venue()
    cafe = _sample_cafe_venue()
    assert len(cafe.discovery_categories) == 2
    assert wf.supports_standalone_visit is True

    with pytest.raises(ValidationError):
        Venue(
            id="VEN-BAD-1",
            name="Standalone Without Duration",
            place_type=PlaceType.WATERFALL,
            discovery_categories=[DiscoveryCategory.NATURE_AND_TOURIST],
            description="Missing visit duration.",
            location="Sample Zone",
            indoor_outdoor="outdoor",
            weather_suitability=[WeatherCondition.SUNNY],
            entry_charge=PriceInfo(
                pricing_unit=PricingUnit.FREE,
                amount=Decimal("0"),
                verification_status=VerificationStatus.SAMPLE_DEMO,
            ),
            supports_standalone_visit=True,
            estimated_visit_duration_minutes=None,
        )

    with pytest.raises(ValidationError):
        Venue(
            id="VEN-BAD-2",
            name="Duplicate Categories",
            place_type=PlaceType.CAFE,
            discovery_categories=[
                DiscoveryCategory.FOOD_AND_CAFES,
                DiscoveryCategory.FOOD_AND_CAFES,
            ],
            description="Duplicate discovery categories.",
            location="Sample Zone",
            indoor_outdoor="indoor",
            weather_suitability=[WeatherCondition.ANY],
            entry_charge=PriceInfo(
                pricing_unit=PricingUnit.FREE,
                amount=Decimal("0"),
                verification_status=VerificationStatus.SAMPLE_DEMO,
            ),
        )

    with pytest.raises(ValidationError):
        Offering(
            id="OFF-BAD-1",
            venue_id="VEN-SAMPLE-CAFE-001",
            name="Sample Claiming Verified",
            offering_type=OfferingType.FOOD,
            discovery_categories=[DiscoveryCategory.FOOD_AND_CAFES],
            description="Invalid sample verified claim.",
            interest_tags=["food"],
            price_info=PriceInfo(
                pricing_unit=PricingUnit.PER_PERSON,
                amount=Decimal("200"),
                verification_status=VerificationStatus.SAMPLE_DEMO,
            ),
            estimated_duration_minutes=45,
            is_sample_data=True,
            verification_status=VerificationStatus.VERIFIED,
        )


def test_venue_recommendation_request_and_no_double_charge_guarantees() -> None:
    """Validate request fields, single entry billing, and non-overlapping offerings."""
    req = VenueRecommendationRequest(
        location="Sample City",
        available_time_minutes=150,
        budget=Decimal("600.00"),
        group_size=7,
        surprise_me=True,
        selected_offering_ids=[" OFF-SAMPLE-001 ", "OFF-SAMPLE-001"],
        facility_filters=VenueFacilityFilters(pet_friendly=True),
    )
    assert req.selected_offering_ids == ["OFF-SAMPLE-001"]
    assert req.facility_filters.pet_friendly is True

    cafe = _sample_cafe_venue()
    off_primary = RecommendedOffering(
        offering=_sample_offering("OFF-SAMPLE-001", cafe.id),
        calculated_group_cost=Decimal("1000.00"),
        calculated_per_person_cost=Decimal("142.86"),
        units_required=2,
        match_score=85.0,
    )
    off_optional = RecommendedOffering(
        offering=_sample_offering("OFF-SAMPLE-002", cafe.id),
        calculated_group_cost=Decimal("1400.00"),
        calculated_per_person_cost=Decimal("200.00"),
        units_required=1,
        match_score=70.0,
    )

    valid_rec = RecommendedVenue(
        venue=cafe,
        recommendation_mode="venue_with_offering",
        primary_offering=off_primary,
        mandatory_offerings=[],
        selected_offerings=[off_primary],
        optional_offerings=[off_optional],
        cost_breakdown=CostBreakdown(
            entry_charge_applied_once=True,
            venue_entry_group_cost=Decimal("350.00"),
            venue_entry_per_person_cost=Decimal("50.00"),
            mandatory_offerings_group_cost=Decimal("0.00"),
            selected_offerings_group_cost=Decimal("1000.00"),
            total_group_cost=Decimal("1350.00"),
            total_per_person_cost=Decimal("192.86"),
            included_offering_ids=["OFF-SAMPLE-001"],
        ),
        match_score=85.0,
        total_selected_duration_minutes=60,
    )
    resp = VenueRecommendationResponse(
        request_summary=req,
        weather_context=WeatherContext(),
        surprise_me_applied=True,
        total_matches=1,
        recommendations=[valid_rec],
        message="Valid sample venue recommendation.",
    )
    assert resp.total_matches == 1

    # Prevent double-counted entry charges
    with pytest.raises(ValidationError):
        CostBreakdown(
            entry_charge_applied_once=False,
            venue_entry_group_cost=Decimal("700.00"),
            venue_entry_per_person_cost=Decimal("100.00"),
            total_group_cost=Decimal("700.00"),
            total_per_person_cost=Decimal("100.00"),
        )

    # Prevent optional offering from also appearing in selected/billed offerings
    with pytest.raises(ValidationError):
        RecommendedVenue(
            venue=cafe,
            recommendation_mode="venue_with_offering",
            primary_offering=off_primary,
            selected_offerings=[off_primary],
            optional_offerings=[off_primary],
            cost_breakdown=valid_rec.cost_breakdown,
            match_score=85.0,
            total_selected_duration_minutes=60,
        )

    # Prevent duplicate venues in response
    with pytest.raises(ValidationError):
        VenueRecommendationResponse(
            request_summary=req,
            weather_context=WeatherContext(),
            total_matches=2,
            recommendations=[valid_rec, valid_rec],
            message="Duplicate venues should fail.",
        )


@pytest.mark.parametrize(
    "paid_unit",
    [
        PricingUnit.PER_PERSON,
        PricingUnit.PER_GROUP,
        PricingUnit.PER_TABLE,
        PricingUnit.PER_HOUR,
        PricingUnit.FLAT_FEE,
    ],
)
@pytest.mark.parametrize("bad_amount", [Decimal("0"), Decimal("-10.00")])
def test_paid_pricing_units_reject_zero_and_negative_amounts(
    paid_unit: PricingUnit, bad_amount: Decimal
) -> None:
    """Paid pricing units must strictly require amount > 0 (never 0 or negative)."""
    kwargs: dict = {
        "pricing_unit": paid_unit,
        "amount": bad_amount,
        "verification_status": VerificationStatus.SAMPLE_DEMO,
    }
    if paid_unit == PricingUnit.PER_TABLE:
        kwargs["unit_capacity"] = 4
    elif paid_unit == PricingUnit.PER_HOUR:
        kwargs["hourly_scope"] = "per_person"

    with pytest.raises(ValidationError):
        PriceInfo(**kwargs)


def test_per_group_capacity_semantics() -> None:
    """
    PER_GROUP without unit_capacity covers the whole group as 1 unit;
    PER_GROUP with unit_capacity scales as ceil(group_size / unit_capacity).
    """
    cafe = _sample_cafe_venue()

    whole_group_price = PriceInfo(
        pricing_unit=PricingUnit.PER_GROUP,
        amount=Decimal("600.00"),
        unit_capacity=None,
        verification_status=VerificationStatus.SAMPLE_DEMO,
    )
    assert whole_group_price.unit_capacity is None
    whole_group_offering = _sample_offering("OFF-GRP-ALL", cafe.id).model_copy(
        update={"price_info": whole_group_price}
    )
    eval_whole = RecommendedOffering(
        offering=whole_group_offering,
        calculated_group_cost=Decimal("600.00"),
        calculated_per_person_cost=Decimal("75.00"),
        units_required=1,
        match_score=80.0,
    )
    assert eval_whole.units_required == 1

    capped_group_price = PriceInfo(
        pricing_unit=PricingUnit.PER_GROUP,
        amount=Decimal("600.00"),
        unit_capacity=4,
        verification_status=VerificationStatus.SAMPLE_DEMO,
    )
    group_size = 9
    expected_units = math.ceil(group_size / capped_group_price.unit_capacity)
    assert expected_units == 3
    capped_group_offering = _sample_offering("OFF-GRP-CAP", cafe.id).model_copy(
        update={"price_info": capped_group_price}
    )
    eval_capped = RecommendedOffering(
        offering=capped_group_offering,
        calculated_group_cost=Decimal("1800.00"),
        calculated_per_person_cost=Decimal("200.00"),
        units_required=expected_units,
        match_score=80.0,
    )
    assert eval_capped.units_required == 3


def test_primary_offering_uniqueness_and_billing_separation() -> None:
    """
    Primary offering may live in mandatory_offerings OR selected_offerings,
    never both, must not be omitted from billed lists, and cannot be charged twice.
    """
    cafe = _sample_cafe_venue()
    mandatory_item = RecommendedOffering(
        offering=_sample_offering("OFF-MAND-001", cafe.id, is_mandatory=True),
        calculated_group_cost=Decimal("500.00"),
        calculated_per_person_cost=Decimal("250.00"),
        units_required=1,
        match_score=85.0,
    )
    selected_item = RecommendedOffering(
        offering=_sample_offering("OFF-SEL-001", cafe.id, is_mandatory=False),
        calculated_group_cost=Decimal("500.00"),
        calculated_per_person_cost=Decimal("250.00"),
        units_required=1,
        match_score=80.0,
    )

    # 1. Primary offering in mandatory_offerings is valid
    rec_mandatory_primary = RecommendedVenue(
        venue=cafe,
        recommendation_mode="venue_with_offering",
        primary_offering=mandatory_item,
        mandatory_offerings=[mandatory_item],
        selected_offerings=[],
        cost_breakdown=CostBreakdown(
            entry_charge_applied_once=True,
            venue_entry_group_cost=Decimal("100.00"),
            venue_entry_per_person_cost=Decimal("50.00"),
            mandatory_offerings_group_cost=Decimal("500.00"),
            selected_offerings_group_cost=Decimal("0.00"),
            total_group_cost=Decimal("600.00"),
            total_per_person_cost=Decimal("300.00"),
            included_offering_ids=["OFF-MAND-001"],
        ),
        match_score=85.0,
        total_selected_duration_minutes=60,
    )
    assert rec_mandatory_primary.primary_offering.offering.id == "OFF-MAND-001"

    # 2. Primary offering in selected_offerings is valid
    rec_selected_primary = RecommendedVenue(
        venue=cafe,
        recommendation_mode="venue_with_offering",
        primary_offering=selected_item,
        mandatory_offerings=[],
        selected_offerings=[selected_item],
        cost_breakdown=CostBreakdown(
            entry_charge_applied_once=True,
            venue_entry_group_cost=Decimal("100.00"),
            venue_entry_per_person_cost=Decimal("50.00"),
            mandatory_offerings_group_cost=Decimal("0.00"),
            selected_offerings_group_cost=Decimal("500.00"),
            total_group_cost=Decimal("600.00"),
            total_per_person_cost=Decimal("300.00"),
            included_offering_ids=["OFF-SEL-001"],
        ),
        match_score=80.0,
        total_selected_duration_minutes=60,
    )
    assert rec_selected_primary.primary_offering.offering.id == "OFF-SEL-001"

    # 3. Same offering cannot appear in both mandatory_offerings and selected_offerings
    with pytest.raises(ValidationError):
        RecommendedVenue(
            venue=cafe,
            recommendation_mode="venue_with_offering",
            primary_offering=mandatory_item,
            mandatory_offerings=[mandatory_item],
            selected_offerings=[mandatory_item],
            cost_breakdown=CostBreakdown(
                entry_charge_applied_once=True,
                venue_entry_group_cost=Decimal("100.00"),
                venue_entry_per_person_cost=Decimal("50.00"),
                mandatory_offerings_group_cost=Decimal("500.00"),
                selected_offerings_group_cost=Decimal("500.00"),
                total_group_cost=Decimal("1100.00"),
                total_per_person_cost=Decimal("550.00"),
                included_offering_ids=["OFF-MAND-001"],
            ),
            match_score=85.0,
            total_selected_duration_minutes=60,
        )

    # 4. Primary offering missing from both mandatory and selected is rejected
    with pytest.raises(ValidationError):
        RecommendedVenue(
            venue=cafe,
            recommendation_mode="venue_with_offering",
            primary_offering=selected_item,
            mandatory_offerings=[mandatory_item],
            selected_offerings=[],
            cost_breakdown=rec_mandatory_primary.cost_breakdown,
            match_score=85.0,
            total_selected_duration_minutes=60,
        )

    # 5. Double-charging primary offering in selected_offerings_group_cost is rejected
    with pytest.raises(ValidationError):
        RecommendedVenue(
            venue=cafe,
            recommendation_mode="venue_with_offering",
            primary_offering=selected_item,
            mandatory_offerings=[],
            selected_offerings=[selected_item],
            cost_breakdown=CostBreakdown(
                entry_charge_applied_once=True,
                venue_entry_group_cost=Decimal("100.00"),
                venue_entry_per_person_cost=Decimal("50.00"),
                mandatory_offerings_group_cost=Decimal("0.00"),
                selected_offerings_group_cost=Decimal("1000.00"),
                total_group_cost=Decimal("1100.00"),
                total_per_person_cost=Decimal("550.00"),
                included_offering_ids=["OFF-SEL-001"],
            ),
            match_score=80.0,
            total_selected_duration_minutes=60,
        )


def test_cost_consistency_and_unknown_price_handling() -> None:
    """
    CostBreakdown totals must match summed mandatory/selected offerings when known,
    and unknown-price components must be marked explicitly rather than treated as 0.
    """
    cafe = _sample_cafe_venue()
    mandatory_item = RecommendedOffering(
        offering=_sample_offering("OFF-MAND-002", cafe.id, is_mandatory=True),
        calculated_group_cost=Decimal("500.00"),
        calculated_per_person_cost=Decimal("250.00"),
        units_required=1,
        match_score=85.0,
    )
    unknown_offering = _sample_offering("OFF-UNK-001", cafe.id).model_copy(
        update={
            "price_info": PriceInfo(
                pricing_unit=PricingUnit.UNKNOWN,
                amount=None,
                verification_status=VerificationStatus.UNKNOWN,
            )
        }
    )

    # Unknown offering cannot assign numeric 0 cost
    with pytest.raises(ValidationError):
        RecommendedOffering(
            offering=unknown_offering,
            calculated_group_cost=Decimal("0.00"),
            calculated_per_person_cost=Decimal("0.00"),
            match_score=50.0,
        )

    eval_unknown = RecommendedOffering(
        offering=unknown_offering,
        calculated_group_cost=None,
        calculated_per_person_cost=None,
        match_score=50.0,
    )

    # Valid unknown-price recommendation requires has_unknown_price_component=True
    rec_unknown = RecommendedVenue(
        venue=cafe,
        recommendation_mode="venue_with_offering",
        primary_offering=eval_unknown,
        mandatory_offerings=[mandatory_item],
        selected_offerings=[eval_unknown],
        cost_breakdown=CostBreakdown(
            entry_charge_applied_once=True,
            venue_entry_group_cost=Decimal("100.00"),
            venue_entry_per_person_cost=Decimal("50.00"),
            mandatory_offerings_group_cost=Decimal("500.00"),
            selected_offerings_group_cost=Decimal("0.00"),
            total_group_cost=Decimal("600.00"),
            total_per_person_cost=Decimal("300.00"),
            included_offering_ids=["OFF-MAND-002", "OFF-UNK-001"],
            has_unknown_price_component=True,
            pricing_notes=["OFF-UNK-001 price is unknown; excluded from exact sum."],
        ),
        match_score=50.0,
        total_selected_duration_minutes=60,
    )
    assert rec_unknown.cost_breakdown.has_unknown_price_component is True

    # Must reject if has_unknown_price_component=False when unknown price is present
    with pytest.raises(ValidationError):
        RecommendedVenue(
            venue=cafe,
            recommendation_mode="venue_with_offering",
            primary_offering=eval_unknown,
            mandatory_offerings=[mandatory_item],
            selected_offerings=[eval_unknown],
            cost_breakdown=rec_unknown.cost_breakdown.model_copy(
                update={"has_unknown_price_component": False}
            ),
            match_score=50.0,
            total_selected_duration_minutes=60,
        )

    # Must reject mandatory_offerings_group_cost mismatch when all mandatory prices are known
    with pytest.raises(ValidationError):
        RecommendedVenue(
            venue=cafe,
            recommendation_mode="venue_with_offering",
            primary_offering=mandatory_item,
            mandatory_offerings=[mandatory_item],
            selected_offerings=[],
            cost_breakdown=CostBreakdown(
                entry_charge_applied_once=True,
                venue_entry_group_cost=Decimal("100.00"),
                venue_entry_per_person_cost=Decimal("50.00"),
                mandatory_offerings_group_cost=Decimal("450.00"),
                selected_offerings_group_cost=Decimal("0.00"),
                total_group_cost=Decimal("550.00"),
                total_per_person_cost=Decimal("275.00"),
                included_offering_ids=["OFF-MAND-002"],
            ),
            match_score=85.0,
            total_selected_duration_minutes=60,
        )
