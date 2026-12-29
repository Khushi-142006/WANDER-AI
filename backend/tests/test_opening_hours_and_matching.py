"""
Comprehensive regression tests for Task 1 (Opening-Hours Awareness) and
Task 2 (Controlled Waterfall/Plural/Alias Interest Matching & Exclusions).
"""

from datetime import datetime
from decimal import Decimal
import json
from zoneinfo import ZoneInfo

import httpx
import pytest

from data.venue_loader import VenueDataset, load_real_world_venues_and_offerings
from models.schemas import (
    Coordinates,
    VenueRecommendationRequest,
    VerificationStatus,
)
from services.config import ExternalServicesConfig
from services.location_service import LocationService, OpenRouteServiceProvider
from services.opening_hours_service import evaluate_published_opening_hours
from services.venue_recommendation_service import VenueRecommendationService

IST = ZoneInfo("Asia/Kolkata")


def _build_mock_ors(handler) -> OpenRouteServiceProvider:
    return OpenRouteServiceProvider(
        http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )


def test_opening_hours_single_interval_before_during_and_after_closing() -> None:
    """Kittur Fort schedule evaluates before, during, and exact after-closing warning in IST."""
    sched = "09:30 AM - 05:30 PM"

    before = evaluate_published_opening_hours(
        sched, datetime(2026, 12, 16, 8, 45, tzinfo=IST), VerificationStatus.VERIFIED
    )
    assert before.status == "before_opening"
    assert before.warning is not None

    during = evaluate_published_opening_hours(
        sched, datetime(2026, 12, 16, 14, 15, tzinfo=IST), VerificationStatus.VERIFIED
    )
    assert during.status == "within_published_hours"
    assert during.warning is None

    at_close = evaluate_published_opening_hours(
        sched, datetime(2026, 12, 16, 17, 30, tzinfo=IST), VerificationStatus.VERIFIED
    )
    assert at_close.status == "after_closing"
    assert at_close.warning == "Published opening hours indicate estimated arrival is after closing time."

    after = evaluate_published_opening_hours(
        sched, datetime(2026, 12, 16, 19, 0, tzinfo=IST), VerificationStatus.VERIFIED
    )
    assert after.status == "after_closing"
    assert after.warning == "Published opening hours indicate estimated arrival is after closing time."


def test_opening_hours_multiple_intervals_weekdays_and_sunday_closed() -> None:
    """Kamala Basadi schedule handles split intervals and Closed on Sundays."""
    sched = "05:30 AM - 12:00 PM & 04:00 PM - 08:00 PM (Monday to Saturday); Closed on Sundays"

    # Wednesday morning open
    wed_am = evaluate_published_opening_hours(
        sched, datetime(2026, 12, 16, 10, 0, tzinfo=IST), VerificationStatus.VERIFIED
    )
    assert wed_am.status == "within_published_hours"
    assert wed_am.warning is None

    # Wednesday afternoon break (1:30 PM)
    wed_break = evaluate_published_opening_hours(
        sched, datetime(2026, 12, 16, 13, 30, tzinfo=IST), VerificationStatus.VERIFIED
    )
    assert wed_break.status == "during_closed_interval"
    assert wed_break.warning is not None

    # Wednesday evening open (6:00 PM)
    wed_pm = evaluate_published_opening_hours(
        sched, datetime(2026, 12, 16, 18, 0, tzinfo=IST), VerificationStatus.VERIFIED
    )
    assert wed_pm.status == "within_published_hours"

    # Sunday (2026-12-20 is Sunday) closed all day
    sunday = evaluate_published_opening_hours(
        sched, datetime(2026, 12, 20, 10, 0, tzinfo=IST), VerificationStatus.VERIFIED
    )
    assert sunday.status == "closed_on_day"
    assert sunday.warning is not None


