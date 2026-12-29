"""Stage 9F tests for the isolated POST /belagavi-preview-recommendations endpoint."""

from fastapi.testclient import TestClient

from data.venue_loader import VenueDataset, load_real_world_venues_and_offerings
from models.schemas import (
    Coordinates,
    DiscoveryCategory,
    PlaceType,
    PriceInfo,
    PricingUnit,
    Venue,
    WeatherCondition,
)
import routes.belagavi_preview as belagavi_preview_route
from services.location_service import haversine_km


def test_belagavi_preview_returns_only_real_world_records_and_no_invented_offerings(
    client: TestClient,
    isolated_unconfigured_env: None,
) -> None:
    """Preview returns only current validated real-world records without fabricating offerings."""
    dataset = load_real_world_venues_and_offerings()
    dataset_by_id = {venue.id: venue for venue in dataset.venues}

    resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Belagavi District",
            "available_time_minutes": 180,
            "budget": "500.00",
            "group_size": 2,
            "include_unknown_prices": True,
        },
    )
    assert resp.status_code == 200
    payload = resp.json()

    assert payload["contains_sample_data"] is False
    assert "real-world belagavi preview" in payload["message"].lower()
    assert "not a production-confirmed itinerary" in payload["message"].lower()
    assert "radius filtering (max_distance_km=15.0 km) could not be performed" in payload["message"].lower()

    returned_ids = {rec["venue"]["id"] for rec in payload["recommendations"]}
    assert returned_ids == set(dataset_by_id.keys())
    assert payload["total_matches"] == len(dataset.venues)

    for rec in payload["recommendations"]:
        venue_id = rec["venue"]["id"]
        curated_venue = dataset_by_id[venue_id]
        curated_offerings = dataset.offerings_by_venue.get(venue_id, [])
        curated_offering_ids = {off.id for off in curated_offerings}

        assert rec["venue"]["is_sample_data"] is False
        assert rec["opening_hours_verified_live"] is False
        assert rec["time_fit_status"] == "conditional_activity_only"
        assert rec["travel_time_status"] == "unavailable"
        assert rec["score_breakdown"]["time_fit"] == 0.0
        assert any(
            "operational status is unknown" in reason.lower()
            for reason in rec["suitability_reasons"]
        )
        if curated_venue.coordinates is None:
            assert any(
                "max_distance_km radius filtering could not be performed" in reason.lower()
                for reason in rec["suitability_reasons"]
            )

        if not curated_offerings:
            assert rec["recommendation_mode"] == "venue_only"
            assert rec["primary_offering"] is None
            assert rec["mandatory_offerings"] == []
            assert rec["selected_offerings"] == []
            assert rec["optional_offerings"] == []
        else:
            returned_offering_ids: set[str] = set()
            if rec["primary_offering"] is not None:
                returned_offering_ids.add(rec["primary_offering"]["offering"]["id"])
            for group_key in ("mandatory_offerings", "selected_offerings", "optional_offerings"):
                for item in rec[group_key]:
                    returned_offering_ids.add(item["offering"]["id"])
                    assert item["offering"]["is_sample_data"] is False
                    assert item["offering"]["availability"]["status"] == "unknown"
            assert returned_offering_ids <= curated_offering_ids
            assert len(returned_offering_ids) > 0


def test_belagavi_preview_empty_and_invalid_datasets_fail_without_sample_fallback(
    client: TestClient,
    monkeypatch,
) -> None:
    """Empty or invalid real-world dataset must return an explicit HTTP error, never sample data."""
    monkeypatch.setattr(
        belagavi_preview_route,
        "load_real_world_venues_and_offerings",
        lambda: VenueDataset(venues=[], offerings=[], offerings_by_venue={}),
    )
    empty_resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Belagavi District",
            "available_time_minutes": 120,
            "budget": "500",
            "group_size": 2,
        },
    )
    assert empty_resp.status_code == 503
    assert "sample fallback is disabled" in empty_resp.json()["detail"].lower()

    def _raise_invalid() -> VenueDataset:
        raise ValueError("Corrupt real-world venue entry")

    monkeypatch.setattr(
        belagavi_preview_route,
        "load_real_world_venues_and_offerings",
        _raise_invalid,
    )
    invalid_resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Belagavi District",
            "available_time_minutes": 120,
            "budget": "500",
            "group_size": 2,
        },
    )
    assert invalid_resp.status_code == 500
    assert "failed validation or loading" in invalid_resp.json()["detail"].lower()

    sample_venue = Venue(
        id="VEN-SAMPLE-SNEAK",
        name="Sneaky Sample Venue",
        place_type=PlaceType.HERITAGE_SITE,
        discovery_categories=[DiscoveryCategory.NATURE_AND_TOURIST],
        description="Sample venue that must never leak into real-world preview.",
        location="Sample City",
        indoor_outdoor="outdoor",
        weather_suitability=[WeatherCondition.SUNNY],
        entry_charge=PriceInfo(pricing_unit=PricingUnit.UNKNOWN),
        supports_standalone_visit=True,
        estimated_visit_duration_minutes=45,
        is_sample_data=True,
    )
    monkeypatch.setattr(
        belagavi_preview_route,
        "load_real_world_venues_and_offerings",
        lambda: VenueDataset(
            venues=[sample_venue],
            offerings=[],
            offerings_by_venue={sample_venue.id: []},
        ),
    )
    sneak_resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Belagavi District",
            "available_time_minutes": 120,
            "budget": "500",
            "group_size": 2,
            "include_unknown_prices": True,
        },
    )
    assert sneak_resp.status_code == 500
    assert "cannot contain sample records" in sneak_resp.json()["detail"].lower()


