"""Stage 8B tests for Venue + Offering dataset, loader, and legacy adapter."""

from decimal import Decimal
import json
from pathlib import Path

import pytest

from data.legacy_adapter import (
    _map_price_info,
    adapt_legacy_activities,
    adapt_legacy_activity,
)
from data.loader import load_sample_activities
from data.venue_loader import (
    load_sample_venues_and_offerings,
    validate_venue_dataset,
)
from models.schemas import (
    AvailabilityStatus,
    DiscoveryCategory,
    PricingUnit,
    VerificationStatus,
)


def test_load_sample_venues_and_offerings_succeeds() -> None:
    """sample_venues_offerings.json should load cleanly and pass all Pydantic validations."""
    dataset = load_sample_venues_and_offerings()

    assert len(dataset.venues) == 6
    assert len(dataset.offerings) == 7

    venue_ids = [v.id for v in dataset.venues]
    offering_ids = [o.id for o in dataset.offerings]
    assert len(set(venue_ids)) == len(venue_ids)
    assert len(set(offering_ids)) == len(offering_ids)

    # Every offering references an existing venue
    venue_id_set = set(venue_ids)
    assert all(o.venue_id in venue_id_set for o in dataset.offerings)

    # Non-standalone venues must have at least one offering
    for venue in dataset.venues:
        if not venue.supports_standalone_visit:
            assert len(dataset.offerings_by_venue[venue.id]) >= 1

    # Multi-category & multi-offering cafe check
    cafe = next(v for v in dataset.venues if v.id == "VEN-SAMPLE-CAFE-001")
    assert set(cafe.discovery_categories) == {
        DiscoveryCategory.FOOD_AND_CAFES,
        DiscoveryCategory.UNIQUE_EXPERIENCES,
    }
    assert len(dataset.offerings_by_venue[cafe.id]) == 2

    # Venue-only waterfall check (no fabricated offering)
    waterfall = next(v for v in dataset.venues if v.id == "VEN-SAMPLE-WF-001")
    assert waterfall.supports_standalone_visit is True
    assert waterfall.entry_charge.pricing_unit == PricingUnit.FREE
    assert waterfall.entry_charge.amount == Decimal("0.00")
    assert dataset.offerings_by_venue[waterfall.id] == []


def test_sample_venues_preserve_unknown_and_never_claim_verified() -> None:
    """Unknown prices remain None and sample records never claim verified/live data."""
    dataset = load_sample_venues_and_offerings()

    fort = next(v for v in dataset.venues if v.id == "VEN-SAMPLE-HER-001")
    assert fort.entry_charge.pricing_unit == PricingUnit.UNKNOWN
    assert fort.entry_charge.amount is None
    assert fort.entry_charge.verification_status == VerificationStatus.UNKNOWN
    assert fort.opening_hours.verification_status == VerificationStatus.UNKNOWN
    assert fort.facilities.pet_friendly.available is None

    for venue in dataset.venues:
        assert venue.is_sample_data is True
        assert venue.coordinates is None
        assert venue.verification_status == VerificationStatus.SAMPLE_DEMO
        assert venue.opening_hours.verification_status != VerificationStatus.VERIFIED
        assert venue.operational_status.verification_status != VerificationStatus.VERIFIED
        assert venue.entry_charge.verification_status != VerificationStatus.VERIFIED

    for offering in dataset.offerings:
        assert offering.is_sample_data is True
        assert offering.verification_status == VerificationStatus.SAMPLE_DEMO
        assert offering.price_info.verification_status != VerificationStatus.VERIFIED
        assert offering.availability.verification_status != VerificationStatus.VERIFIED
        assert offering.availability.status != "confirmed_available"


def test_original_nine_sample_activities_remain_unchanged() -> None:
    """Existing sample_activities.json must remain untouched with all 9 original records."""
    activities = load_sample_activities()
    assert len(activities) == 9
    assert [a.id for a in activities] == [
        "ACT-ADV-001",
        "ACT-ADV-002",
        "ACT-ADV-003",
        "ACT-THM-001",
        "ACT-THM-002",
        "ACT-THM-003",
        "ACT-ACT-001",
        "ACT-ACT-002",
        "ACT-ACT-003",
    ]
    assert all(a.is_sample_data is True for a in activities)
    assert all(a.data_source == "sample_demo_data" for a in activities)