def test_opening_hours_weekday_weekend_overnight_and_invalid_schedules() -> None:
    """Cover weekday/weekend rules, overnight day-boundary transitions, and indeterminate inputs."""
    wknd_sched = "Weekends: 10:00 AM - 06:00 PM"
    assert (
        evaluate_published_opening_hours(
            wknd_sched, datetime(2026, 12, 19, 11, 0, tzinfo=IST)  # Saturday
        ).status
        == "within_published_hours"
    )
    assert (
        evaluate_published_opening_hours(
            wknd_sched, datetime(2026, 12, 16, 11, 0, tzinfo=IST)  # Wednesday
        ).status
        == "closed_on_day"
    )

    # Overnight schedule crossing midnight in Asia/Kolkata
    overnight = "Mon-Sat: 08:00 PM - 02:00 AM"
    # Saturday 11:30 PM -> open
    assert (
        evaluate_published_opening_hours(
            overnight, datetime(2026, 12, 19, 23, 30, tzinfo=IST)
        ).status
        == "within_published_hours"
    )
    # Sunday 00:45 AM (spillover from Saturday night, even though Sunday itself isn't listed!) -> open
    assert (
        evaluate_published_opening_hours(
            overnight, datetime(2026, 12, 20, 0, 45, tzinfo=IST)
        ).status
        == "within_published_hours"
    )
    # Sunday 03:00 AM -> closed_on_day
    assert (
        evaluate_published_opening_hours(
            overnight, datetime(2026, 12, 20, 3, 0, tzinfo=IST)
        ).status
        == "closed_on_day"
    )

    # Qualitative, missing, incomplete, and invalid schedules must stay indeterminate
    for bad in (
        None,
        "",
        "Opens around 09:00 AM",
        "25:00 - 26:00",
        "10:00 AM - 10:00 AM",
    ):
        res = evaluate_published_opening_hours(
            bad, datetime(2026, 12, 16, 12, 0, tzinfo=IST)
        )
        assert res.status == "unknown_or_indeterminate"
        assert res.warning is None

    # Descriptive daylight-only schedule evaluates daytime vs nighttime without inventing sunset time
    daylight_sched = "Open during daylight hours; visitors advised to leave before sunset"
    day_res = evaluate_published_opening_hours(
        daylight_sched, datetime(2026, 12, 16, 12, 0, tzinfo=IST)
    )
    assert day_res.status == "within_daylight_guidance"
    assert day_res.warning is None

    night_res = evaluate_published_opening_hours(
        daylight_sched, datetime(2026, 12, 17, 21, 49, tzinfo=IST)
    )
    assert night_res.status == "outside_daylight_guidance"
    assert (
        night_res.warning
        == "Estimated arrival is outside the published daylight visiting guidance. Visiting suitability cannot be confirmed."
    )


def test_opening_hours_integration_after_closing_warning_keeps_trip_eligible() -> None:
    """
    When ORS outbound arrival lands after published closing time, include the exact
    closing warning without marking the venue live-closed or altering time-fit calculations.
    """
    real_ds = load_real_world_venues_and_offerings()
    kittur = next(v for v in real_ds.venues if v.id == "VEN-BGM-KITTUR-FORT")
    origin = Coordinates(latitude=15.8497, longitude=74.4977, is_verified=True)

    def ors_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"routes": [{"summary": {"distance": 42000.0, "duration": 2700.0}}]})  # 45m

    svc = VenueRecommendationService(
        dataset=VenueDataset(venues=[kittur], offerings=[], offerings_by_venue={kittur.id: []}),
        location_service=LocationService(
            ExternalServicesConfig(None, None, None, None, "test-ors-key"),
            _build_mock_ors(ors_handler),
        ),
    )

    # Depart 5:00 PM IST + 45m outbound = 5:45 PM IST arrival (> 5:30 PM closing)
    resp = svc.recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            coordinates=origin,
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=2,
            departure_time="2026-12-16T17:00:00+05:30",
            max_distance_km=60.0,
            include_unknown_prices=True,
        )
    )
    assert resp.total_matches == 1
    rec = resp.recommendations[0]
    assert rec.travel_time_status == "route_estimates_available"
    assert rec.time_fit_status == "travel_fit_user_controlled_stay"
    assert rec.remaining_available_time_minutes == 90  # 180 - (45 + 45)
    assert rec.total_outing_minutes is None
    assert rec.opening_hours_verified_live is False
    assert rec.published_hours_status == "after_closing"
    assert (
        rec.published_hours_warning
        == "Published opening hours indicate estimated arrival is after closing time."
    )


@pytest.mark.parametrize("query_term", ["waterfall", "waterfalls", "falls", "water-falls"])
def test_waterfall_singular_plural_and_alias_matching_without_restrictive_radius(
    query_term: str,
    isolated_unconfigured_env: None,
) -> None:
    """Test A: Without radius restriction, both Gokak and Godachinmalki Falls match directly."""
    real_ds = load_real_world_venues_and_offerings()
    svc = VenueRecommendationService(dataset=real_ds)

    resp = svc.recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            coordinates=None,
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=4,
            interests=[query_term],
            include_unknown_prices=True,
        )
    )
    by_id = {rec.venue.id: rec for rec in resp.recommendations}
    assert by_id["VEN-BGM-GOKAK-FALLS"].interest_match_type == "direct_match"
    assert by_id["VEN-BGM-GOKAK-FALLS"].score_breakdown["interests"] == 30.0
    assert by_id["VEN-BGM-GODACHINMALKI-FALLS"].interest_match_type == "direct_match"
    assert by_id["VEN-BGM-GODACHINMALKI-FALLS"].score_breakdown["interests"] == 30.0

    # Unrelated venues remain general fallback (never falsely claimed as waterfall matches)
    assert by_id["VEN-BGM-BELAGAVI-FORT"].interest_match_type == "general_fallback"
    assert by_id["VEN-BGM-BELAGAVI-FORT"].score_breakdown["interests"] == 0.0
    # Top ranked venues must be waterfalls
    assert resp.recommendations[0].venue.place_type.value == "waterfall"
    assert resp.recommendations[1].venue.place_type.value == "waterfall"
    direct_waterfall_ids = {
        rec.venue.id
        for rec in resp.recommendations
        if rec.interest_match_type == "direct_match"
    }
    assert {"VEN-BGM-GOKAK-FALLS", "VEN-BGM-GODACHINMALKI-FALLS"}.issubset(direct_waterfall_ids)
    assert len(direct_waterfall_ids) == 16