def test_existing_venue_recommendations_remains_sample_only(
    client: TestClient,
    isolated_unconfigured_env: None,
) -> None:
    """Existing POST /venue-recommendations stays sample-only and exposes OpenAPI path for preview."""
    sample_resp = client.post(
        "/venue-recommendations",
        json={
            "location": "Sample City",
            "available_time_minutes": 180,
            "budget": "1000.00",
            "group_size": 2,
            "surprise_me": True,
        },
    )
    assert sample_resp.status_code == 200
    data = sample_resp.json()
    assert data["contains_sample_data"] is True
    assert data["total_matches"] > 0
    assert all(rec["venue"]["is_sample_data"] is True for rec in data["recommendations"])
    assert all(not rec["venue"]["id"].startswith("VEN-BGM-") for rec in data["recommendations"])

    openapi_paths = client.get("/openapi.json").json()["paths"]
    assert "/venue-recommendations" in openapi_paths
    assert "/belagavi-preview-recommendations" in openapi_paths


def test_belagavi_preview_unknown_price_hours_weather_facilities_and_distance_safeguards(
    client: TestClient,
    isolated_unconfigured_env: None,
) -> None:
    """Verify preview enforces durable unknown-data, facility, weather, and radius safeguards."""
    dataset = load_real_world_venues_and_offerings()
    dataset_by_id = {venue.id: venue for venue in dataset.venues}
    known_entry_ids = {
        v.id for v in dataset.venues if v.entry_charge.pricing_unit != PricingUnit.UNKNOWN
    }
    unknown_entry_ids = {
        v.id for v in dataset.venues if v.entry_charge.pricing_unit == PricingUnit.UNKNOWN
    }

    # 1. include_unknown_prices=False excludes all venues with unknown entry prices
    known_price_only = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Belagavi District",
            "available_time_minutes": 180,
            "budget": "500.00",
            "group_size": 2,
            "include_unknown_prices": False,
        },
    )
    assert known_price_only.status_code == 200
    known_data = known_price_only.json()
    known_returned_ids = {rec["venue"]["id"] for rec in known_data["recommendations"]}
    assert known_returned_ids == known_entry_ids
    assert known_returned_ids.isdisjoint(unknown_entry_ids)
    assert "VEN-BGM-GOKAK-FALLS" in known_returned_ids
    for rec in known_data["recommendations"]:
        assert rec["cost_breakdown"]["venue_entry_price_known"] is True
        if dataset_by_id[rec["venue"]["id"]].entry_charge.pricing_unit == PricingUnit.FREE:
            assert rec["cost_breakdown"]["venue_entry_group_cost"] == "0.00"
    if unknown_entry_ids:
        assert "unknown entry prices" in known_data["message"].lower()

    # 2. Unknown prices stay explicitly unknown (never represented as free) & hours/duration/distance stay honest
    with_unknown = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Belagavi District",
            "available_time_minutes": 180,
            "budget": "500.00",
            "group_size": 2,
            "include_unknown_prices": True,
        },
    ).json()
    by_id = {rec["venue"]["id"]: rec for rec in with_unknown["recommendations"]}
    for unknown_id in unknown_entry_ids:
        cb = by_id[unknown_id]["cost_breakdown"]
        assert cb["venue_entry_price_known"] is False
        assert cb["venue_entry_group_cost"] is None
        assert cb["venue_entry_per_person_cost"] is None
        assert cb["has_unknown_price_component"] is True
        assert cb["is_final_total_confirmed"] is False
        assert cb["budget_fit_status"] == "conditional_partial_known_only"

    for venue in dataset.venues:
        rec = by_id[venue.id]
        if venue.opening_hours.schedule_text is None:
            assert any("opening hours are unknown" in r.lower() for r in rec["suitability_reasons"])
        if venue.estimated_visit_duration_minutes is None and not dataset.offerings_by_venue.get(venue.id):
            assert rec["total_selected_duration_minutes"] is None
        if venue.coordinates is None:
            assert rec["distance_km"] is None
            assert rec["distance_type"] == "unavailable"
            assert rec["score_breakdown"]["distance_weather"] == 0.0

    # 3. Unknown weather suitability is NOT excluded under active weather_condition='sunny',
    #    but remains explicitly uncertain (0.0/5 weather pts, weather_data_status='unavailable',
    #    never fabricated as weather-suitable).
    expected_sunny_retained_ids = {
        v.id
        for v in dataset.venues
        if v.weather_suitability is None
        or (WeatherCondition.SUNNY in v.weather_suitability or WeatherCondition.ANY in v.weather_suitability)
    }
    unknown_weather_ids = {v.id for v in dataset.venues if v.weather_suitability is None}
    sunny_resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Belagavi District",
            "available_time_minutes": 180,
            "budget": "500.00",
            "group_size": 2,
            "weather_condition": "sunny",
            "include_unknown_prices": True,
        },
    )
    assert sunny_resp.status_code == 200
    sunny_payload = sunny_resp.json()
    sunny_ids = {rec["venue"]["id"] for rec in sunny_payload["recommendations"]}
    assert sunny_ids == expected_sunny_retained_ids
    for rec in sunny_payload["recommendations"]:
        if rec["venue"]["id"] in unknown_weather_ids:
            assert rec["venue"]["weather_suitability"] is None
            assert rec["weather_data_status"] == "unavailable"
            assert rec["score_breakdown"]["distance_weather"] == 0.0
            assert "Weather suitability unknown" in rec["unknown_or_unverified_facts"]
            assert any("weather suitability is unknown" in r.lower() for r in rec["suitability_reasons"])
    if unknown_weather_ids:
        assert "unknown for" in sunny_payload["message"].lower()
        assert "0/5 weather points" in sunny_payload["message"].lower()

    # 4. Positive parking filter matches ONLY verified parking_available=True (never unknown)
    verified_parking_ids = {
        v.id for v in dataset.venues if v.facilities.parking_available.available is True
    }
    unknown_parking_ids = {
        v.id for v in dataset.venues if v.facilities.parking_available.available is None
    }
    fac_resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Belagavi District",
            "available_time_minutes": 180,
            "budget": "500.00",
            "group_size": 2,
            "facility_filters": {"parking_available": True},
            "include_unknown_prices": True,
        },
    )
    assert fac_resp.status_code == 200
    fac_ids = {rec["venue"]["id"] for rec in fac_resp.json()["recommendations"]}
    assert fac_ids == verified_parking_ids
    assert fac_ids.isdisjoint(unknown_parking_ids)
    assert "requested facility filters" in fac_resp.json()["message"].lower()

    # 5. Verified origin + max_distance_km=10 excludes missing/unverified/distant coordinates
    origin = Coordinates(latitude=15.8584, longitude=74.5242, is_verified=True)
    expected_within_10km = {
        v.id
        for v in dataset.venues
        if v.coordinates is not None
        and v.coordinates.is_verified
        and haversine_km(origin, v.coordinates) <= 10.0
    }
    missing_coord_ids = {
        v.id for v in dataset.venues if v.coordinates is None or not v.coordinates.is_verified
    }
    radius_resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Belagavi Fort",
            "coordinates": {"latitude": 15.8584, "longitude": 74.5242, "is_verified": True},
            "available_time_minutes": 180,
            "budget": "500.00",
            "group_size": 2,
            "max_distance_km": 10.0,
            "include_unknown_prices": True,
        },
    )
    assert radius_resp.status_code == 200
    rad_data = radius_resp.json()
    rad_ids = {rec["venue"]["id"] for rec in rad_data["recommendations"]}
    assert rad_ids == expected_within_10km
    assert rad_ids.isdisjoint(missing_coord_ids)
    for rec in rad_data["recommendations"]:
        assert rec["distance_km"] is not None and rec["distance_km"] <= 10.0
        assert rec["distance_type"] == "straight_line_haversine"
    assert "missing or unverified coordinates" in rad_data["message"].lower()


