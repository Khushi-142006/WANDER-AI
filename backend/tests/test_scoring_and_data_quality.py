"""Stage 12 tests for Priority 1 Scoring Model and Priority 2 Belagavi Data Quality."""

from decimal import Decimal
import json

from fastapi.testclient import TestClient
import httpx

from data.venue_loader import load_real_world_venues_and_offerings
from models.schemas import (
    Coordinates,
    PricingUnit,
    SourceType,
    VenueFacilityFilters,
    VenueRecommendationRequest,
    VerificationStatus,
)
from services.config import ExternalServicesConfig
from services.location_service import LocationService, OpenRouteServiceProvider
from services.venue_recommendation_service import VenueRecommendationService


def _mock_ors_provider(handler) -> OpenRouteServiceProvider:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return OpenRouteServiceProvider(http_client=client)


def test_waterfall_query_eliminates_16_5_collapse_and_ranks_tiers_properly(
    isolated_unconfigured_env: None,
) -> None:
    """
    Verify 'waterfalls' query no longer collapses fallback scores to 16.5/100 and strictly ranks:
    direct_match (Gokak, Godachinmalki) > related_match (dams/wildlife) > general_fallback (forts/cafes).
    """
    ds = load_real_world_venues_and_offerings()
    svc = VenueRecommendationService(dataset=ds)

    resp = svc.recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=4,
            interests=["waterfalls"],
            include_unknown_prices=True,
        )
    )
    assert resp.total_matches == 36

    tier_order = {"direct_match": 0, "related_match": 1, "no_preferences_neutral": 2, "general_fallback": 3}
    tiers = [tier_order[rec.interest_match_type] for rec in resp.recommendations]
    assert tiers == sorted(tiers)

    by_id = {rec.venue.id: rec for rec in resp.recommendations}
    assert by_id["VEN-BGM-GOKAK-FALLS"].interest_match_type == "direct_match"
    assert by_id["VEN-BGM-GODACHINMALKI-FALLS"].interest_match_type == "direct_match"
    assert by_id["VEN-BGM-GOKAK-FALLS"].match_score > by_id["VEN-BGM-GODACHINMALKI-FALLS"].match_score

    # Unrelated nature venues (dams/sanctuaries) and cafes must NOT falsely match 'waterfalls'
    for non_waterfall_id in (
        "VEN-BGM-RAKKASKOP",
        "VEN-BGM-NAVILUTIRTHA-DAM",
        "VEN-BGM-BHIMGAD-WLS",
        "VEN-BGM-FORT-CAFFE-CIBUS",
        "VEN-BGM-CAFE-COFFEE-DAY-SADASHIVA",
        "VEN-BGM-NIYAAZ-KHADE-BAZAR",
    ):
        assert by_id[non_waterfall_id].interest_match_type == "general_fallback"
        assert by_id[non_waterfall_id].score_breakdown["interests"] == 0.0
        assert by_id[non_waterfall_id].match_score != 16.5

    distinct_scores = {rec.match_score for rec in resp.recommendations}
    assert len(distinct_scores) >= 4
    for rec in resp.recommendations:
        assert 0.0 <= rec.match_score <= 100.0
        expected_sum = round(min(100.0, sum(rec.score_breakdown.values())), 2)
        assert rec.match_score == expected_sum


def test_surprise_me_preserves_direct_and_related_match_priority(
    isolated_unconfigured_env: None,
) -> None:
    """Surprise Me promotes category diversity inside tiers without putting cafes ahead of waterfalls."""
    ds = load_real_world_venues_and_offerings()
    svc = VenueRecommendationService(dataset=ds)

    resp = svc.recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=2,
            interests=["waterfalls"],
            surprise_me=True,
            include_unknown_prices=True,
        )
    )
    assert resp.recommendations[0].interest_match_type == "direct_match"
    assert resp.recommendations[1].interest_match_type == "direct_match"
    first_fallback_idx = next(
        idx for idx, rec in enumerate(resp.recommendations) if rec.interest_match_type == "general_fallback"
    )
    assert first_fallback_idx == 16


def test_data_confidence_metrics_and_facility_zero_default_padding(
    isolated_unconfigured_env: None,
) -> None:
    """Verify separate data_confidence_score/level and zero facilities points when unfiltered."""
    ds = load_real_world_venues_and_offerings()
    svc = VenueRecommendationService(dataset=ds)

    unfiltered = svc.recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=2,
            include_unknown_prices=True,
        )
    )
    by_id = {rec.venue.id: rec for rec in unfiltered.recommendations}

    for rec in unfiltered.recommendations:
        assert rec.score_breakdown["facilities"] == 0.0

    # Gokak Falls: verified coords (25) + verified free entry (25) + verified hours (20) = 70.0 -> high
    gokak = by_id["VEN-BGM-GOKAK-FALLS"]
    assert gokak.data_confidence_level == "high"
    assert gokak.data_confidence_score >= 70.0
    assert "Verified geographic coordinates" in gokak.verified_facts
    assert "Verified entry/offering pricing" in gokak.verified_facts

    # Fort Caffe Cibus: verified coords (25) + verified Swiggy hours (20) + 2 verified facilities (6) = 51.0 -> medium
    cibus = by_id["VEN-BGM-FORT-CAFFE-CIBUS"]
    assert cibus.data_confidence_level == "medium"
    assert 40.0 <= cibus.data_confidence_score < 70.0

    # Kapileshwara Temple: missing coords + unknown entry + unknown hours -> 0.0 -> low
    kapil = by_id["VEN-BGM-KAPILESHWARA-TEMPLE"]
    assert kapil.data_confidence_level == "low"
    assert kapil.data_confidence_score < 40.0
    assert "Coordinates missing or unverified" in kapil.unknown_or_unverified_facts

    # Active facility filter awards 5.0/5 when satisfied
    wifi_filtered = svc.recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=2,
            facility_filters=VenueFacilityFilters(wifi_available=True),
            include_unknown_prices=True,
        )
    )
    assert wifi_filtered.total_matches >= 3
    for rec in wifi_filtered.recommendations:
        assert rec.score_breakdown["facilities"] == 5.0


