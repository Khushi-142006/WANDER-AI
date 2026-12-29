"""Stage 9B automated tests for provenance schemas, verification honesty, and real-world dataset loading."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError

from data import (
    DEFAULT_BELAGAVI_DATASET_PATH,
    VenueDataset,
    adapt_legacy_activities,
    load_merged_venue_dataset,
    load_real_world_venues_and_offerings,
    load_sample_activities,
    load_sample_venues_and_offerings,
    merge_venue_datasets,
    validate_real_world_venue_dataset,
    validate_venue_dataset,
)
from main import app
from models.schemas import (
    Coordinates,
    DiscoveryCategory,
    FacilityStatus,
    LocationDetails,
    Offering,
    OfferingAvailabilityInfo,
    OfferingType,
    OpeningHoursInfo,
    OperationalStatusInfo,
    PlaceType,
    PriceInfo,
    PricingUnit,
    SourceReference,
    SourceType,
    Venue,
    VenueFacilities,
    VenueRecommendationRequest,
    VerificationStatus,
    WeatherCondition,
    WeatherContext,
)
from services.venue_recommendation_service import (
    VenueRecommendationService,
    load_combined_sample_venue_dataset,
)


def _utc_now() -> datetime:
    return datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def _ist_timestamp() -> datetime:
    return datetime(2026, 12, 9, 17, 30, tzinfo=timezone(timedelta(hours=5, minutes=30)))


def _make_source(
    name: str = "Official District Tourism Directory",
    source_type: SourceType = SourceType.GOVERNMENT_TOURISM,
    url: str | None = "https://example.org/tourism/venue",
    verified_at: datetime | None = None,
) -> SourceReference:
    return SourceReference(
        source_name=name,
        source_type=source_type,
        source_url=url,
        last_verified_at=verified_at or _utc_now(),
    )


_UNSET: object = object()


def _make_real_venue(
    venue_id: str = "VEN-BGM-TEST-001",
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED,
    sources: list[SourceReference] | None = None,
    last_verified_at: datetime | None = None,
    supports_standalone_visit: bool = True,
    estimated_visit_duration_minutes: int | None = 60,
    entry_charge: PriceInfo | None = None,
    opening_hours: OpeningHoursInfo | None = None,
    operational_status: OperationalStatusInfo | None = None,
    coordinates: Coordinates | None = None,
    facilities: VenueFacilities | None = None,
    weather_suitability: object = _UNSET,
    data_source: str = "belagavi_manual_curation",
) -> Venue:
    resolved_weather = (
        [WeatherCondition.SUNNY, WeatherCondition.CLOUDY]
        if weather_suitability is _UNSET
        else weather_suitability
    )
    return Venue(
        id=venue_id,
        name="Test Belagavi Heritage Site",
        place_type=PlaceType.HERITAGE_SITE,
        discovery_categories=[DiscoveryCategory.NATURE_AND_TOURIST],
        description="A test real-world venue structure without claiming factual real-world data.",
        location="Belagavi District",
        location_details=LocationDetails(
            address="Test Road",
            locality="Tilakwadi",
            taluk="Belagavi",
            district="Belagavi",
            state="Karnataka",
            pincode="590006",
        ),
        coordinates=coordinates
        or Coordinates(latitude=15.8497, longitude=74.4977, is_verified=False),
        indoor_outdoor="outdoor",
        weather_suitability=resolved_weather,  # type: ignore[arg-type]
        opening_hours=opening_hours or OpeningHoursInfo(),
        operational_status=operational_status or OperationalStatusInfo(),
        entry_charge=entry_charge
        or PriceInfo(
            pricing_unit=PricingUnit.UNKNOWN,
            amount=None,
            verification_status=VerificationStatus.UNKNOWN,
        ),
        facilities=facilities or VenueFacilities(),
        supports_standalone_visit=supports_standalone_visit,
        estimated_visit_duration_minutes=estimated_visit_duration_minutes,
        min_group_size=1,
        max_group_size=10,
        interest_tags=["heritage", "history"],
        is_sample_data=False,
        verification_status=verification_status,
        data_source=data_source,
        sources=sources if sources is not None else [],
        last_verified_at=last_verified_at,
    )


def _make_real_offering(
    offering_id: str = "OFF-BGM-TEST-001",
    venue_id: str = "VEN-BGM-TEST-001",
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED,
    sources: list[SourceReference] | None = None,
    last_verified_at: datetime | None = None,
    price_info: PriceInfo | None = None,
    availability: OfferingAvailabilityInfo | None = None,
    data_source: str = "belagavi_manual_curation",
) -> Offering:
    return Offering(
        id=offering_id,
        venue_id=venue_id,
        name="Guided Heritage Walk",
        offering_type=OfferingType.GUIDED_TOUR,
        discovery_categories=[DiscoveryCategory.UNIQUE_EXPERIENCES],
        description="Structured real-world offering schema test record.",
        interest_tags=["heritage", "walking"],
        price_info=price_info
        or PriceInfo(
            pricing_unit=PricingUnit.UNKNOWN,
            amount=None,
            verification_status=VerificationStatus.UNKNOWN,
        ),
        estimated_duration_minutes=60,
        min_group_size=1,
        max_group_size=8,
        is_mandatory=False,
        availability=availability or OfferingAvailabilityInfo(),
        is_sample_data=False,
        verification_status=verification_status,
        data_source=data_source,
        sources=sources if sources is not None else [],
        last_verified_at=last_verified_at,
    )


def test_source_reference_url_name_and_timezone_validation() -> None:
    """Validate HTTP/HTTPS URLs, blank source names, multiple sources, and timezone-aware timestamps."""
    src_https = _make_source(url="https://example.org/places/1", verified_at=_utc_now())
    src_http = _make_source(
        name="Local Field Check",
        source_type=SourceType.FIELD_SURVEY,
        url="http://example.org/notes",
        verified_at=_ist_timestamp(),
    )
    src_no_url = SourceReference(
        source_name="Phone Enquiry with Manager",
        source_type=SourceType.DIRECT_VENUE_CONTACT,
        last_verified_at="2026-12-09T10:15:00Z",
    )

    assert src_https.source_url == "https://example.org/places/1"
    assert src_http.last_verified_at is not None and src_http.last_verified_at.tzinfo is not None
    assert src_no_url.source_url is None

    for bad_url in ("ftp://example.org/file", "javascript:alert(1)", "not-a-url", "https://"):
        with pytest.raises(ValidationError):
            SourceReference(
                source_name="Bad URL Source",
                source_type=SourceType.OFFICIAL_WEBSITE,
                source_url=bad_url,
            )

    for blank_name in ("", "   "):
        with pytest.raises(ValidationError):
            SourceReference(
                source_name=blank_name,
                source_type=SourceType.OFFICIAL_WEBSITE,
            )

    naive_dt = datetime(2026, 12, 9, 10, 0)
    with pytest.raises(ValidationError, match="timezone-aware"):
        SourceReference(
            source_name="Naive Timestamp Source",
            source_type=SourceType.OFFICIAL_WEBSITE,
            last_verified_at=naive_dt,
        )

    with pytest.raises(ValidationError, match="timezone-aware"):
        _make_real_venue(
            verification_status=VerificationStatus.UNVERIFIED,
            last_verified_at=naive_dt,
        )

    with pytest.raises(ValidationError, match="timezone-aware"):
        PriceInfo(
            pricing_unit=PricingUnit.UNKNOWN,
            last_verified_at=naive_dt,
        )

    for model_cls, kwargs in (
        (Coordinates, {"latitude": 15.85, "longitude": 74.50, "last_verified_at": naive_dt}),
        (FacilityStatus, {"last_verified_at": naive_dt}),
        (OperationalStatusInfo, {"last_verified_at": naive_dt}),
        (OfferingAvailabilityInfo, {"last_verified_at": naive_dt}),
    ):
        with pytest.raises(ValidationError, match="timezone-aware"):
            model_cls(**kwargs)


def test_verification_honesty_rules_for_sample_and_real_world_records() -> None:
    """Ensure sample/real flags, sources, and timestamps cannot misrepresent verification."""
    # 1. Sample record claiming VERIFIED is rejected
    with pytest.raises(ValidationError, match="Sample venue"):
        Venue(
            id="VEN-SAMPLE-BAD-001",
            name="Bad Sample Venue",
            place_type=PlaceType.BOTANICAL_GARDEN,
            discovery_categories=[DiscoveryCategory.NATURE_AND_TOURIST],
            description="Sample venue claiming verified status must fail.",
            location="Sample City",
            indoor_outdoor="outdoor",
            weather_suitability=[WeatherCondition.SUNNY],
            entry_charge=PriceInfo(
                pricing_unit=PricingUnit.FREE,
                amount=Decimal("0"),
                verification_status=VerificationStatus.SAMPLE_DEMO,
            ),
            supports_standalone_visit=True,
            estimated_visit_duration_minutes=45,
            is_sample_data=True,
            verification_status=VerificationStatus.VERIFIED,
            sources=[_make_source()],
            last_verified_at=_utc_now(),
        )

    # 2. Real-world record claiming SAMPLE_DEMO is rejected
    with pytest.raises(ValidationError, match="sample_demo"):
        _make_real_venue(verification_status=VerificationStatus.SAMPLE_DEMO)

    with pytest.raises(ValidationError, match="sample_demo"):
        _make_real_offering(verification_status=VerificationStatus.SAMPLE_DEMO)

    # 3. Real-world record using sample_demo_data source string is rejected
    with pytest.raises(ValidationError, match="sample_demo_data"):
        _make_real_venue(
            verification_status=VerificationStatus.UNVERIFIED,
            data_source="sample_demo_data",
        )

    with pytest.raises(ValidationError, match="sample_demo_data"):
        _make_real_offering(
            verification_status=VerificationStatus.UNVERIFIED,
            data_source="sample_demo_data",
        )

    # 4. VERIFIED real-world record without sources is rejected
    with pytest.raises(ValidationError, match="SourceReference"):
        _make_real_venue(
            verification_status=VerificationStatus.VERIFIED,
            sources=[],
            last_verified_at=_utc_now(),
        )

    with pytest.raises(ValidationError, match="SourceReference"):
        _make_real_offering(
            verification_status=VerificationStatus.VERIFIED,
            sources=[],
            last_verified_at=_utc_now(),
        )

    # 5. VERIFIED real-world record without last_verified_at is rejected
    with pytest.raises(ValidationError, match="last_verified_at"):
        _make_real_venue(
            verification_status=VerificationStatus.VERIFIED,
            sources=[_make_source()],
            last_verified_at=None,
        )

    with pytest.raises(ValidationError, match="last_verified_at"):
        _make_real_offering(
            verification_status=VerificationStatus.VERIFIED,
            sources=[_make_source()],
            last_verified_at=None,
        )

    # 6. UNVERIFIED and UNKNOWN real-world records without sources/timestamps are allowed
    unverified = _make_real_venue(verification_status=VerificationStatus.UNVERIFIED)
    unknown = _make_real_venue(verification_status=VerificationStatus.UNKNOWN)
    assert unverified.sources == []
    assert unknown.last_verified_at is None
    assert unverified.location_details is not None
    assert unverified.location_details.district == "Belagavi"

    # 7. VERIFIED real-world record with multiple sources and timezone-aware timestamp passes
    verified_venue = _make_real_venue(
        verification_status=VerificationStatus.VERIFIED,
        sources=[
            _make_source(name="Source A"),
            _make_source(name="Source B", source_type=SourceType.OFFICIAL_WEBSITE),
        ],
        last_verified_at=_utc_now(),
    )
    assert len(verified_venue.sources) == 2
    assert verified_venue.last_verified_at == _utc_now()


def test_independent_field_level_provenance_does_not_auto_verify_siblings() -> None:
    """Verify parent or sibling fact verification never auto-verifies unknown prices or offerings."""
    hours_source = _make_source(name="Tourism Board Schedule Page", verified_at=_utc_now())
    venue_source = _make_source(name="District Registry", verified_at=_utc_now())

    venue = _make_real_venue(
        verification_status=VerificationStatus.VERIFIED,
        sources=[venue_source],
        last_verified_at=_utc_now(),
        opening_hours=OpeningHoursInfo(
            schedule_text="09:00 AM - 05:30 PM",
            verification_status=VerificationStatus.VERIFIED,
            sources=[hours_source],
            last_verified_at=_utc_now(),
        ),
        entry_charge=PriceInfo(
            pricing_unit=PricingUnit.UNKNOWN,
            amount=None,
            verification_status=VerificationStatus.UNKNOWN,
        ),
    )

    offering = _make_real_offering(
        venue_id=venue.id,
        verification_status=VerificationStatus.UNVERIFIED,
        price_info=PriceInfo(
            pricing_unit=PricingUnit.UNKNOWN,
            amount=None,
            verification_status=VerificationStatus.UNKNOWN,
        ),
    )

    assert venue.verification_status == VerificationStatus.VERIFIED
    assert venue.opening_hours.verification_status == VerificationStatus.VERIFIED
    assert len(venue.opening_hours.sources) == 1
    # Unknown entry price stays UNKNOWN and None, never promoted to VERIFIED or FREE (0)
    assert venue.entry_charge.pricing_unit == PricingUnit.UNKNOWN
    assert venue.entry_charge.amount is None
    assert venue.entry_charge.verification_status == VerificationStatus.UNKNOWN
    # Facilities remain tri-state unknown despite Venue-level sources
    assert venue.facilities.pet_friendly.available is None
    assert venue.facilities.pet_friendly.verification_status == VerificationStatus.UNKNOWN
    # Linked offering remains independently unverified/unknown
    assert offering.verification_status == VerificationStatus.UNVERIFIED
    assert offering.price_info.pricing_unit == PricingUnit.UNKNOWN
    assert offering.price_info.amount is None
    assert offering.availability.status == "unknown"


def test_real_world_belagavi_dataset_loads_empty_and_rejects_invalid_cases(tmp_path: Path) -> None:
    """Verify empty real-world datasets load cleanly and real-world loader enforces strict checks."""
    empty_file = tmp_path / "empty_belagavi.json"
    empty_file.write_text(
        json.dumps(
            {
                "dataset_info": {"is_sample_data": False, "dataset_scope": "belagavi_district"},
                "venues": [],
                "offerings": [],
            }
        ),
        encoding="utf-8",
    )
    empty_dataset = load_real_world_venues_and_offerings(empty_file)
    assert len(empty_dataset.venues) == 0
    assert len(empty_dataset.offerings) == 0

    real_venue = _make_real_venue(venue_id="VEN-BGM-001", supports_standalone_visit=False, estimated_visit_duration_minutes=None)
    real_offering = _make_real_offering(offering_id="OFF-BGM-001", venue_id="VEN-BGM-001")
    valid_ds = validate_real_world_venue_dataset([real_venue], [real_offering])
    assert len(valid_ds.venues) == 1
    assert len(valid_ds.offerings) == 1

    # Sample record rejected by real-world validator
    sample_venue = load_sample_venues_and_offerings().venues[0]
    with pytest.raises(ValueError, match="cannot contain sample venue"):
        validate_real_world_venue_dataset([sample_venue], [])

    # dataset_info marking sample data rejected
    bad_meta_file = tmp_path / "bad_meta.json"
    bad_meta_file.write_text(
        json.dumps(
            {
                "dataset_info": {"is_sample_data": True},
                "venues": [],
                "offerings": [],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="is_sample_data=True"):
        load_real_world_venues_and_offerings(bad_meta_file)

    # Duplicate venue ID rejected
    with pytest.raises(ValueError, match="Duplicate venue ID"):
        validate_real_world_venue_dataset([real_venue, real_venue], [real_offering])

    # Duplicate offering ID rejected
    with pytest.raises(ValueError, match="Duplicate offering ID"):
        validate_real_world_venue_dataset([real_venue], [real_offering, real_offering])

    # Dangling offering venue_id rejected
    dangling_offering = _make_real_offering(offering_id="OFF-BGM-ORPHAN", venue_id="VEN-DOES-NOT-EXIST")
    with pytest.raises(ValueError, match="nonexistent venue_id"):
        validate_real_world_venue_dataset([real_venue], [real_offering, dangling_offering])

    # Non-standalone venue without offerings rejected
    with pytest.raises(ValueError, match="Non-standalone venue"):
        validate_real_world_venue_dataset([real_venue], [])

    # Mixed sample venue + real-world offering rejected
    sample_parent = load_sample_venues_and_offerings().venues[0]
    mismatched_offering = _make_real_offering(offering_id="OFF-MIXED", venue_id=sample_parent.id)
    with pytest.raises(ValueError, match="cannot link to"):
        validate_venue_dataset([sample_parent], [mismatched_offering])

    # Duplicate IDs across merged datasets rejected
    sample_ds = load_sample_venues_and_offerings()
    with pytest.raises(ValueError, match="Duplicate venue ID"):
        merge_venue_datasets(sample_ds, sample_ds)


def test_valid_real_world_file_loads_and_sample_recommendations_stay_isolated(tmp_path: Path) -> None:
    """Confirm real-world JSON round-trips cleanly and default recommendation engine stays sample-only."""
    real_venue = _make_real_venue(
        venue_id="VEN-BGM-ROUNDTRIP-001",
        verification_status=VerificationStatus.VERIFIED,
        sources=[_make_source()],
        last_verified_at=_utc_now(),
        supports_standalone_visit=True,
        estimated_visit_duration_minutes=90,
        coordinates=Coordinates(
            latitude=15.85,
            longitude=74.50,
            is_verified=True,
            sources=[_make_source(name="Verified Map Pin")],
            last_verified_at=_utc_now(),
        ),
        operational_status=OperationalStatusInfo(
            status="open_normally",
            verification_status=VerificationStatus.VERIFIED,
            sources=[_make_source()],
            last_verified_at=_utc_now(),
        ),
    )
    real_offering = _make_real_offering(
        offering_id="OFF-BGM-ROUNDTRIP-001",
        venue_id=real_venue.id,
        verification_status=VerificationStatus.UNVERIFIED,
        availability=OfferingAvailabilityInfo(),
    )

    real_file = tmp_path / "belagavi_valid.json"
    real_file.write_text(
        json.dumps(
            {
                "dataset_info": {"is_sample_data": False, "dataset_scope": "belagavi_district"},
                "venues": [real_venue.model_dump(mode="json")],
                "offerings": [real_offering.model_dump(mode="json")],
            }
        ),
        encoding="utf-8",
    )

    loaded_real = load_real_world_venues_and_offerings(real_file)
    assert len(loaded_real.venues) == 1
    assert len(loaded_real.offerings) == 1
    assert loaded_real.venues[0].is_sample_data is False

    # Merging with existing sample + legacy datasets yields 16 venues and 15 offerings cleanly
    merged = load_merged_venue_dataset(real_world_path=real_file)
    assert len(merged.venues) == 16
    assert len(merged.offerings) == 15

    # Colliding ID across sample and real-world JSON datasets is rejected by load_merged_venue_dataset
    sample_id = load_sample_venues_and_offerings().venues[0].id
    colliding_venue = _make_real_venue(
        venue_id=sample_id,
        supports_standalone_visit=True,
        estimated_visit_duration_minutes=45,
    )
    colliding_file = tmp_path / "colliding_real.json"
    colliding_file.write_text(
        json.dumps(
            {
                "dataset_info": {"is_sample_data": False},
                "venues": [colliding_venue.model_dump(mode="json")],
                "offerings": [],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Duplicate venue ID"):
        load_merged_venue_dataset(real_world_path=colliding_file)

    # Default sample-only loaders and recommendation engine remain unchanged (15 venues, 14 offerings)
    combined_sample = load_combined_sample_venue_dataset()
    assert len(combined_sample.venues) == 15
    assert len(combined_sample.offerings) == 14
    assert len(load_sample_activities()) == 9
    assert len(adapt_legacy_activities().venues) == 9

    client = TestClient(app)
    resp = client.post(
        "/venue-recommendations",
        json={
            "location": "Sample City",
            "available_time_minutes": 180,
            "budget": "1000",
            "group_size": 2,
            "surprise_me": True,
        },
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["contains_sample_data"] is True
    assert all(rec["venue"]["id"] != real_venue.id for rec in payload["recommendations"])


def test_real_world_coordinate_provenance_rules() -> None:
    """Verified real-world venue coordinates require own provenance without affecting request origins."""
    # Rejected: verified coordinates without sources or timestamp (even with VERIFIED parent venue)
    with pytest.raises(ValidationError, match="coordinates"):
        _make_real_venue(
            verification_status=VerificationStatus.VERIFIED,
            sources=[_make_source()],
            last_verified_at=_utc_now(),
            coordinates=Coordinates(latitude=15.85, longitude=74.50, is_verified=True),
        )

    # Rejected: verified coordinates with sources but missing last_verified_at
    with pytest.raises(ValidationError, match="coordinates"):
        _make_real_venue(
            coordinates=Coordinates(
                latitude=15.85,
                longitude=74.50,
                is_verified=True,
                sources=[_make_source(source_type=SourceType.VERIFIED_MAP_LISTING)],
                last_verified_at=None,
            )
        )

    # Accepted: verified coordinates with coordinate-level provenance
    verified_coords_venue = _make_real_venue(
        coordinates=Coordinates(
            latitude=15.85,
            longitude=74.50,
            is_verified=True,
            sources=[_make_source(source_type=SourceType.VERIFIED_MAP_LISTING)],
            last_verified_at=_utc_now(),
        )
    )
    assert verified_coords_venue.coordinates is not None
    assert verified_coords_venue.coordinates.is_verified is True

    # Accepted: unverified coordinates without provenance
    unverified_coords_venue = _make_real_venue(
        coordinates=Coordinates(latitude=15.85, longitude=74.50, is_verified=False)
    )
    assert unverified_coords_venue.coordinates is not None
    assert unverified_coords_venue.coordinates.is_verified is False

    # Request origin coordinates remain unaffected
    req = VenueRecommendationRequest(
        location="Belagavi",
        coordinates=Coordinates(latitude=15.85, longitude=74.50, is_verified=True),
        available_time_minutes=120,
        budget=Decimal("500"),
        group_size=2,
    )
    assert req.coordinates is not None and req.coordinates.is_verified is True


def test_real_world_rejects_sample_demo_source_type() -> None:
    """Reject SourceType.SAMPLE_DEMO across all real-world venue and offering provenance fields."""
    sample_demo_src = SourceReference(
        source_name="Demo Placeholder",
        source_type=SourceType.SAMPLE_DEMO,
        last_verified_at=_utc_now(),
    )

    # 1. Venue-level sources
    with pytest.raises(ValidationError, match="sample_demo"):
        _make_real_venue(sources=[sample_demo_src])

    # 2. Coordinate sources
    with pytest.raises(ValidationError, match="sample_demo"):
        _make_real_venue(
            coordinates=Coordinates(
                latitude=15.85,
                longitude=74.50,
                is_verified=False,
                sources=[sample_demo_src],
            )
        )

    # 3. Entry-price sources
    with pytest.raises(ValidationError, match="sample_demo"):
        _make_real_venue(
            entry_charge=PriceInfo(
                pricing_unit=PricingUnit.UNKNOWN,
                sources=[sample_demo_src],
            )
        )

    # 4. Opening-hours sources
    with pytest.raises(ValidationError, match="sample_demo"):
        _make_real_venue(
            opening_hours=OpeningHoursInfo(
                schedule_text="09:00-17:00",
                verification_status=VerificationStatus.UNVERIFIED,
                sources=[sample_demo_src],
            )
        )

    # 5. Operational-status sources
    with pytest.raises(ValidationError, match="sample_demo"):
        _make_real_venue(
            operational_status=OperationalStatusInfo(
                status="open_normally",
                verification_status=VerificationStatus.UNVERIFIED,
                sources=[sample_demo_src],
            )
        )

    # 6. Facility sources
    with pytest.raises(ValidationError, match="sample_demo"):
        _make_real_venue(
            facilities=VenueFacilities(
                pet_friendly=FacilityStatus(
                    available=True,
                    verification_status=VerificationStatus.UNVERIFIED,
                    sources=[sample_demo_src],
                )
            )
        )

    # 7. Offering-level sources
    with pytest.raises(ValidationError, match="sample_demo"):
        _make_real_offering(sources=[sample_demo_src])

    # 8. Offering price_info sources
    with pytest.raises(ValidationError, match="sample_demo"):
        _make_real_offering(
            price_info=PriceInfo(
                pricing_unit=PricingUnit.UNKNOWN,
                sources=[sample_demo_src],
            )
        )

    # 9. Offering availability sources
    with pytest.raises(ValidationError, match="sample_demo"):
        _make_real_offering(
            availability=OfferingAvailabilityInfo(
                sources=[sample_demo_src],
            )
        )

    # Legitimate non-sample source types succeed on real-world records
    valid_real = _make_real_venue(
        verification_status=VerificationStatus.VERIFIED,
        sources=[
            _make_source(source_type=SourceType.GOVERNMENT_TOURISM),
            _make_source(name="Official Site", source_type=SourceType.OFFICIAL_WEBSITE),
        ],
        last_verified_at=_utc_now(),
    )
    assert len(valid_real.sources) == 2

    # Sample records may still use SourceType.SAMPLE_DEMO if desired
    sample_venue = load_sample_venues_and_offerings().venues[0].model_copy(
        update={"sources": [sample_demo_src]}
    )
    validated_sample = Venue(**sample_venue.model_dump())
    assert validated_sample.sources[0].source_type == SourceType.SAMPLE_DEMO


def test_verified_nested_facts_require_independent_provenance() -> None:
    """Every VERIFIED nested fact on real-world Venue/Offering requires its own sources & timestamp."""
    parent_src = _make_source(name="Parent Venue Source")
    fact_src = _make_source(name="Specific Fact Source", source_type=SourceType.OFFICIAL_WEBSITE)

    # PriceInfo (entry_charge): VERIFIED without sources, and without timestamp
    with pytest.raises(ValidationError, match="entry_charge"):
        _make_real_venue(
            verification_status=VerificationStatus.VERIFIED,
            sources=[parent_src],
            last_verified_at=_utc_now(),
            entry_charge=PriceInfo(
                pricing_unit=PricingUnit.PER_PERSON,
                amount=Decimal("50"),
                verification_status=VerificationStatus.VERIFIED,
                sources=[],
                last_verified_at=_utc_now(),
            ),
        )
    with pytest.raises(ValidationError, match="entry_charge"):
        _make_real_venue(
            entry_charge=PriceInfo(
                pricing_unit=PricingUnit.PER_PERSON,
                amount=Decimal("50"),
                verification_status=VerificationStatus.VERIFIED,
                sources=[fact_src],
                last_verified_at=None,
            )
        )

    # OpeningHoursInfo: VERIFIED without sources, and without timestamp
    with pytest.raises(ValidationError, match="opening_hours"):
        _make_real_venue(
            verification_status=VerificationStatus.VERIFIED,
            sources=[parent_src],
            last_verified_at=_utc_now(),
            opening_hours=OpeningHoursInfo(
                schedule_text="09:00-18:00",
                verification_status=VerificationStatus.VERIFIED,
                sources=[],
                last_verified_at=_utc_now(),
            ),
        )
    with pytest.raises(ValidationError, match="opening_hours"):
        _make_real_venue(
            opening_hours=OpeningHoursInfo(
                schedule_text="09:00-18:00",
                verification_status=VerificationStatus.VERIFIED,
                sources=[fact_src],
                last_verified_at=None,
            )
        )

    # OperationalStatusInfo: VERIFIED without sources, and without timestamp
    with pytest.raises(ValidationError, match="operational_status"):
        _make_real_venue(
            operational_status=OperationalStatusInfo(
                status="open_normally",
                verification_status=VerificationStatus.VERIFIED,
                sources=[],
                last_verified_at=_utc_now(),
            )
        )
    with pytest.raises(ValidationError, match="operational_status"):
        _make_real_venue(
            operational_status=OperationalStatusInfo(
                status="open_normally",
                verification_status=VerificationStatus.VERIFIED,
                sources=[fact_src],
                last_verified_at=None,
            )
        )

    # FacilityStatus: VERIFIED without sources, and without timestamp
    with pytest.raises(ValidationError, match="facilities.parking_available"):
        _make_real_venue(
            facilities=VenueFacilities(
                parking_available=FacilityStatus(
                    available=True,
                    verification_status=VerificationStatus.VERIFIED,
                    sources=[],
                    last_verified_at=_utc_now(),
                )
            )
        )
    with pytest.raises(ValidationError, match="facilities.parking_available"):
        _make_real_venue(
            facilities=VenueFacilities(
                parking_available=FacilityStatus(
                    available=True,
                    verification_status=VerificationStatus.VERIFIED,
                    sources=[fact_src],
                    last_verified_at=None,
                )
            )
        )

    # Offering PriceInfo: VERIFIED without sources, and without timestamp
    with pytest.raises(ValidationError, match="price_info"):
        _make_real_offering(
            verification_status=VerificationStatus.VERIFIED,
            sources=[parent_src],
            last_verified_at=_utc_now(),
            price_info=PriceInfo(
                pricing_unit=PricingUnit.PER_PERSON,
                amount=Decimal("150"),
                verification_status=VerificationStatus.VERIFIED,
                sources=[],
                last_verified_at=_utc_now(),
            ),
        )
    with pytest.raises(ValidationError, match="price_info"):
        _make_real_offering(
            price_info=PriceInfo(
                pricing_unit=PricingUnit.PER_PERSON,
                amount=Decimal("150"),
                verification_status=VerificationStatus.VERIFIED,
                sources=[fact_src],
                last_verified_at=None,
            )
        )

    # OfferingAvailabilityInfo: VERIFIED without sources, and without timestamp
    with pytest.raises(ValidationError, match="availability"):
        _make_real_offering(
            availability=OfferingAvailabilityInfo(
                status="confirmed_available",
                verification_status=VerificationStatus.VERIFIED,
                booking_source="Official Counter",
                sources=[],
                last_verified_at=_utc_now(),
            )
        )
    with pytest.raises(ValidationError, match="availability"):
        _make_real_offering(
            availability=OfferingAvailabilityInfo(
                status="confirmed_available",
                verification_status=VerificationStatus.VERIFIED,
                booking_source="Official Counter",
                sources=[fact_src],
                last_verified_at=None,
            )
        )

    # Accepted when every VERIFIED nested component has its own sources & timezone-aware timestamp
    fully_verified_venue = _make_real_venue(
        verification_status=VerificationStatus.VERIFIED,
        sources=[parent_src],
        last_verified_at=_utc_now(),
        coordinates=Coordinates(
            latitude=15.85,
            longitude=74.50,
            is_verified=True,
            sources=[fact_src],
            last_verified_at=_utc_now(),
        ),
        entry_charge=PriceInfo(
            pricing_unit=PricingUnit.PER_PERSON,
            amount=Decimal("50"),
            verification_status=VerificationStatus.VERIFIED,
            sources=[fact_src],
            last_verified_at=_utc_now(),
        ),
        opening_hours=OpeningHoursInfo(
            schedule_text="09:00-18:00",
            verification_status=VerificationStatus.VERIFIED,
            sources=[fact_src],
            last_verified_at=_utc_now(),
        ),
        operational_status=OperationalStatusInfo(
            status="open_normally",
            verification_status=VerificationStatus.VERIFIED,
            sources=[fact_src],
            last_verified_at=_utc_now(),
        ),
        facilities=VenueFacilities(
            parking_available=FacilityStatus(
                available=True,
                verification_status=VerificationStatus.VERIFIED,
                sources=[fact_src],
                last_verified_at=_utc_now(),
            )
        ),
    )
    fully_verified_offering = _make_real_offering(
        venue_id=fully_verified_venue.id,
        verification_status=VerificationStatus.VERIFIED,
        sources=[parent_src],
        last_verified_at=_utc_now(),
        price_info=PriceInfo(
            pricing_unit=PricingUnit.PER_PERSON,
            amount=Decimal("150"),
            verification_status=VerificationStatus.VERIFIED,
            sources=[fact_src],
            last_verified_at=_utc_now(),
        ),
        availability=OfferingAvailabilityInfo(
            status="confirmed_available",
            verification_status=VerificationStatus.VERIFIED,
            booking_source="Official Counter",
            sources=[fact_src],
            last_verified_at=_utc_now(),
        ),
    )
    assert fully_verified_venue.entry_charge.verification_status == VerificationStatus.VERIFIED
    assert fully_verified_offering.availability.verification_status == VerificationStatus.VERIFIED


def test_incomplete_honest_unknown_and_unverified_real_world_records_allowed() -> None:
    """Incomplete real-world records with UNKNOWN or UNVERIFIED facts need no sources or timestamps."""
    venue = _make_real_venue(
        verification_status=VerificationStatus.VERIFIED,
        sources=[_make_source(name="Official Tourism Listing")],
        last_verified_at=_utc_now(),
        coordinates=Coordinates(latitude=15.85, longitude=74.50, is_verified=False),
        entry_charge=PriceInfo(
            pricing_unit=PricingUnit.UNKNOWN,
            amount=None,
            verification_status=VerificationStatus.UNKNOWN,
        ),
        opening_hours=OpeningHoursInfo(
            schedule_text="09:00-17:00 (unverified)",
            verification_status=VerificationStatus.UNVERIFIED,
        ),
    )
    offering = _make_real_offering(
        venue_id=venue.id,
        verification_status=VerificationStatus.UNVERIFIED,
        price_info=PriceInfo(
            pricing_unit=PricingUnit.UNKNOWN,
            amount=None,
            verification_status=VerificationStatus.UNKNOWN,
        ),
        availability=OfferingAvailabilityInfo(
            status="unavailable",
            verification_status=VerificationStatus.UNVERIFIED,
        ),
    )

    assert venue.entry_charge.pricing_unit == PricingUnit.UNKNOWN
    assert venue.entry_charge.amount is None
    assert venue.opening_hours.verification_status == VerificationStatus.UNVERIFIED
    assert venue.opening_hours.sources == []
    assert venue.coordinates is not None and venue.coordinates.is_verified is False
    assert offering.price_info.pricing_unit == PricingUnit.UNKNOWN
    assert offering.price_info.amount is None
    assert offering.availability.verification_status == VerificationStatus.UNVERIFIED
    assert offering.availability.sources == []


def test_curated_belagavi_dataset_integrity_and_provenance() -> None:
    """Validate curated Belagavi real-world venues, strict provenance, and sample isolation."""
    belagavi = load_real_world_venues_and_offerings(DEFAULT_BELAGAVI_DATASET_PATH)

    assert len(belagavi.venues) == 36
    assert len(belagavi.offerings) == 4

    original_five_ids = {
        "VEN-BGM-GOKAK-FALLS",
        "VEN-BGM-GODACHINMALKI-FALLS",
        "VEN-BGM-BELAGAVI-FORT",
        "VEN-BGM-KITTUR-FORT",
        "VEN-BGM-KAMALA-BASADI",
    }
    expected_expanded_ids = original_five_ids | {
        "VEN-BGM-RAJHANSGAD-FORT",
        "VEN-BGM-YELLAMMA-TEMPLE",
        "VEN-BGM-NAVILUTIRTHA-DAM",
        "VEN-BGM-KAPILESHWARA-TEMPLE",
        "VEN-BGM-ISKCON-TEMPLE",
        "VEN-BGM-MILITARY-MAHADEV-TEMPLE",
        "VEN-BGM-BHOOTHNATH-TEMPLE",
        "VEN-BGM-SIDDHESHWAR-TEMPLE",
        "VEN-BGM-RAKKASKOP",
        "VEN-BGM-BHIMGAD-WLS",
        "VEN-BGM-NIYAAZ-KHADE-BAZAR",
        "VEN-BGM-KAVA-FAIRFIELD",
        "VEN-BGM-FORT-CAFFE-CIBUS",
        "VEN-BGM-KIOSK-KAFFEE-HINDWADI",
        "VEN-BGM-CAFE-COFFEE-DAY-SADASHIVA",
        "VEN-BGM-MELANGE-THE-FERN",
        "VEN-BGM-GAMEBREW-TILAKWADI",
        "VEN-BGM-CHIKHALE-FALLS",
        "VEN-BGM-SHIMBOLA-FALLS",
        "VEN-BGM-KALASA-FALLS",
        "VEN-BGM-VAJRAPOHA-FALLS",
        "VEN-BGM-SADAGUNDI-FALLS",
        "VEN-BGM-CHIGULE-FALLS",
        "VEN-BGM-BETNE-FALLS",
        "VEN-BGM-AMATE-FALLS",
        "VEN-BGM-MH-KITWAD-FALLS",
        "VEN-BGM-MH-SUNDI-FALLS",
        "VEN-BGM-MH-TILARI-FALLS",
        "VEN-BGM-MH-AMBOLI-FALLS",
        "VEN-BGM-SOGAL-FALLS",
        "VEN-BGM-VARAVI-FALLS",
    }
    assert {venue.id for venue in belagavi.venues} == expected_expanded_ids
    assert "VEN-BGM-BHIMGAD-ADVENTURE-CAMP" not in expected_expanded_ids
    assert "VEN-BGM-CVPI-KHANAPUR" not in expected_expanded_ids
    assert len({venue.id for venue in belagavi.venues}) == len(belagavi.venues)
    assert len({offering.id for offering in belagavi.offerings}) == len(belagavi.offerings)

    by_id = {venue.id: venue for venue in belagavi.venues}
    offerings_by_id = {offering.id: offering for offering in belagavi.offerings}

    # Global real-world dataset provenance and category coverage checks (Stage 9G)
    covered_categories = {
        category
        for venue in belagavi.venues
        for category in venue.discovery_categories
    }
    assert covered_categories == {
        DiscoveryCategory.NATURE_AND_TOURIST,
        DiscoveryCategory.FOOD_AND_CAFES,
        DiscoveryCategory.ADVENTURE_AND_FUN,
        DiscoveryCategory.UNIQUE_EXPERIENCES,
    }

    for venue in belagavi.venues:
        assert venue.is_sample_data is False
        assert venue.verification_status == VerificationStatus.VERIFIED
        assert "sample" not in venue.data_source.lower()
        assert "demo" not in venue.data_source.lower()
        assert venue.location_details is not None
        if venue.id.startswith("VEN-BGM-MH-"):
            assert venue.location_details.state == "Maharashtra"
            assert venue.location_details.district in {"Kolhapur", "Sindhudurg"}
        else:
            assert venue.location_details.district == "Belagavi"
            assert venue.location_details.state == "Karnataka"
        assert len(venue.sources) >= 1
        assert venue.last_verified_at is not None and venue.last_verified_at.tzinfo is not None
        assert all(
            src.source_url is not None and src.source_type != SourceType.SAMPLE_DEMO
            for src in venue.sources
        )
        assert venue.estimated_visit_duration_minutes is None
        assert venue.weather_suitability is None
        assert venue.operational_status.status == "unknown"
        assert venue.operational_status.verification_status == VerificationStatus.UNKNOWN
        if not venue.supports_standalone_visit:
            assert len(belagavi.offerings_by_venue.get(venue.id, [])) >= 1

    # Original Stage 9D/9C.1 five venues retain unknown facilities & Stage 9D provenance unchanged
    for vid in original_five_ids:
        venue = by_id[vid]
        assert venue.supports_standalone_visit is True
        assert len(venue.sources) >= 2
        for facility_name in (
            "pet_friendly",
            "wheelchair_accessible",
            "parking_available",
            "wifi_available",
            "outdoor_seating",
        ):
            facility = getattr(venue.facilities, facility_name)
            assert facility.available is None
            assert facility.verification_status == VerificationStatus.UNKNOWN

    # Coordinates & structured location_details verification (Stage 9D + Stage 9G + Phase 3 enrichment)
    osm_verified_ids = {
        "VEN-BGM-GOKAK-FALLS",
        "VEN-BGM-BELAGAVI-FORT",
        "VEN-BGM-KITTUR-FORT",
        "VEN-BGM-KAMALA-BASADI",
        "VEN-BGM-RAJHANSGAD-FORT",
        "VEN-BGM-YELLAMMA-TEMPLE",
        "VEN-BGM-NAVILUTIRTHA-DAM",
        "VEN-BGM-BHIMGAD-WLS",
        "VEN-BGM-MELANGE-THE-FERN",
        "VEN-BGM-RAKKASKOP",
        "VEN-BGM-NIYAAZ-KHADE-BAZAR",
        "VEN-BGM-ISKCON-TEMPLE",
        "VEN-BGM-MILITARY-MAHADEV-TEMPLE",
    }
    coord_verified_ids = osm_verified_ids | {
        "VEN-BGM-GODACHINMALKI-FALLS",
        "VEN-BGM-KAVA-FAIRFIELD",
        "VEN-BGM-FORT-CAFFE-CIBUS",
        "VEN-BGM-KIOSK-KAFFEE-HINDWADI",
        "VEN-BGM-CAFE-COFFEE-DAY-SADASHIVA",
        "VEN-BGM-CHIKHALE-FALLS",
        "VEN-BGM-SHIMBOLA-FALLS",
        "VEN-BGM-KALASA-FALLS",
        "VEN-BGM-VAJRAPOHA-FALLS",
        "VEN-BGM-SADAGUNDI-FALLS",
        "VEN-BGM-CHIGULE-FALLS",
        "VEN-BGM-BETNE-FALLS",
        "VEN-BGM-AMATE-FALLS",
        "VEN-BGM-MH-KITWAD-FALLS",
        "VEN-BGM-MH-SUNDI-FALLS",
        "VEN-BGM-MH-TILARI-FALLS",
        "VEN-BGM-MH-AMBOLI-FALLS",
        "VEN-BGM-SOGAL-FALLS",
        "VEN-BGM-VARAVI-FALLS",
    }
    for vid in coord_verified_ids:
        venue = by_id[vid]
        assert venue.coordinates is not None
        assert venue.coordinates.is_verified is True
        assert 15.4 <= venue.coordinates.latitude <= 16.5
        assert 73.85 <= venue.coordinates.longitude <= 75.3
        assert len(venue.coordinates.sources) >= 1
        assert venue.coordinates.last_verified_at is not None
        assert venue.coordinates.last_verified_at.tzinfo is not None
        assert all(
            src.source_type != SourceType.SAMPLE_DEMO and src.source_url is not None
            for src in venue.coordinates.sources
        )
        if vid in osm_verified_ids:
            assert all(
                src.source_type == SourceType.VERIFIED_MAP_LISTING
                and "openstreetmap.org/" in (src.source_url or "")
                for src in venue.coordinates.sources
            )

    for vid in expected_expanded_ids - coord_verified_ids:
        assert by_id[vid].coordinates is None

    # Coordinates on Stage 9D subset still have distinct non-overlapping source URLs
    for vid in ("VEN-BGM-GOKAK-FALLS", "VEN-BGM-BELAGAVI-FORT", "VEN-BGM-KITTUR-FORT", "VEN-BGM-KAMALA-BASADI"):
        venue = by_id[vid]
        coord_urls = {src.source_url for src in venue.coordinates.sources}
        venue_urls = {src.source_url for src in venue.sources}
        assert coord_urls.isdisjoint(venue_urls)

    assert by_id["VEN-BGM-GOKAK-FALLS"].location_details.pincode == "591308"
    assert by_id["VEN-BGM-BELAGAVI-FORT"].location_details.pincode == "590016"
    assert by_id["VEN-BGM-KITTUR-FORT"].location_details.pincode == "591115"
    assert by_id["VEN-BGM-KAMALA-BASADI"].location_details.pincode == "590016"

    # Kamala Basadi sits inside Belagavi Fort (~300m apart)
    belagavi_fort_coords = by_id["VEN-BGM-BELAGAVI-FORT"].coordinates
    kamala_coords = by_id["VEN-BGM-KAMALA-BASADI"].coordinates
    assert belagavi_fort_coords is not None and kamala_coords is not None
    assert abs(belagavi_fort_coords.latitude - kamala_coords.latitude) < 0.005
    assert abs(belagavi_fort_coords.longitude - kamala_coords.longitude) < 0.005

    # Godachinmalki Falls has verified Wikipedia/Wikidata+OSM coordinates while pincode stays None
    godachinmalki = by_id["VEN-BGM-GODACHINMALKI-FALLS"]
    assert godachinmalki.coordinates is not None
    assert godachinmalki.coordinates.is_verified is True
    assert godachinmalki.location_details is not None
    assert godachinmalki.location_details.pincode is None

    # Entry charge: only venues with an explicit FREE entry citation; no unknown price becomes free
    for free_id in ("VEN-BGM-GOKAK-FALLS", "VEN-BGM-SOGAL-FALLS"):
        free_venue = by_id[free_id]
        assert free_venue.entry_charge.pricing_unit == PricingUnit.FREE
        assert free_venue.entry_charge.amount == Decimal("0.00")
        assert free_venue.entry_charge.verification_status == VerificationStatus.VERIFIED
        assert len(free_venue.entry_charge.sources) >= 1
        assert free_venue.entry_charge.last_verified_at is not None

    for other_id in expected_expanded_ids - {"VEN-BGM-GOKAK-FALLS", "VEN-BGM-SOGAL-FALLS"}:
        venue = by_id[other_id]
        assert venue.entry_charge.pricing_unit == PricingUnit.UNKNOWN
        assert venue.entry_charge.amount is None
        assert venue.entry_charge.verification_status == VerificationStatus.UNKNOWN

    # Stage 9G.1 category accuracy: heritage/pilgrimage/wildlife sites without curated unique
    # experiences remain strictly in Nature & Tourist Places; GAMEBREW preserves Unique Experiences
    assert by_id["VEN-BGM-YELLAMMA-TEMPLE"].discovery_categories == [
        DiscoveryCategory.NATURE_AND_TOURIST
    ]
    assert by_id["VEN-BGM-BHIMGAD-WLS"].discovery_categories == [
        DiscoveryCategory.NATURE_AND_TOURIST
    ]
    assert set(by_id["VEN-BGM-GAMEBREW-TILAKWADI"].discovery_categories) == {
        DiscoveryCategory.ADVENTURE_AND_FUN,
        DiscoveryCategory.FOOD_AND_CAFES,
        DiscoveryCategory.UNIQUE_EXPERIENCES,
    }

    # Deferred / excluded candidates retain primary source evidence in dataset_info
    raw_belagavi_json = json.loads(DEFAULT_BELAGAVI_DATASET_PATH.read_text(encoding="utf-8"))
    deferred = raw_belagavi_json["dataset_info"]["excluded_or_deferred_candidates"]
    deferred_urls = {
        src_entry["source_url"]
        for candidate in deferred
        for src_entry in candidate["sources"]
    }
    assert "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2091194" in deferred_urls
    assert "https://www.junglelodges.com/resort/bhimgad-adventure-camp/" in deferred_urls

    # Opening hours: verified only where explicitly published & unambiguous (10 venues)
    verified_hours_ids = {
        "VEN-BGM-GOKAK-FALLS",
        "VEN-BGM-KITTUR-FORT",
        "VEN-BGM-KAMALA-BASADI",
        "VEN-BGM-NIYAAZ-KHADE-BAZAR",
        "VEN-BGM-FORT-CAFFE-CIBUS",
        "VEN-BGM-KIOSK-KAFFEE-HINDWADI",
        "VEN-BGM-CAFE-COFFEE-DAY-SADASHIVA",
        "VEN-BGM-GAMEBREW-TILAKWADI",
        "VEN-BGM-MH-AMBOLI-FALLS",
        "VEN-BGM-SOGAL-FALLS",
    }
    for verified_hours_id in verified_hours_ids:
        hours = by_id[verified_hours_id].opening_hours
        assert hours.schedule_text is not None
        assert hours.verification_status == VerificationStatus.VERIFIED
        assert len(hours.sources) >= 1
        assert hours.last_verified_at is not None

    # Niyaaz Khade Bazar (Main Branch) uses 07:00 AM - 11:00 PM, NOT other-branch 11:00 AM
    niyaaz_hours = by_id["VEN-BGM-NIYAAZ-KHADE-BAZAR"].opening_hours
    assert "07:00 AM - 11:00 PM" in (niyaaz_hours.schedule_text or "")
    assert niyaaz_hours.sources[0].source_url == "https://www.niyaaz.in/"

    # Kava hours stay unknown with Marriott source & ambiguity note preserved
    kava_hours = by_id["VEN-BGM-KAVA-FAIRFIELD"].opening_hours
    assert kava_hours.schedule_text is None
    assert kava_hours.verification_status == VerificationStatus.UNKNOWN
    assert kava_hours.last_verified_at is None
    assert len(kava_hours.sources) == 1
    assert "00:00:00-00:00:00" in (kava_hours.sources[0].notes or "")

    for unknown_hours_id in expected_expanded_ids - verified_hours_ids:
        hours = by_id[unknown_hours_id].opening_hours
        assert hours.schedule_text is None
        assert hours.verification_status == VerificationStatus.UNKNOWN

    # Offerings integrity & Stage 9G.1 verified GAMEBREW offering types and pricing
    for offering in belagavi.offerings:
        assert offering.venue_id in by_id
        assert offering.is_sample_data is False
        assert offering.verification_status == VerificationStatus.VERIFIED
        assert all(src.source_type != SourceType.SAMPLE_DEMO for src in offering.sources)
        assert offering.availability.status == "unknown"
        assert offering.availability.verification_status == VerificationStatus.UNKNOWN
        assert offering.offering_type != OfferingType.BOARD_GAMES

    assert "OFF-BGM-BHIMGAD-NATURE-WALK" not in offerings_by_id

    pc_off = offerings_by_id["OFF-BGM-GAMEBREW-PC-GAMING"]
    assert pc_off.offering_type == OfferingType.PC_GAMING
    assert pc_off.price_info.amount == Decimal("90.00")
    assert pc_off.price_info.hourly_scope == "per_person"

    ps5_off = offerings_by_id["OFF-BGM-GAMEBREW-PS5-ROOM"]
    assert ps5_off.offering_type == OfferingType.CONSOLE_GAMING
    assert ps5_off.price_info.amount == Decimal("150.00")
    assert ps5_off.price_info.hourly_scope == "per_group"
    assert "50" in (ps5_off.price_info.price_note or "")

    sim_off = offerings_by_id["OFF-BGM-GAMEBREW-SIM-RACING"]
    assert sim_off.offering_type == OfferingType.SIM_RACING
    assert sim_off.price_info.amount == Decimal("200.00")
    assert sim_off.price_info.hourly_scope == "per_person"
    assert sim_off.discovery_categories == [
        DiscoveryCategory.ADVENTURE_AND_FUN,
        DiscoveryCategory.UNIQUE_EXPERIENCES,
    ]
    assert "120" in (sim_off.price_info.price_note or "")

    pool_off = offerings_by_id["OFF-BGM-GAMEBREW-POOL-TABLE"]
    assert pool_off.offering_type == OfferingType.BILLIARDS_POOL
    assert pool_off.price_info.amount == Decimal("200.00")
    assert pool_off.price_info.hourly_scope == "per_group"
    assert "120" in (pool_off.price_info.price_note or "")

    # Combined sample dataset and API behavior remain unchanged and isolated
    combined_sample = load_combined_sample_venue_dataset()
    assert len(combined_sample.venues) == 15
    assert len(combined_sample.offerings) == 14
    assert len(load_sample_activities()) == 9

    client = TestClient(app)
    resp = client.post(
        "/venue-recommendations",
        json={
            "location": "Sample City",
            "available_time_minutes": 180,
            "budget": "1000",
            "group_size": 2,
            "surprise_me": True,
        },
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["contains_sample_data"] is True
    assert all(rec["venue"]["id"] not in expected_expanded_ids for rec in payload["recommendations"])


def test_unknown_duration_and_weather_suitability_schema_and_recommendation_handling() -> None:
    """Verify unknown duration and weather suitability stay honest in schemas and recommendation scoring."""
    # 1. Real-world standalone venue allows None for duration & weather suitability
    real_unknown = Venue(
        id="VEN-BGM-UNKNOWN-PLAN-001",
        name="Real Venue With Unknown Duration And Weather",
        place_type=PlaceType.HERITAGE_SITE,
        discovery_categories=[DiscoveryCategory.NATURE_AND_TOURIST],
        description="Real-world standalone venue without invented duration or weather suitability.",
        location="Belagavi District",
        indoor_outdoor="outdoor",
        weather_suitability=None,
        entry_charge=PriceInfo(
            pricing_unit=PricingUnit.FREE,
            amount=Decimal("0.00"),
            verification_status=VerificationStatus.VERIFIED,
            sources=[_make_source()],
            last_verified_at=_utc_now(),
        ),
        supports_standalone_visit=True,
        estimated_visit_duration_minutes=None,
        is_sample_data=False,
        verification_status=VerificationStatus.VERIFIED,
        data_source="government_tourism_portals",
        sources=[_make_source()],
        last_verified_at=_utc_now(),
    )
    assert real_unknown.estimated_visit_duration_minutes is None
    assert real_unknown.weather_suitability is None

    # Empty weather list is rejected; None must be used for unknown
    with pytest.raises(ValidationError, match="empty list"):
        Venue(
            id="VEN-BGM-EMPTY-WEATHER",
            name="Bad Empty Weather List",
            place_type=PlaceType.HERITAGE_SITE,
            discovery_categories=[DiscoveryCategory.NATURE_AND_TOURIST],
            description="Empty weather list must be rejected.",
            location="Belagavi District",
            indoor_outdoor="outdoor",
            weather_suitability=[],
            entry_charge=PriceInfo(pricing_unit=PricingUnit.UNKNOWN),
            supports_standalone_visit=True,
            estimated_visit_duration_minutes=None,
            is_sample_data=False,
            verification_status=VerificationStatus.UNVERIFIED,
            data_source="belagavi_manual_curation",
        )

    # Sample standalone venue still requires known duration and weather suitability
    with pytest.raises(ValidationError):
        Venue(
            id="VEN-SAMPLE-NO-WEATHER",
            name="Sample Without Weather",
            place_type=PlaceType.WATERFALL,
            discovery_categories=[DiscoveryCategory.NATURE_AND_TOURIST],
            description="Sample venue omitting weather_suitability must fail.",
            location="Sample Zone",
            indoor_outdoor="outdoor",
            weather_suitability=None,
            entry_charge=PriceInfo(
                pricing_unit=PricingUnit.FREE,
                amount=Decimal("0.00"),
                verification_status=VerificationStatus.SAMPLE_DEMO,
            ),
            supports_standalone_visit=True,
            estimated_visit_duration_minutes=60,
            is_sample_data=True,
            verification_status=VerificationStatus.SAMPLE_DEMO,
        )

    # 2. _is_weather_suitable must NEVER return True when venue weather_suitability is None
    for cond, avail, status in (
        (WeatherCondition.SUNNY, True, "user_supplied"),
        (WeatherCondition.RAINY, True, "live"),
        (WeatherCondition.ANY, True, "user_supplied"),
        (None, False, "unavailable"),
    ):
        ctx = WeatherContext(
            available=avail,
            status=status,
            condition=cond,
            is_live_data=(status == "live"),
            source="test",
            note="test",
        )
        assert VenueRecommendationService._is_weather_suitable(real_unknown, ctx) is False

    # 3. Recommendation engine retains unknown-weather venue with explicit uncertainty while ranking known suitable venue higher
    known_sample = Venue(
        id="VEN-SAMPLE-KNOWN-001",
        name="Known Sample Attraction",
        place_type=PlaceType.HERITAGE_SITE,
        discovery_categories=[DiscoveryCategory.NATURE_AND_TOURIST],
        description="Known sample venue for comparing known vs unknown scoring.",
        location="Sample Zone",
        indoor_outdoor="outdoor",
        weather_suitability=[WeatherCondition.SUNNY],
        entry_charge=PriceInfo(
            pricing_unit=PricingUnit.FREE,
            amount=Decimal("0.00"),
            verification_status=VerificationStatus.SAMPLE_DEMO,
        ),
        supports_standalone_visit=True,
        estimated_visit_duration_minutes=60,
        is_sample_data=True,
        verification_status=VerificationStatus.SAMPLE_DEMO,
    )
    dataset = VenueDataset(
        venues=[real_unknown, known_sample],
        offerings=[],
        offerings_by_venue={real_unknown.id: [], known_sample.id: []},
    )
    service = VenueRecommendationService(dataset=dataset)

    sunny_resp = service.recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            available_time_minutes=120,
            budget=Decimal("500"),
            group_size=2,
            weather_condition=WeatherCondition.SUNNY,
        )
    )
    assert [rec.venue.id for rec in sunny_resp.recommendations] == [known_sample.id, real_unknown.id]
    sunny_by_id = {rec.venue.id: rec for rec in sunny_resp.recommendations}
    assert sunny_by_id[known_sample.id].weather_data_status == "user_supplied"
    assert sunny_by_id[known_sample.id].score_breakdown["distance_weather"] == 4.0
    assert sunny_by_id[real_unknown.id].venue.weather_suitability is None
    assert sunny_by_id[real_unknown.id].weather_data_status == "unavailable"
    assert sunny_by_id[real_unknown.id].score_breakdown["distance_weather"] == 0.0
    assert "Weather suitability unknown" in sunny_by_id[real_unknown.id].unknown_or_unverified_facts
    assert any(
        "weather condition 'sunny' requested" in r.lower()
        for r in sunny_by_id[real_unknown.id].suitability_reasons
    )

    # 4. When weather is unavailable, real_unknown keeps None duration, 0.0 weather pts, and 0.0 time pts
    no_weather_resp = service.recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            available_time_minutes=120,
            budget=Decimal("500"),
            group_size=2,
        )
    )
    by_rec_id = {rec.venue.id: rec for rec in no_weather_resp.recommendations}
    assert real_unknown.id in by_rec_id
    assert known_sample.id in by_rec_id

    unknown_rec = by_rec_id[real_unknown.id]
    known_rec = by_rec_id[known_sample.id]

    assert unknown_rec.total_selected_duration_minutes is None
    assert unknown_rec.time_fit_status == "conditional_activity_only"
    assert unknown_rec.travel_time_status == "unavailable"
    assert unknown_rec.total_outing_minutes is None
    assert unknown_rec.weather_data_status == "unavailable"
    assert unknown_rec.score_breakdown["time_fit"] == 0.0
    # dist_pts=0.0 (no coordinates) + 0.0 weather_pts = 0.0 (vs known_sample 0.0 + 4.0 = 4.0)
    assert unknown_rec.score_breakdown["distance_weather"] == 0.0
    assert known_rec.score_breakdown["time_fit"] == 8.0
    assert known_rec.score_breakdown["distance_weather"] == 4.0
    assert any("weather suitability is unknown" in r.lower() for r in unknown_rec.suitability_reasons)
    assert any("visit duration is unknown" in r.lower() for r in unknown_rec.suitability_reasons)


def test_stage_9e1_missing_coordinates_distance_and_radius_safeguards(
    isolated_unconfigured_env: None,
) -> None:
    """
    Verify Case A (user origin + max_distance_km excludes missing/unverified venue coordinates)
    and Case B (no origin coordinates keeps venue eligible with distance=unavailable and 0.0 pts).
    """
    origin_belagavi = Coordinates(latitude=15.8584, longitude=74.5242, is_verified=True)
    belagavi_ds = load_real_world_venues_and_offerings(DEFAULT_BELAGAVI_DATASET_PATH)
    svc = VenueRecommendationService(dataset=belagavi_ds)

    # Case A (10 km radius around Belagavi Fort):
    # - 8 mapped inner-city Belagavi venues inside 10 km -> included
    # - Rakkaskop, Rajhansgad Fort, Kittur Fort, Gokak Falls, Godachinmalki Falls outside radius -> excluded
    # - Unmapped venues (Kapileshwara Temple, GameBrew, coordinates=None) -> MUST BE EXCLUDED
    within_10km = svc.recommend(
        VenueRecommendationRequest(
            location="Belagavi Fort",
            coordinates=origin_belagavi,
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=2,
            max_distance_km=10.0,
            include_unknown_prices=True,
        )
    )
    ids_10km = {rec.venue.id for rec in within_10km.recommendations}
    assert ids_10km == {
        "VEN-BGM-BELAGAVI-FORT",
        "VEN-BGM-KAMALA-BASADI",
        "VEN-BGM-MELANGE-THE-FERN",
        "VEN-BGM-NIYAAZ-KHADE-BAZAR",
        "VEN-BGM-KAVA-FAIRFIELD",
        "VEN-BGM-FORT-CAFFE-CIBUS",
        "VEN-BGM-KIOSK-KAFFEE-HINDWADI",
        "VEN-BGM-CAFE-COFFEE-DAY-SADASHIVA",
        "VEN-BGM-ISKCON-TEMPLE",
        "VEN-BGM-MILITARY-MAHADEV-TEMPLE",
    }
    assert "VEN-BGM-GODACHINMALKI-FALLS" not in ids_10km
    assert "VEN-BGM-GOKAK-FALLS" not in ids_10km
    assert "VEN-BGM-KITTUR-FORT" not in ids_10km
    assert "VEN-BGM-RAJHANSGAD-FORT" not in ids_10km
    assert "VEN-BGM-KAPILESHWARA-TEMPLE" not in ids_10km
    assert "VEN-BGM-GAMEBREW-TILAKWADI" not in ids_10km
    for rec in within_10km.recommendations:
        assert rec.distance_km is not None and rec.distance_km <= 10.0
        assert rec.distance_type == "straight_line_haversine"
        assert rec.score_breakdown["distance_weather"] > 0.0

    # Unverified venue coordinates also fail Case A when verified user origin is supplied
    unverified_coord_venue = _make_real_venue(
        venue_id="VEN-BGM-UNVERIFIED-PIN",
        coordinates=Coordinates(latitude=15.8584, longitude=74.5242, is_verified=False),
        weather_suitability=None,
        estimated_visit_duration_minutes=None,
    )
    svc_unverified = VenueRecommendationService(
        dataset=VenueDataset(
            venues=[unverified_coord_venue],
            offerings=[],
            offerings_by_venue={unverified_coord_venue.id: []},
        )
    )
    assert (
        svc_unverified.recommend(
            VenueRecommendationRequest(
                location="Belagavi Fort",
                coordinates=origin_belagavi,
                available_time_minutes=120,
                budget=Decimal("500"),
                group_size=2,
                max_distance_km=10.0,
                include_unknown_prices=True,
            )
        ).total_matches
        == 0
    )

    # Case B (no origin coordinates supplied):
    # - Kapileshwara Temple (unmapped) remains eligible when other filters allow,
    #   with distance unavailable, explicit explanation, and 0.0 distance points.
    no_origin_resp = svc.recommend(
        VenueRecommendationRequest(
            location="Belagavi District",
            coordinates=None,
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=2,
            include_unknown_prices=True,
        )
    )
    by_id = {rec.venue.id: rec for rec in no_origin_resp.recommendations}
    assert "VEN-BGM-KAPILESHWARA-TEMPLE" in by_id
    kapileshwara_rec = by_id["VEN-BGM-KAPILESHWARA-TEMPLE"]
    assert kapileshwara_rec.distance_km is None
    assert kapileshwara_rec.distance_type == "unavailable"
    assert kapileshwara_rec.score_breakdown["distance_weather"] == 0.0  # 0.0 distance + 0.0 unknown weather
    assert any("geographic distance could not be verified" in r.lower() for r in kapileshwara_rec.suitability_reasons)


def test_stage_9e1_hours_operational_status_and_response_message_provenance() -> None:
    """
    Verify verified/unverified/unknown opening-hours messages, operational-status warnings,
    sample vs real-world vs mixed response messages, closures, and unknown conditional flags.
    """
    belagavi_ds = load_real_world_venues_and_offerings(DEFAULT_BELAGAVI_DATASET_PATH)
    svc_real = VenueRecommendationService(dataset=belagavi_ds)

    real_resp = svc_real.recommend(
        VenueRecommendationRequest(
            location="Belagavi District",
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=2,
            include_unknown_prices=True,
        )
    )
    assert real_resp.contains_sample_data is False
    assert "real-world venue match" in real_resp.message.lower()
    assert "sample" not in real_resp.message.lower()

    by_id = {rec.venue.id: rec for rec in real_resp.recommendations}

    # Verified opening hours (Kamala Basadi): preserves Sunday-closure text, not labelled sample/unverified
    kamala = by_id["VEN-BGM-KAMALA-BASADI"]
    assert kamala.opening_hours_verified_live is False
    assert any(
        "verified from cited provenance" in r.lower()
        and "closed on sundays" in r.lower()
        and "real-time open/closed status is not verified" in r.lower()
        for r in kamala.suitability_reasons
    )
    assert not any("sample/unverified" in r.lower() for r in kamala.suitability_reasons)

    # Unknown opening hours (Belagavi Fort): explicitly labelled unknown
    fort = by_id["VEN-BGM-BELAGAVI-FORT"]
    assert any("opening hours are unknown" in r.lower() for r in fort.suitability_reasons)

    # Unknown operational status + unknown duration & unknown price safeguards preserved on all 4 unknown-entry venues
    for uid in ("VEN-BGM-BELAGAVI-FORT", "VEN-BGM-KITTUR-FORT", "VEN-BGM-KAMALA-BASADI", "VEN-BGM-GODACHINMALKI-FALLS"):
        rec = by_id[uid]
        assert any(
            "operational status is unknown" in r.lower() and "has not been confirmed" in r.lower()
            for r in rec.suitability_reasons
        )
        assert rec.total_selected_duration_minutes is None
        assert rec.time_fit_status == "conditional_activity_only"
        assert rec.cost_breakdown.is_final_total_confirmed is False
        assert rec.cost_breakdown.venue_entry_group_cost is None
        assert rec.cost_breakdown.venue_entry_per_person_cost is None

    # Unverified opening hours & known temporary closure on real-world venues
    unverified_hours_venue = _make_real_venue(
        venue_id="VEN-BGM-UNVER-HOURS",
        opening_hours=OpeningHoursInfo(
            schedule_text="10:00 AM - 06:00 PM",
            verification_status=VerificationStatus.UNVERIFIED,
        ),
        weather_suitability=None,
        estimated_visit_duration_minutes=None,
    )
    closed_real_venue = _make_real_venue(
        venue_id="VEN-BGM-TEMP-CLOSED",
        operational_status=OperationalStatusInfo(
            status="temporarily_closed",
            verification_status=VerificationStatus.VERIFIED,
            reason="Restoration work",
            sources=[_make_source()],
            last_verified_at=_utc_now(),
        ),
        weather_suitability=None,
        estimated_visit_duration_minutes=None,
    )
    svc_unver = VenueRecommendationService(
        dataset=VenueDataset(
            venues=[unverified_hours_venue, closed_real_venue],
            offerings=[],
            offerings_by_venue={unverified_hours_venue.id: [], closed_real_venue.id: []},
        )
    )
    unver_resp = svc_unver.recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            available_time_minutes=120,
            budget=Decimal("500"),
            group_size=2,
            include_unknown_prices=True,
        )
    )
    assert unver_resp.total_matches == 1
    assert unver_resp.recommendations[0].venue.id == unverified_hours_venue.id
    assert any(
        "opening hours (10:00 am - 06:00 pm) are unverified" in r.lower()
        for r in unver_resp.recommendations[0].suitability_reasons
    )

    # Sample dataset preserves sample wording; mixed dataset reports mixed wording
    sample_ds = load_combined_sample_venue_dataset()
    sample_resp = VenueRecommendationService(dataset=sample_ds).recommend(
        VenueRecommendationRequest(
            location="Sample City",
            available_time_minutes=180,
            budget=Decimal("1000"),
            group_size=2,
            include_unknown_prices=True,
        )
    )
    assert sample_resp.contains_sample_data is True
    assert "conditional sample venue match" in sample_resp.message.lower()

    mixed_ds = VenueDataset(
        venues=[belagavi_ds.venues[0], sample_ds.venues[0]],
        offerings=[],
        offerings_by_venue={belagavi_ds.venues[0].id: [], sample_ds.venues[0].id: []},
    )
    mixed_resp = VenueRecommendationService(dataset=mixed_ds).recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=2,
            include_unknown_prices=True,
        )
    )
    assert mixed_resp.contains_sample_data is True
    assert "mixed sample and real-world" in mixed_resp.message.lower()


def test_stage_9g1_gaming_offering_types_pricing_and_enum_compatibility() -> None:
    """Verify Stage 9G.1 OfferingType additions, enum backward compatibility, and GAMEBREW pricing."""
    # Existing enum members remain preserved alongside the four Stage 9G.1 additions
    expected_members = {
        "entry",
        "food",
        "board_games",
        "horse_riding",
        "go_karting",
        "kayaking",
        "climbing",
        "cycling",
        "pc_gaming",
        "console_gaming",
        "sim_racing",
        "billiards_pool",
        "workshop",
        "guided_tour",
        "show_exhibit",
    }
    assert {member.value for member in OfferingType} == expected_members

    belagavi_ds = load_real_world_venues_and_offerings(DEFAULT_BELAGAVI_DATASET_PATH)
    svc = VenueRecommendationService(dataset=belagavi_ds)

    expected_hourly_totals = {
        "OFF-BGM-GAMEBREW-PC-GAMING": (Decimal("180.00"), Decimal("90.00")),
        "OFF-BGM-GAMEBREW-PS5-ROOM": (Decimal("150.00"), Decimal("75.00")),
        "OFF-BGM-GAMEBREW-SIM-RACING": (Decimal("400.00"), Decimal("200.00")),
        "OFF-BGM-GAMEBREW-POOL-TABLE": (Decimal("200.00"), Decimal("100.00")),
    }
    for offering_id, (expected_group, expected_pp) in expected_hourly_totals.items():
        resp = svc.recommend(
            VenueRecommendationRequest(
                location="Tilakwadi, Belagavi",
                available_time_minutes=120,
                budget=Decimal("300.00"),
                group_size=2,
                preferred_categories=[DiscoveryCategory.ADVENTURE_AND_FUN],
                selected_offering_ids=[offering_id],
                include_unknown_prices=True,
            )
        )
        assert resp.total_matches == 1
        rec = resp.recommendations[0]
        assert rec.venue.id == "VEN-BGM-GAMEBREW-TILAKWADI"
        assert rec.primary_offering is not None
        assert rec.primary_offering.offering.id == offering_id
        assert rec.cost_breakdown.selected_offerings_group_cost == expected_group
        assert rec.cost_breakdown.total_group_cost == expected_group
        assert rec.cost_breakdown.total_per_person_cost == expected_pp
        # Venue entry charge is unknown -> total cannot be marked confirmed
        assert rec.cost_breakdown.venue_entry_price_known is False
        assert rec.cost_breakdown.is_final_total_confirmed is False
        assert rec.cost_breakdown.budget_fit_status == "conditional_partial_known_only"
        # Optional offerings stay excluded from billed totals
        assert len(rec.optional_offerings) == 3

    # PS5 Private Room extra-controller caveat stays explicit without being omitted or invented
    ps5_rec = svc.recommend(
        VenueRecommendationRequest(
            location="Tilakwadi, Belagavi",
            available_time_minutes=120,
            budget=Decimal("300.00"),
            group_size=3,
            preferred_categories=[DiscoveryCategory.ADVENTURE_AND_FUN],
            selected_offering_ids=["OFF-BGM-GAMEBREW-PS5-ROOM"],
            include_unknown_prices=True,
        )
    ).recommendations[0]
    assert ps5_rec.venue.id == "VEN-BGM-GAMEBREW-TILAKWADI"
    assert ps5_rec.primary_offering is not None
    assert ps5_rec.cost_breakdown.total_group_cost == Decimal("150.00")
    assert ps5_rec.cost_breakdown.total_per_person_cost == Decimal("50.00")
    assert "does not include optional extra controller" in (
        ps5_rec.primary_offering.offering.price_info.price_note or ""
    ).lower()