def test_belagavi_preview_out_of_scope_location_returns_zero_without_forcing_results(
    client: TestClient,
    isolated_unconfigured_env: None,
) -> None:
    """Queries outside Belagavi scope (without verified coords) must not force Belagavi venues."""
    for outside_location in ("Bengaluru", "Waterfalls", "Mumbai"):
        resp = client.post(
            "/belagavi-preview-recommendations",
            json={
                "location": outside_location,
                "available_time_minutes": 180,
                "budget": "500.00",
                "group_size": 2,
                "include_unknown_prices": True,
            },
        )
        assert resp.status_code == 200
        payload = resp.json()
        assert payload["total_matches"] == 0
        assert payload["recommendations"] == []
        assert payload["contains_sample_data"] is False
        assert "belagavi district only" in payload["message"].lower()
        assert "not currently available" in payload["message"].lower()

    # Valid Belagavi locality continues returning real-world Belagavi matches
    tilakwadi_resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Tilakwadi",
            "available_time_minutes": 180,
            "budget": "500.00",
            "group_size": 2,
            "include_unknown_prices": True,
        },
    )
    assert tilakwadi_resp.status_code == 200
    assert tilakwadi_resp.json()["total_matches"] > 0

    # Invalid selected_offering_ids still rejected cleanly with HTTP 422
    bad_off_resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Bengaluru",
            "available_time_minutes": 180,
            "budget": "500.00",
            "group_size": 2,
            "selected_offering_ids": ["NONEXISTENT"],
        },
    )
    assert bad_off_resp.status_code == 422