def test_waterfall_15km_radius_from_tilakwadi_reports_exclusions_and_fallback_honestly() -> None:
    """Test B: With 15 km Tilakwadi radius, waterfalls are excluded and reported transparently."""
    real_ds = load_real_world_venues_and_offerings()
    tilakwadi = Coordinates(latitude=15.8497, longitude=74.4977, is_verified=True)

    def ors_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        coords = body["coordinates"]
        # Gokak Falls is ~60 km away; inner-city Belagavi venues are ~3.5-5 km away
        if any(pt[1] > 16.0 for pt in coords):
            return httpx.Response(200, json={"routes": [{"summary": {"distance": 60000.0, "duration": 4200.0}}]})
        return httpx.Response(200, json={"routes": [{"summary": {"distance": 3600.0, "duration": 480.0}}]})

    svc = VenueRecommendationService(
        dataset=real_ds,
        location_service=LocationService(
            ExternalServicesConfig(None, None, None, None, "test-ors-key"),
            _build_mock_ors(ors_handler),
        ),
    )

    resp = svc.recommend(
        VenueRecommendationRequest(
            location="Tilakwadi, Belagavi",
            coordinates=tilakwadi,
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=4,
            interests=["waterfalls"],
            max_distance_km=15.0,
            include_unknown_prices=True,
        )
    )
    returned_ids = {rec.venue.id for rec in resp.recommendations}
    assert "VEN-BGM-GOKAK-FALLS" not in returned_ids
    assert "VEN-BGM-GODACHINMALKI-FALLS" not in returned_ids
    assert all(
        rec.interest_match_type in ("related_match", "general_fallback")
        for rec in resp.recommendations
    )

    excluded_by_id = {ex.venue_id: ex for ex in resp.excluded_interest_matches}
    assert "VEN-BGM-GOKAK-FALLS" in excluded_by_id
    assert "exceeds max_distance_km" in excluded_by_id["VEN-BGM-GOKAK-FALLS"].exclusion_reason
    assert "VEN-BGM-GODACHINMALKI-FALLS" in excluded_by_id
    assert "exceeds max_distance_km" in excluded_by_id["VEN-BGM-GODACHINMALKI-FALLS"].exclusion_reason


def test_equivalent_evidence_scores_remain_equal_and_unknown_stay_not_penalized(
    isolated_unconfigured_env: None,
) -> None:
    """No-preference baseline keeps equivalent venues equal; missing duration is not penalized vs travel fit."""
    real_ds = load_real_world_venues_and_offerings()
    gokak = next(v for v in real_ds.venues if v.id == "VEN-BGM-GOKAK-FALLS")
    fort = next(v for v in real_ds.venues if v.id == "VEN-BGM-BELAGAVI-FORT")
    # Make both free/unknown-free equivalent except identity to verify identical evidence -> equal score
    fort_like = fort.model_copy(
        update={
            "id": "VEN-BGM-EQUIV-2",
            "entry_charge": gokak.entry_charge,
            "opening_hours": gokak.opening_hours,
            "coordinates": None,
        }
    )
    gokak_like = gokak.model_copy(update={"id": "VEN-BGM-EQUIV-1", "coordinates": None})

    svc = VenueRecommendationService(
        dataset=VenueDataset(
            venues=[gokak_like, fort_like],
            offerings=[],
            offerings_by_venue={gokak_like.id: [], fort_like.id: []},
        )
    )
    resp = svc.recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=4,
            include_unknown_prices=True,
        )
    )
    assert len(resp.recommendations) == 2
    assert resp.recommendations[0].match_score == resp.recommendations[1].match_score
    assert resp.recommendations[0].interest_match_type == "no_preferences_neutral"
    assert resp.recommendations[0].score_breakdown["interests"] == 15.0
