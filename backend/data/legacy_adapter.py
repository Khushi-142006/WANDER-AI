"""
Legacy adapter mapping the original nine Activity records into Venue + Offering models.

Preserves sample_activities.json untouched while projecting each Activity into
deterministic, Pydantic-validated Venue and optional Offering structures.

Documented unavoidable mapping decisions:
1. Legacy Activity.indoor is boolean (True/False); there is no 'mixed' option,
   so indoor=True maps to 'indoor' and indoor=False maps to 'outdoor'.
2. Legacy Activity has no structured facility fields (e.g., pet_friendly, wifi);
   all VenueFacilities default to FacilityStatus(available=None, verification_status='unknown').
3. Legacy Activity has no separate operational closure status; sample demo opening
   hours map to operational_status='open_normally' (sample_demo), while missing
   opening hours or 'unknown' availability map to operational_status='unknown'.
4. Free standalone attractions (ACT-ADV-001) and ticketed garden visits (ACT-ACT-003)
   map as standalone venue-only records (supports_standalone_visit=True) rather than
   fabricating redundant paid offerings; the remaining seven map to a Venue with one
   per-person Offering.
5. Deterministic IDs use 'VEN-LEGACY-<activity.id>' and 'OFF-LEGACY-<activity.id>'.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from data.loader import load_sample_activities
from data.venue_loader import VenueDataset, validate_venue_dataset
from models.schemas import (
    Activity,
    ActivityCategory,
    AvailabilityStatus,
    DiscoveryCategory,
    Offering,
    OfferingAvailabilityInfo,
    OfferingType,
    OpeningHoursInfo,
    OperationalStatusInfo,
    PlaceType,
    PriceInfo,
    PricingUnit,
    Venue,
    VenueFacilities,
    VerificationStatus,
)


@dataclass(frozen=True)
class _LegacyMappingSpec:
    place_type: PlaceType
    discovery_categories: list[DiscoveryCategory]
    standalone_only: bool
    offering_type: Optional[OfferingType] = None


_EXACT_ACTIVITY_MAPPINGS: dict[str, _LegacyMappingSpec] = {
    "ACT-ADV-001": _LegacyMappingSpec(
        place_type=PlaceType.VIEWPOINT,
        discovery_categories=[
            DiscoveryCategory.NATURE_AND_TOURIST,
            DiscoveryCategory.ADVENTURE_AND_FUN,
        ],
        standalone_only=True,
    ),
    "ACT-ADV-002": _LegacyMappingSpec(
        place_type=PlaceType.LAKEFRONT,
        discovery_categories=[DiscoveryCategory.ADVENTURE_AND_FUN],
        standalone_only=False,
        offering_type=OfferingType.KAYAKING,
    ),
    "ACT-ADV-003": _LegacyMappingSpec(
        place_type=PlaceType.CLIMBING_GYM,
        discovery_categories=[DiscoveryCategory.ADVENTURE_AND_FUN],
        standalone_only=False,
        offering_type=OfferingType.CLIMBING,
    ),
    "ACT-THM-001": _LegacyMappingSpec(
        place_type=PlaceType.HERITAGE_SITE,
        discovery_categories=[
            DiscoveryCategory.NATURE_AND_TOURIST,
            DiscoveryCategory.UNIQUE_EXPERIENCES,
        ],
        standalone_only=False,
        offering_type=OfferingType.GUIDED_TOUR,
    ),
    "ACT-THM-002": _LegacyMappingSpec(
        place_type=PlaceType.MULTI_EXPERIENCE_VENUE,
        discovery_categories=[
            DiscoveryCategory.FOOD_AND_CAFES,
            DiscoveryCategory.UNIQUE_EXPERIENCES,
        ],
        standalone_only=False,
        offering_type=OfferingType.FOOD,
    ),
    "ACT-THM-003": _LegacyMappingSpec(
        place_type=PlaceType.PLANETARIUM,
        discovery_categories=[DiscoveryCategory.UNIQUE_EXPERIENCES],
        standalone_only=False,
        offering_type=OfferingType.SHOW_EXHIBIT,
    ),
    "ACT-ACT-001": _LegacyMappingSpec(
        place_type=PlaceType.POTTERY_STUDIO,
        discovery_categories=[DiscoveryCategory.UNIQUE_EXPERIENCES],
        standalone_only=False,
        offering_type=OfferingType.WORKSHOP,
    ),
    "ACT-ACT-002": _LegacyMappingSpec(
        place_type=PlaceType.LAKEFRONT,
        discovery_categories=[
            DiscoveryCategory.ADVENTURE_AND_FUN,
            DiscoveryCategory.NATURE_AND_TOURIST,
        ],
        standalone_only=False,
        offering_type=OfferingType.CYCLING,
    ),
    "ACT-ACT-003": _LegacyMappingSpec(
        place_type=PlaceType.BOTANICAL_GARDEN,
        discovery_categories=[DiscoveryCategory.NATURE_AND_TOURIST],
        standalone_only=True,
    ),
}

_CATEGORY_FALLBACK_MAPPINGS: dict[ActivityCategory, _LegacyMappingSpec] = {
    ActivityCategory.ADVENTURE: _LegacyMappingSpec(
        place_type=PlaceType.ADVENTURE_PARK,
        discovery_categories=[DiscoveryCategory.ADVENTURE_AND_FUN],
        standalone_only=False,
        offering_type=OfferingType.ENTRY,
    ),
    ActivityCategory.THEMED: _LegacyMappingSpec(
        place_type=PlaceType.MULTI_EXPERIENCE_VENUE,
        discovery_categories=[DiscoveryCategory.UNIQUE_EXPERIENCES],
        standalone_only=False,
        offering_type=OfferingType.GUIDED_TOUR,
    ),
    ActivityCategory.ACTIVITY: _LegacyMappingSpec(
        place_type=PlaceType.MULTI_EXPERIENCE_VENUE,
        discovery_categories=[DiscoveryCategory.UNIQUE_EXPERIENCES],
        standalone_only=False,
        offering_type=OfferingType.WORKSHOP,
    ),
}


def _map_verification_status(activity: Activity) -> VerificationStatus:
    """Ensure sample legacy records remain marked sample_demo (never verified)."""
    return (
        VerificationStatus.SAMPLE_DEMO
        if activity.is_sample_data
        else VerificationStatus.UNVERIFIED
    )


def _map_price_info(
    cost: Optional[float],
    currency: str,
    verification: VerificationStatus,
) -> PriceInfo:
    """Convert numeric cost to PriceInfo without ever treating unknown/None as 0."""
    if cost is None:
        return PriceInfo(
            pricing_unit=PricingUnit.UNKNOWN,
            amount=None,
            currency=currency,
            verification_status=VerificationStatus.UNKNOWN,
        )

    decimal_amount = Decimal(str(cost)).quantize(Decimal("0.01"))
    if decimal_amount == Decimal("0.00"):
        return PriceInfo(
            pricing_unit=PricingUnit.FREE,
            amount=Decimal("0.00"),
            currency=currency,
            verification_status=verification,
        )

    return PriceInfo(
        pricing_unit=PricingUnit.PER_PERSON,
        amount=decimal_amount,
        currency=currency,
        verification_status=verification,
    )


def _map_opening_hours(
    opening_hours: Optional[str],
    verification: VerificationStatus,
) -> OpeningHoursInfo:
    """Preserve missing opening hours as unknown rather than inventing schedules."""
    if opening_hours is None or not opening_hours.strip():
        return OpeningHoursInfo(
            schedule_text=None,
            verification_status=VerificationStatus.UNKNOWN,
        )
    return OpeningHoursInfo(
        schedule_text=opening_hours.strip(),
        verification_status=verification,
    )


def _map_operational_status(
    activity: Activity,
    verification: VerificationStatus,
) -> OperationalStatusInfo:
    """Map legacy opening/availability clues honestly without claiming live verification."""
    if (
        activity.opening_hours is None
        or activity.availability_status == AvailabilityStatus.UNKNOWN
    ):
        return OperationalStatusInfo(
            status="unknown",
            verification_status=VerificationStatus.UNKNOWN,
            reason=None,
        )
    return OperationalStatusInfo(
        status="open_normally",
        verification_status=verification,
        reason=None,
    )


def _map_offering_availability(
    status: AvailabilityStatus,
    verification: VerificationStatus,
) -> OfferingAvailabilityInfo:
    """Map legacy AvailabilityStatus while never claiming confirmed live booking."""
    if status == AvailabilityStatus.SAMPLE_AVAILABLE:
        return OfferingAvailabilityInfo(
            status="sample_available",
            verification_status=VerificationStatus.SAMPLE_DEMO,
            booking_source=None,
        )
    if status == AvailabilityStatus.SAMPLE_LIMITED:
        return OfferingAvailabilityInfo(
            status="sample_limited",
            verification_status=VerificationStatus.SAMPLE_DEMO,
            booking_source=None,
        )
    return OfferingAvailabilityInfo(
        status="unknown",
        verification_status=VerificationStatus.UNKNOWN,
        booking_source=None,
    )


def adapt_legacy_activity(activity: Activity) -> tuple[Venue, Optional[Offering]]:
    """Map a single legacy Activity record into a Venue and optional Offering."""
    spec = _EXACT_ACTIVITY_MAPPINGS.get(activity.id) or _CATEGORY_FALLBACK_MAPPINGS[
        activity.category
    ]
    verification = _map_verification_status(activity)
    venue_id = f"VEN-LEGACY-{activity.id}"
    indoor_outdoor = "indoor" if activity.indoor else "outdoor"
    opening_hours_info = _map_opening_hours(activity.opening_hours, verification)
    operational_info = _map_operational_status(activity, verification)

    if spec.standalone_only:
        venue = Venue(
            id=venue_id,
            name=activity.name,
            place_type=spec.place_type,
            discovery_categories=list(spec.discovery_categories),
            description=activity.description,
            location=activity.location,
            coordinates=activity.coordinates,
            indoor_outdoor=indoor_outdoor,
            weather_suitability=list(activity.weather_suitability),
            opening_hours=opening_hours_info,
            operational_status=operational_info,
            entry_charge=_map_price_info(
                activity.estimated_cost, activity.currency, verification
            ),
            facilities=VenueFacilities(),
            supports_standalone_visit=True,
            estimated_visit_duration_minutes=activity.estimated_duration_minutes,
            min_group_size=activity.min_group_size,
            max_group_size=activity.max_group_size,
            interest_tags=list(activity.interest_tags),
            is_sample_data=activity.is_sample_data,
            verification_status=verification,
            data_source=activity.data_source,
        )
        return venue, None

    venue = Venue(
        id=venue_id,
        name=activity.name,
        place_type=spec.place_type,
        discovery_categories=list(spec.discovery_categories),
        description=activity.description,
        location=activity.location,
        coordinates=activity.coordinates,
        indoor_outdoor=indoor_outdoor,
        weather_suitability=list(activity.weather_suitability),
        opening_hours=opening_hours_info,
        operational_status=operational_info,
        entry_charge=PriceInfo(
            pricing_unit=PricingUnit.FREE,
            amount=Decimal("0.00"),
            currency=activity.currency,
            verification_status=verification,
            price_note="No separate venue entry charge; cost belongs to the offering.",
        ),
        facilities=VenueFacilities(),
        supports_standalone_visit=False,
        estimated_visit_duration_minutes=None,
        min_group_size=activity.min_group_size,
        max_group_size=activity.max_group_size,
        interest_tags=list(activity.interest_tags),
        is_sample_data=activity.is_sample_data,
        verification_status=verification,
        data_source=activity.data_source,
    )

    offering = Offering(
        id=f"OFF-LEGACY-{activity.id}",
        venue_id=venue_id,
        name=activity.name,
        offering_type=spec.offering_type or OfferingType.ENTRY,
        discovery_categories=list(spec.discovery_categories),
        description=activity.description,
        interest_tags=list(activity.interest_tags),
        price_info=_map_price_info(
            activity.estimated_cost, activity.currency, verification
        ),
        estimated_duration_minutes=activity.estimated_duration_minutes,
        min_group_size=activity.min_group_size,
        max_group_size=activity.max_group_size,
        is_mandatory=False,
        availability=_map_offering_availability(
            activity.availability_status, verification
        ),
        is_sample_data=activity.is_sample_data,
        verification_status=verification,
        data_source=activity.data_source,
    )
    return venue, offering


def adapt_legacy_activities(
    activities: Optional[list[Activity]] = None,
) -> VenueDataset:
    """Convert all legacy Activity records into a validated VenueDataset."""
    source_activities = (
        activities if activities is not None else load_sample_activities()
    )
    venues: list[Venue] = []
    offerings: list[Offering] = []

    for activity in source_activities:
        venue, offering = adapt_legacy_activity(activity)
        venues.append(venue)
        if offering is not None:
            offerings.append(offering)

    return validate_venue_dataset(venues=venues, offerings=offerings)