def test_weather_handling_unknown_verified_unsuitable_and_sample_isolation(
    client: TestClient,
    isolated_unconfigured_env: None,
) -> None:
    """
    Verify safe weather handling across:
    1. All Belagavi venues having weather_suitability=None under concrete weather_condition.
    2. Verified suitable weather (live provider vs user-supplied) boosts only verified matches.
    3. Verified unsuitable venues are strictly excluded.
    4. Missing weather_condition + unavailable WeatherService preserves unknown semantics.
    5. Sample dataset behavior & isolation remain unchanged without fabricated suitability.
    """
    from services.config import ExternalServicesConfig
    from services.venue_recommendation_service import VenueRecommendationService
    from services.weather_service import WeatherLookupResult, WeatherService
    from models.schemas import SourceReference, SourceType, VenueRecommendationRequest, VerificationStatus
    from datetime import datetime, timezone

    # 1. Concrete weather_condition='rainy' on real-world Belagavi dataset (all 36 have weather_suitability=None)
    rainy_real = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Belagavi District",
            "available_time_minutes": 180,
            "budget": "500.00",
            "group_size": 2,
            "weather_condition": "rainy",
            "include_unknown_prices": True,
        },
    )
    assert rainy_real.status_code == 200
    rainy_data = rainy_real.json()
    assert rainy_data["total_matches"] == 36
    assert rainy_data["contains_sample_data"] is False
    assert rainy_data["weather_context"]["status"] == "user_supplied"
    assert rainy_data["weather_context"]["condition"] == "rainy"
    for rec in rainy_data["recommendations"]:
        assert rec["venue"]["weather_suitability"] is None
        assert rec["weather_data_status"] == "unavailable"
        assert rec["score_breakdown"]["distance_weather"] == 0.0
        assert "Weather suitability unknown" in rec["unknown_or_unverified_facts"]
        assert any("weather condition 'rainy' requested" in r.lower() for r in rec["suitability_reasons"])

    # 2 & 3. Controlled dataset with:
    # - verified suitable (SUNNY)
    # - verified unsuitable (RAINY-only when live/user condition is SUNNY)
    # - unknown weather_suitability (None)
    ts = datetime(2026, 12, 24, 10, 0, tzinfo=timezone.utc)
    src = SourceReference(
        source_name="District Portal",
        source_type=SourceType.GOVERNMENT_TOURISM,
        source_url="https://belagavi.nic.in/",
        last_verified_at=ts,
    )
    origin = Coordinates(latitude=15.8584, longitude=74.5242, is_verified=True)
    venue_coords = Coordinates(
        latitude=15.8584,
        longitude=74.5242,
        is_verified=True,
        sources=[src],
        last_verified_at=ts,
    )
    base_kwargs = dict(
        place_type=PlaceType.HERITAGE_SITE,
        discovery_categories=[DiscoveryCategory.NATURE_AND_TOURIST],
        location="Belagavi District",
        coordinates=venue_coords,
        indoor_outdoor="outdoor",
        entry_charge=PriceInfo(
            pricing_unit=PricingUnit.FREE,
            amount="0.00",
            verification_status=VerificationStatus.VERIFIED,
            sources=[src],
            last_verified_at=ts,
        ),
        supports_standalone_visit=True,
        estimated_visit_duration_minutes=None,
        is_sample_data=False,
        verification_status=VerificationStatus.VERIFIED,
        data_source="government_tourism_portals",
        sources=[src],
        last_verified_at=ts,
    )
    v_sunny = Venue(
        id="VEN-BGM-TEST-SUNNY",
        name="Verified Sunny Site",
        description="Verified sunny outdoor attraction in Belagavi.",
        weather_suitability=[WeatherCondition.SUNNY],
        **base_kwargs,
    )
    v_rainy_only = Venue(
        id="VEN-BGM-TEST-RAINY",
        name="Verified Rainy Only Site",
        description="Verified rainy-only attraction in Belagavi.",
        weather_suitability=[WeatherCondition.RAINY],
        **base_kwargs,
    )
    v_unknown = Venue(
        id="VEN-BGM-TEST-UNK",
        name="Unknown Weather Site",
        description="Attraction whose weather suitability is unknown.",
        weather_suitability=None,
        **base_kwargs,
    )
    custom_ds = VenueDataset(
        venues=[v_sunny, v_rainy_only, v_unknown],
        offerings=[],
        offerings_by_venue={v_sunny.id: [], v_rainy_only.id: [], v_unknown.id: []},
    )

    class _SunnyLiveProvider:
        provider_name = "stub_live_weather"

        def fetch_current_weather(self, coordinates: Coordinates, api_key: str) -> WeatherLookupResult:
            return WeatherLookupResult(
                available=True,
                is_live_data=True,
                status="live",
                condition=WeatherCondition.SUNNY,
                temperature_celsius=27.0,
                provider=self.provider_name,
                source="live_api",
                message="Live sunny weather.",
            )

    live_weather_svc = WeatherService(
        config=ExternalServicesConfig("stub_live_weather", "fake-key", None, None),
        provider=_SunnyLiveProvider(),
    )
    svc_live = VenueRecommendationService(dataset=custom_ds, weather_service=live_weather_svc)

    live_resp = svc_live.recommend(
        VenueRecommendationRequest(
            location="Tilakwadi, Belagavi",
            coordinates=origin,
            available_time_minutes=180,
            budget="500",
            group_size=2,
        )
    )
    live_ids = [rec.venue.id for rec in live_resp.recommendations]
    # Unsuitable (v_rainy_only) MUST be excluded; verified suitable (v_sunny) MUST outrank unknown (v_unknown)
    assert v_rainy_only.id not in live_ids
    assert live_ids == [v_sunny.id, v_unknown.id]
    assert live_resp.weather_context.is_live_data is True
    assert live_resp.recommendations[0].weather_data_status == "live_verified"
    # Same coordinates (Haversine max=10.0): verified sunny gets +5.0 (=15.0), unknown weather gets +0.0 (=10.0)
    assert live_resp.recommendations[0].score_breakdown["distance_weather"] == 15.0
    assert live_resp.recommendations[1].venue.weather_suitability is None
    assert live_resp.recommendations[1].weather_data_status == "unavailable"
    assert live_resp.recommendations[1].score_breakdown["distance_weather"] == 10.0

    # 4 & 5. Missing weather information & unconfigured WeatherService -> unknown stays 0/5 and unavailable
    svc_unconfigured = VenueRecommendationService(dataset=custom_ds)
    no_weather_resp = svc_unconfigured.recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            available_time_minutes=180,
            budget="500",
            group_size=2,
        )
    )
    assert no_weather_resp.weather_context.available is False
    assert no_weather_resp.weather_context.status == "unavailable"
    by_id_no_w = {r.venue.id: r for r in no_weather_resp.recommendations}
    assert set(by_id_no_w.keys()) == {v_sunny.id, v_rainy_only.id, v_unknown.id}
    assert by_id_no_w[v_unknown.id].weather_data_status == "unavailable"
    assert by_id_no_w[v_unknown.id].venue.weather_suitability is None
    assert by_id_no_w[v_unknown.id].score_breakdown["distance_weather"] == 0.0

    # 6. Sample dataset behavior (/venue-recommendations) continues excluding verified-unsuitable weather
    sample_rainy = client.post(
        "/venue-recommendations",
        json={
            "location": "Sample City",
            "available_time_minutes": 180,
            "budget": "1000.00",
            "group_size": 2,
            "weather_condition": "rainy",
        },
    ).json()
    sample_ids = {r["venue"]["id"] for r in sample_rainy["recommendations"]}
    assert "VEN-SAMPLE-WF-001" not in sample_ids  # outdoor sunny/cloudy-only excluded under rainy
    assert "VEN-SAMPLE-CAFE-001" in sample_ids
    assert sample_rainy["contains_sample_data"] is True