def test_opening_hours_and_ors_distance_differentiate_scores() -> None:
    """Verify published opening hours and ORS road distance contribute cleanly to score_breakdown."""
    ds = load_real_world_venues_and_offerings()
    tilakwadi = Coordinates(latitude=15.8497, longitude=74.4977, is_verified=True)

    def ors_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        coords = body["coordinates"]
        # Kiosk Kaffee (Hindwadi ~15.833) is closest ~2 km; Cafe Coffee Day (~15.885) ~6.5 km
        if any(abs(pt[1] - 15.83284531) < 0.01 for pt in coords):
            return httpx.Response(200, json={"routes": [{"summary": {"distance": 2000.0, "duration": 360.0}}]})
        return httpx.Response(200, json={"routes": [{"summary": {"distance": 6500.0, "duration": 900.0}}]})

    svc = VenueRecommendationService(
        dataset=ds,
        location_service=LocationService(
            ExternalServicesConfig(None, None, None, None, "test-ors-key"),
            _mock_ors_provider(ors_handler),
        ),
    )

    within_hours = svc.recommend(
        VenueRecommendationRequest(
            location="Tilakwadi, Belagavi",
            coordinates=tilakwadi,
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=2,
            interests=["coffee"],
            departure_time="2026-12-17T09:00:00+05:30",
            max_distance_km=10.0,
            include_unknown_prices=True,
        )
    )
    by_id = {rec.venue.id: rec for rec in within_hours.recommendations}
    kiosk = by_id["VEN-BGM-KIOSK-KAFFEE-HINDWADI"]
    ccd = by_id["VEN-BGM-CAFE-COFFEE-DAY-SADASHIVA"]
    assert kiosk.published_hours_status == "within_published_hours"
    assert kiosk.score_breakdown["opening_hours"] == 10.0
    assert kiosk.score_breakdown["distance_weather"] > ccd.score_breakdown["distance_weather"]
    assert kiosk.match_score > ccd.match_score

    # Late morning check before Fort Caffe Cibus 10:30 AM opening yields lower opening_hours points (4.0)
    early_morning = svc.recommend(
        VenueRecommendationRequest(
            location="Tilakwadi, Belagavi",
            coordinates=tilakwadi,
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=2,
            interests=["coffee"],
            departure_time="2026-12-17T08:30:00+05:30",
            max_distance_km=10.0,
            include_unknown_prices=True,
        )
    )
    cibus_early = next(
        rec for rec in early_morning.recommendations if rec.venue.id == "VEN-BGM-FORT-CAFFE-CIBUS"
    )
    assert cibus_early.published_hours_status == "before_opening"
    assert cibus_early.score_breakdown["opening_hours"] == 4.0


def test_enriched_belagavi_dataset_provenance_and_unknown_preservation() -> None:
    """Verify enriched Belagavi dataset holds 32/36 coords, 10/36 hours, and honest unknown pricing."""
    ds = load_real_world_venues_and_offerings()
    assert len(ds.venues) == 36
    assert len(ds.offerings) == 4

    mapped = [v for v in ds.venues if v.coordinates is not None]
    scheduled = [v for v in ds.venues if v.opening_hours.verification_status == VerificationStatus.VERIFIED]
    known_entry = [v for v in ds.venues if v.entry_charge.pricing_unit != PricingUnit.UNKNOWN]

    assert len(mapped) == 32
    assert len(scheduled) == 10
    assert {v.id for v in known_entry} == {"VEN-BGM-GOKAK-FALLS", "VEN-BGM-SOGAL-FALLS"}

    for v in mapped:
        assert v.coordinates.is_verified is True
        assert v.coordinates.last_verified_at is not None
        assert len(v.coordinates.sources) >= 1
        assert all(src.source_type != SourceType.SAMPLE_DEMO for src in v.coordinates.sources)
        assert all((src.source_url or "").startswith("https://") for src in v.coordinates.sources)


def test_http_endpoints_expose_confidence_and_preserve_sample_isolation(
    client: TestClient,
    isolated_unconfigured_env: None,
) -> None:
    """Integration check for new scoring and confidence fields across both endpoints."""
    belagavi_resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Belagavi",
            "available_time_minutes": 180,
            "budget": "500.00",
            "group_size": 4,
            "interests": ["waterfalls"],
            "include_unknown_prices": True,
        },
    )
    assert belagavi_resp.status_code == 200
    payload = belagavi_resp.json()
    assert payload["contains_sample_data"] is False
    first = payload["recommendations"][0]
    assert first["venue"]["id"] == "VEN-BGM-GOKAK-FALLS"
    assert first["interest_match_type"] == "direct_match"
    assert first["data_confidence_level"] in ("high", "medium", "low")
    assert isinstance(first["verified_facts"], list)
    assert isinstance(first["unknown_or_unverified_facts"], list)
    assert "opening_hours" in first["score_breakdown"]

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
    sample_data = sample_resp.json()
    assert sample_data["contains_sample_data"] is True
    assert all(rec["venue"]["is_sample_data"] is True for rec in sample_data["recommendations"])