def test_legacy_adapter_preserves_all_nine_records() -> None:
    """Legacy adapter must deterministically map all 9 Activity records without data loss."""
    activities = load_sample_activities()
    adapted = adapt_legacy_activities(activities)

    assert len(adapted.venues) == 9
    assert len(adapted.offerings) == 7

    standalone_venues = [v for v in adapted.venues if v.supports_standalone_visit]
    assert {v.id for v in standalone_venues} == {
        "VEN-LEGACY-ACT-ADV-001",
        "VEN-LEGACY-ACT-ACT-003",
    }

    venues_by_id = {v.id: v for v in adapted.venues}
    offerings_by_id = {o.id: o for o in adapted.offerings}

    expected_categories_by_id = {
        "ACT-ADV-001": [
            DiscoveryCategory.NATURE_AND_TOURIST,
            DiscoveryCategory.ADVENTURE_AND_FUN,
        ],
        "ACT-ADV-002": [DiscoveryCategory.ADVENTURE_AND_FUN],
        "ACT-ADV-003": [DiscoveryCategory.ADVENTURE_AND_FUN],
        "ACT-THM-001": [
            DiscoveryCategory.NATURE_AND_TOURIST,
            DiscoveryCategory.UNIQUE_EXPERIENCES,
        ],
        "ACT-THM-002": [
            DiscoveryCategory.FOOD_AND_CAFES,
            DiscoveryCategory.UNIQUE_EXPERIENCES,
        ],
        "ACT-THM-003": [DiscoveryCategory.UNIQUE_EXPERIENCES],
        "ACT-ACT-001": [DiscoveryCategory.UNIQUE_EXPERIENCES],
        "ACT-ACT-002": [
            DiscoveryCategory.ADVENTURE_AND_FUN,
            DiscoveryCategory.NATURE_AND_TOURIST,
        ],
        "ACT-ACT-003": [DiscoveryCategory.NATURE_AND_TOURIST],
    }

    for activity in activities:
        venue_id = f"VEN-LEGACY-{activity.id}"
        assert venue_id in venues_by_id
        venue = venues_by_id[venue_id]

        assert venue.name == activity.name
        assert venue.description == activity.description
        assert venue.location == activity.location
        assert venue.discovery_categories == expected_categories_by_id[activity.id]
        assert venue.min_group_size == activity.min_group_size
        assert venue.max_group_size == activity.max_group_size
        assert venue.interest_tags == activity.interest_tags
        assert venue.weather_suitability == activity.weather_suitability
        assert venue.indoor_outdoor == ("indoor" if activity.indoor else "outdoor")
        assert venue.is_sample_data is True
        assert venue.verification_status == VerificationStatus.SAMPLE_DEMO
        assert venue.data_source == "sample_demo_data"

        if activity.opening_hours is None:
            assert venue.opening_hours.schedule_text is None
            assert venue.opening_hours.verification_status == VerificationStatus.UNKNOWN
        else:
            assert venue.opening_hours.schedule_text == activity.opening_hours
            assert venue.opening_hours.verification_status == VerificationStatus.SAMPLE_DEMO

        if (
            activity.opening_hours is None
            or activity.availability_status == AvailabilityStatus.UNKNOWN
        ):
            assert venue.operational_status.status == "unknown"
            assert venue.operational_status.verification_status == VerificationStatus.UNKNOWN
        else:
            assert venue.operational_status.status == "open_normally"
            assert venue.operational_status.verification_status == VerificationStatus.SAMPLE_DEMO

        if venue.supports_standalone_visit:
            assert venue.estimated_visit_duration_minutes == activity.estimated_duration_minutes
            if activity.estimated_cost == 0:
                assert venue.entry_charge.pricing_unit == PricingUnit.FREE
                assert venue.entry_charge.amount == Decimal("0.00")
            else:
                assert venue.entry_charge.pricing_unit == PricingUnit.PER_PERSON
                assert venue.entry_charge.amount == Decimal("100.00")
        else:
            off_id = f"OFF-LEGACY-{activity.id}"
            assert off_id in offerings_by_id
            offering = offerings_by_id[off_id]
            assert offering.venue_id == venue_id
            assert offering.discovery_categories == expected_categories_by_id[activity.id]
            assert offering.estimated_duration_minutes == activity.estimated_duration_minutes
            assert offering.price_info.pricing_unit == PricingUnit.PER_PERSON
            assert offering.price_info.amount == Decimal(str(activity.estimated_cost)).quantize(
                Decimal("0.01")
            )
            assert offering.price_info.currency == activity.currency
            assert offering.availability.status != "confirmed_available"
            assert offering.availability.verification_status != VerificationStatus.VERIFIED

            if activity.availability_status == AvailabilityStatus.SAMPLE_AVAILABLE:
                assert offering.availability.status == "sample_available"
                assert offering.availability.verification_status == VerificationStatus.SAMPLE_DEMO
            elif activity.availability_status == AvailabilityStatus.SAMPLE_LIMITED:
                assert offering.availability.status == "sample_limited"
                assert offering.availability.verification_status == VerificationStatus.SAMPLE_DEMO
            else:
                assert offering.availability.status == "unknown"
                assert offering.availability.verification_status == VerificationStatus.UNKNOWN

    # Deterministic repeat mapping produces identical outputs
    v1, o1 = adapt_legacy_activity(activities[0])
    v2, o2 = adapt_legacy_activity(activities[0])
    assert v1 == v2 and o1 == o2


def test_legacy_price_helper_never_turns_none_into_zero() -> None:
    """Missing/None cost must map to PricingUnit.UNKNOWN with amount=None."""
    price = _map_price_info(None, "INR", VerificationStatus.SAMPLE_DEMO)
    assert price.pricing_unit == PricingUnit.UNKNOWN
    assert price.amount is None
    assert price.verification_status == VerificationStatus.UNKNOWN


def test_loader_rejects_duplicate_ids_bad_references_and_missing_offerings(
    tmp_path: Path,
) -> None:
    """Dataset integrity validator must reject duplicate IDs, dangling refs, and empty non-standalone venues."""
    dataset = load_sample_venues_and_offerings()

    # Duplicate venue ID
    with pytest.raises(ValueError, match="Duplicate venue ID"):
        validate_venue_dataset(
            venues=[dataset.venues[0], dataset.venues[0]],
            offerings=dataset.offerings,
        )

    # Duplicate offering ID
    with pytest.raises(ValueError, match="Duplicate offering ID"):
        validate_venue_dataset(
            venues=dataset.venues,
            offerings=[dataset.offerings[0], dataset.offerings[0]],
        )

    # Nonexistent venue_id reference
    dangling_offering = dataset.offerings[0].model_copy(
        update={"id": "OFF-DANGLING", "venue_id": "VEN-DOES-NOT-EXIST"}
    )
    with pytest.raises(ValueError, match="nonexistent venue_id"):
        validate_venue_dataset(
            venues=dataset.venues,
            offerings=dataset.offerings + [dangling_offering],
        )

    # Non-standalone venue without offerings
    non_standalone = next(v for v in dataset.venues if not v.supports_standalone_visit)
    remaining_offerings = [
        o for o in dataset.offerings if o.venue_id != non_standalone.id
    ]
    with pytest.raises(ValueError, match="must have at least one linked offering"):
        validate_venue_dataset(venues=dataset.venues, offerings=remaining_offerings)

    # JSON loader raises FileNotFoundError on missing path
    with pytest.raises(FileNotFoundError):
        load_sample_venues_and_offerings(tmp_path / "missing.json")

    # JSON file with bad venue reference fails via load_sample_venues_and_offerings
    bad_json_path = tmp_path / "bad_dataset.json"
    bad_payload = {
        "venues": [dataset.venues[0].model_dump(mode="json")],
        "offerings": [dangling_offering.model_dump(mode="json")],
    }
    bad_json_path.write_text(json.dumps(bad_payload), encoding="utf-8")
    with pytest.raises(ValueError, match="nonexistent venue_id"):
        load_sample_venues_and_offerings(bad_json_path)
