"""
Phase 6 mocked unit and integration tests for OpenRouteService routing.

All HTTP interactions use httpx.MockTransport so tests remain 100% deterministic
without a real OPENROUTESERVICE_API_KEY or external network access.
"""

from decimal import Decimal
import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
import httpx
import pytest

from data.venue_loader import VenueDataset, load_real_world_venues_and_offerings
from main import app
from models.schemas import (
    Coordinates,
    DiscoveryCategory,
    PlaceType,
    PriceInfo,
    PricingUnit,
    Venue,
    VenueRecommendationRequest,
    VerificationStatus,
    WeatherCondition,
)
import routes.belagavi_preview as belagavi_preview_route
import services.config as services_config
from services.config import ExternalServicesConfig, load_external_services_config
from services.location_service import LocationService, OpenRouteServiceProvider
from services.venue_recommendation_service import VenueRecommendationService


def _build_mock_ors_provider(
    handler: Any,
    travel_mode: str = "driving-car",
) -> OpenRouteServiceProvider:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return OpenRouteServiceProvider(travel_mode=travel_mode, http_client=client)


def test_ors_config_reads_env_and_rejects_placeholders(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OPENROUTESERVICE_API_KEY loads cleanly while placeholders stay unconfigured."""
    monkeypatch.setenv("OPENROUTESERVICE_API_KEY", "your_openrouteservice_api_key_here")
    cfg_placeholder = load_external_services_config()
    assert cfg_placeholder.openrouteservice_api_key is None
    assert cfg_placeholder.has_maps_config is False

    monkeypatch.setenv("OPENROUTESERVICE_API_KEY", "ors-test-token-123")
    monkeypatch.setenv("MAPS_PROVIDER", "")
    monkeypatch.setenv("MAPS_API_KEY", "")
    cfg_real = load_external_services_config()
    assert cfg_real.openrouteservice_api_key == "ors-test-token-123"
    assert cfg_real.effective_maps_api_key == "ors-test-token-123"
    assert cfg_real.effective_maps_provider == "openrouteservice"
    assert cfg_real.has_maps_config is True

    # LocationService auto-selects OpenRouteServiceProvider when ORS key is configured
    loc = LocationService(config=cfg_real)
    assert isinstance(loc.routing_provider, OpenRouteServiceProvider)
    assert loc.routing_provider.base_url == "https://api.heigit.org/openrouteservice/v2/directions"


def test_ors_successful_route_km_and_duration_conversions(
    verified_origin: Coordinates,
    verified_destination: Coordinates,
) -> None:
    """Verify [lon, lat] payload ordering, auth header, meters->km, and seconds->minutes."""
    captured_requests: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured_requests.append(
            {
                "url": str(request.url),
                "auth": request.headers.get("Authorization"),
                "body": body,
            }
        )
        return httpx.Response(
            200,
            json={
                "routes": [
                    {
                        "summary": {
                            "distance": 12456.0,  # 12.46 km
                            "duration": 910.0,    # 15.1667 min -> ceil 16 min
                        }
                    }
                ]
            },
        )

    provider = _build_mock_ors_provider(handler, travel_mode="driving-car")
    loc = LocationService(
        config=ExternalServicesConfig(None, None, None, None, "test-ors-key"),
        routing_provider=provider,
    )
    result = loc.get_route_distance_and_time(verified_origin, verified_destination)

    assert len(captured_requests) == 1
    sent = captured_requests[0]
    assert sent["url"].endswith("/v2/directions/driving-car")
    assert sent["auth"] == "test-ors-key"
    # ORS expects [longitude, latitude] order
    assert sent["body"]["coordinates"] == [
        [verified_origin.longitude, verified_origin.latitude],
        [verified_destination.longitude, verified_destination.latitude],
    ]

    assert result.available is True
    assert result.distance_type == "road_routing"
    assert result.road_distance_km == 12.46
    assert result.estimated_travel_time_minutes == 16
    assert result.is_live_maps_data is True
    assert result.provider == "openrouteservice"
    assert result.travel_mode == "driving-car"
    assert result.straight_line_distance_km is None
    assert "route-based estimate" in result.message.lower()
    assert "not live traffic" in result.message.lower()


@pytest.mark.parametrize(
    ("status_code", "json_body", "expected_phrase"),
    [
        (401, {"error": {"message": "Authorization error"}}, "invalid or unauthorized"),
        (403, {"error": {"message": "Forbidden"}}, "invalid or unauthorized"),
        (429, {"error": {"message": "Rate limit exceeded"}}, "quota or rate limit"),
        (404, {"error": {"code": 2009, "message": "Route could not be found"}}, "no routable path"),
        (200, {"routes": []}, "no route returned"),
        (200, {"routes": [{"summary": {"distance": 0, "duration": 0}}]}, "malformed"),
        (200, {"routes": [{"summary": {"distance": "bad"}}]}, "malformed"),
    ],
)
def test_ors_http_and_payload_errors_fail_safely_without_fabricated_eta(
    status_code: int,
    json_body: dict[str, Any],
    expected_phrase: str,
    verified_origin: Coordinates,
    verified_destination: Coordinates,
) -> None:
    """Invalid key, quota exceeded, no route, and malformed payloads never fabricate ETAs."""

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, json=json_body)

    provider = _build_mock_ors_provider(handler)
    loc = LocationService(
        config=ExternalServicesConfig(None, None, None, None, "test-ors-key"),
        routing_provider=provider,
    )
    result = loc.get_route_distance_and_time(verified_origin, verified_destination)

    assert result.available is False
    assert result.distance_type == "unavailable"
    assert result.road_distance_km is None
    assert result.estimated_travel_time_minutes is None
    assert result.is_live_maps_data is False
    assert expected_phrase in result.message.lower()


def test_ors_network_error_timeout_and_malformed_non_json(
    verified_origin: Coordinates,
    verified_destination: Coordinates,
) -> None:
    """Network errors, timeouts, and non-JSON HTML responses return unavailable safely."""

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Timed out", request=request)

    def net_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("DNS/connection error", request=request)

    def html_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(502, text="<html>Bad Gateway</html>")

    cfg = ExternalServicesConfig(None, None, None, None, "test-ors-key")

    res_timeout = LocationService(cfg, _build_mock_ors_provider(timeout_handler)).get_route_distance_and_time(
        verified_origin, verified_destination
    )
    res_net = LocationService(cfg, _build_mock_ors_provider(net_handler)).get_route_distance_and_time(
        verified_origin, verified_destination
    )
    res_html = LocationService(cfg, _build_mock_ors_provider(html_handler)).get_route_distance_and_time(
        verified_origin, verified_destination
    )

    for res in (res_timeout, res_net, res_html):
        assert res.available is False
        assert res.distance_type == "unavailable"
        assert res.road_distance_km is None
        assert res.estimated_travel_time_minutes is None
        assert res.is_live_maps_data is False

    assert "timed out" in res_timeout.message.lower()
    assert "network error" in res_net.message.lower()
    assert "malformed non-json" in res_html.message.lower()


def test_ors_missing_key_missing_venue_coords_and_unverified_coords_never_call_http(
    isolated_unconfigured_env: None,
    verified_origin: Coordinates,
    unverified_coords: Coordinates,
) -> None:
    """Missing key, missing coords, or unverified coords must fail cleanly without HTTP calls."""
    call_count = 0

    def fail_if_called(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        raise AssertionError("HTTP should not be invoked when key or verified coordinates are missing.")

    provider = _build_mock_ors_provider(fail_if_called)

    # 1. Missing API key
    res_missing_key = LocationService(routing_provider=provider).get_route_distance_and_time(
        verified_origin, verified_origin
    )
    assert res_missing_key.available is False
    assert "not configured" in res_missing_key.message.lower()

    # 2. Missing destination coordinates
    cfg = ExternalServicesConfig(None, None, None, None, "test-ors-key")
    res_missing_dest = LocationService(cfg, provider).get_route_distance_and_time(verified_origin, None)
    assert res_missing_dest.available is False

    # 3. Unverified coordinates
    res_unverified = LocationService(cfg, provider).get_route_distance_and_time(
        verified_origin, unverified_coords
    )
    assert res_unverified.available is False
    assert call_count == 0


def test_ors_asymmetric_outbound_return_known_and_unknown_visit_duration(
    verified_origin: Coordinates,
) -> None:
    """
    Verify separate outbound & return durations via mocked ORS HTTP responses for:
    - Known visit duration (confirmed_complete_outing with outbound + visit + return breakdown)
    - Unknown visit duration (Belagavi standalone venue stays conditional without fake total)
    - Max distance filtering via ORS road distance vs straight-line distance
    """
    known_venue = Venue(
        id="VEN-TEST-ORS-KNOWN",
        name="Known Duration Venue",
        place_type=PlaceType.PARK if hasattr(PlaceType, "PARK") else PlaceType.HERITAGE_SITE,
        discovery_categories=[DiscoveryCategory.NATURE_AND_TOURIST],
        description="Known duration venue for outbound/return ORS testing.",
        location="Belagavi",
        coordinates=Coordinates(latitude=15.8600, longitude=74.5400, is_verified=True),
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
        data_source="sample_demo_data",
    )
    real_belagavi = load_real_world_venues_and_offerings()
    unknown_duration_venue = next(
        v for v in real_belagavi.venues if v.id == "VEN-BGM-BELAGAVI-FORT"
    )

    origin = Coordinates(latitude=15.8500, longitude=74.5100, is_verified=True)

    # Origin -> Dest takes 8.4 km / 18 min (1080s); Dest -> Origin return takes 9.1 km / 24 min (1440s)
    def asym_ors_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        start = body["coordinates"][0]
        is_outbound = abs(start[0] - origin.longitude) < 1e-6
        if is_outbound:
            return httpx.Response(200, json={"routes": [{"summary": {"distance": 8400.0, "duration": 1080.0}}]})
        return httpx.Response(200, json={"routes": [{"summary": {"distance": 9100.0, "duration": 1440.0}}]})

    cfg = ExternalServicesConfig(None, None, None, None, "test-ors-key")
    loc_svc = LocationService(cfg, _build_mock_ors_provider(asym_ors_handler))
    ds = VenueDataset(
        venues=[known_venue, unknown_duration_venue],
        offerings=[],
        offerings_by_venue={known_venue.id: [], unknown_duration_venue.id: []},
    )
    svc = VenueRecommendationService(dataset=ds, location_service=loc_svc)

    resp = svc.recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            coordinates=origin,
            available_time_minutes=120,
            budget=Decimal("500"),
            group_size=2,
            max_distance_km=10.0,
            include_unknown_prices=True,
        )
    )
    assert resp.total_matches == 2
    assert resp.travel_time_data_available is True
    by_id = {r.venue.id: r for r in resp.recommendations}

    # Known duration -> 18 outbound + 60 stay + 24 return = 102 min estimated complete outing
    k_rec = by_id[known_venue.id]
    assert k_rec.distance_type == "road_routing"
    assert k_rec.distance_km == 8.4
    assert k_rec.outbound_distance_km == 8.4
    assert k_rec.return_distance_km == 9.1
    assert k_rec.total_round_trip_distance_km == 17.5
    assert k_rec.outbound_travel_minutes == 18
    assert k_rec.return_travel_minutes == 24
    assert k_rec.estimated_round_trip_travel_minutes == 42
    assert k_rec.remaining_available_time_minutes == 78
    assert k_rec.total_selected_duration_minutes == 60
    assert k_rec.total_outing_minutes == 102
    assert k_rec.time_fit_status == "confirmed_complete_outing"
    assert k_rec.travel_time_status == "route_estimates_available"
    assert k_rec.route_provider == "openrouteservice"
    assert k_rec.travel_mode == "driving-car"
    assert k_rec.travel_time_is_estimate is True

    # User-controlled stay duration -> both ORS route estimates available, total outing stays None
    u_rec = by_id[unknown_duration_venue.id]
    assert u_rec.distance_type == "road_routing"
    assert u_rec.distance_km == 8.4
    assert u_rec.outbound_distance_km == 8.4
    assert u_rec.return_distance_km == 9.1
    assert u_rec.total_round_trip_distance_km == 17.5
    assert u_rec.outbound_travel_minutes == 18
    assert u_rec.return_travel_minutes == 24
    assert u_rec.estimated_round_trip_travel_minutes == 42
    assert u_rec.remaining_available_time_minutes == 78
    assert u_rec.total_selected_duration_minutes is None
    assert u_rec.total_outing_minutes is None
    assert u_rec.time_fit_status == "travel_fit_user_controlled_stay"
    assert u_rec.travel_time_status == "route_estimates_available"
    assert u_rec.route_provider == "openrouteservice"
    assert u_rec.travel_time_is_estimate is True

    # Max distance check: straight-line is ~3.4 km (< 8.0 km), but ORS road distance 8.4 km (> 8.0 km) excludes both!
    radius_blocked = svc.recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            coordinates=origin,
            available_time_minutes=120,
            budget=Decimal("500"),
            group_size=2,
            max_distance_km=8.0,
            include_unknown_prices=True,
        )
    )
    assert radius_blocked.total_matches == 0


def test_ors_fallback_when_api_fails_never_fabricates_eta_and_keeps_belagavi_isolation(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When ORS fails (e.g. 503), Belagavi preview falls back safely to Haversine/conditional without fake ETA."""

    def failing_ors(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": {"message": "Upstream down"}})

    monkeypatch.setenv("OPENROUTESERVICE_API_KEY", "test-ors-key")
    # Inject LocationService using failing MockTransport into Belagavi preview route cleanly via monkeypatch on OpenRouteServiceProvider
    orig_init = OpenRouteServiceProvider.__init__

    def patched_init(self: OpenRouteServiceProvider, *args: Any, **kwargs: Any) -> None:
        orig_init(self, *args, http_client=httpx.Client(transport=httpx.MockTransport(failing_ors)), **kwargs)

    monkeypatch.setattr(OpenRouteServiceProvider, "__init__", patched_init)

    resp = client.post(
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
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["contains_sample_data"] is False
    assert payload["total_matches"] == 10
    for rec in payload["recommendations"]:
        assert rec["distance_type"] == "unavailable"
        assert rec["distance_km"] is None
        assert rec["approximate_proximity_km"] is not None
        assert rec["travel_time_status"] == "unavailable"
        assert rec["time_fit_status"] == "conditional_activity_only"
        assert rec["outbound_travel_minutes"] is None
        assert rec["return_travel_minutes"] is None
        assert rec["estimated_round_trip_travel_minutes"] is None
        assert rec["total_round_trip_distance_km"] is None
        assert rec["remaining_available_time_minutes"] is None
        assert rec["total_outing_minutes"] is None
        assert rec["travel_time_is_estimate"] is False


def test_ors_http_410_deprecated_url_and_cwd_independent_env_loading(
    verified_origin: Coordinates,
    verified_destination: Coordinates,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """HTTP 410 returns a clear unavailable message, and BACKEND_ENV_FILE loads regardless of CWD."""

    def gone_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(410, text="<html><title>Deprecated HeiGIT API URL</title></html>")

    provider = _build_mock_ors_provider(gone_handler)
    res_410 = LocationService(
        config=ExternalServicesConfig(None, None, None, None, "test-ors-key"),
        routing_provider=provider,
    ).get_route_distance_and_time(verified_origin, verified_destination)

    assert res_410.available is False
    assert res_410.distance_type == "unavailable"
    assert res_410.road_distance_km is None
    assert res_410.estimated_travel_time_minutes is None
    assert res_410.is_live_maps_data is False
    assert "410" in res_410.message
    assert "deprecated or retired" in res_410.message.lower()

    fake_env = tmp_path / ".env"
    fake_env.write_text("OPENROUTESERVICE_API_KEY=cwd-independent-test-key\n", encoding="utf-8")
    monkeypatch.delenv("OPENROUTESERVICE_API_KEY", raising=False)
    monkeypatch.setattr(services_config, "BACKEND_ENV_FILE", fake_env)
    monkeypatch.chdir(tmp_path.parent)

    loaded = load_external_services_config()
    assert loaded.openrouteservice_api_key == "cwd-independent-test-key"
    assert loaded.has_maps_config is True


def test_phase1_cbt_belagavi_waterfall_scenario_round_trip_clocks_and_group_budget() -> None:
    """
    Verify CBT Belagavi scenario:
    - 180 min available, 4 people, Rs 500/pp -> max_group_budget=Rs 2,000, interest='waterfalls',
      experience='Calm and peaceful', departure='now' in Asia/Kolkata.
    - Destination A (30+30=60 min) fits with 120 min remaining for exploration & total_outing_minutes=None.
    - Destination B (100+100=200 min) is excluded because round-trip exceeds 180 min.
    - Group size changes budget math without altering distance or travel ETA.
    - Expected return clock time stays None unless planned stay or return time is given.
    """
    from datetime import datetime
    from zoneinfo import ZoneInfo

    ist = ZoneInfo("Asia/Kolkata")
    fixed_now = datetime(2026, 12, 15, 10, 0, tzinfo=ist)
    cbt_origin = Coordinates(latitude=15.8590, longitude=74.5100, is_verified=True)

    real_ds = load_real_world_venues_and_offerings()
    gokak = next(v for v in real_ds.venues if v.id == "VEN-BGM-GOKAK-FALLS")
    dest_b = gokak.model_copy(
        update={
            "id": "VEN-BGM-FAR-FALLS-TEST",
            "name": "Far Waterfall Test",
            "coordinates": Coordinates(latitude=16.4500, longitude=74.9500, is_verified=True),
        }
    )

    def scenario_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        coords = body["coordinates"]
        is_far = any(abs(pt[1] - 16.4500) < 1e-4 for pt in coords)
        if is_far:
            return httpx.Response(200, json={"routes": [{"summary": {"distance": 92500.0, "duration": 6000.0}}]})  # 100 min each way
        is_outbound = abs(coords[0][0] - cbt_origin.longitude) < 1e-4
        if is_outbound:
            return httpx.Response(200, json={"routes": [{"summary": {"distance": 24500.0, "duration": 1800.0}}]})  # 30 min
        return httpx.Response(200, json={"routes": [{"summary": {"distance": 25500.0, "duration": 1800.0}}]})  # 30 min

    cfg = ExternalServicesConfig(None, None, None, None, "test-ors-key")
    svc = VenueRecommendationService(
        dataset=VenueDataset(
            venues=[gokak, dest_b],
            offerings=[],
            offerings_by_venue={gokak.id: [], dest_b.id: []},
        ),
        location_service=LocationService(cfg, _build_mock_ors_provider(scenario_handler)),
        now_provider=lambda: fixed_now,
    )

    req_4 = VenueRecommendationRequest(
        location="CBT, Belagavi",
        coordinates=cbt_origin,
        available_time_minutes=180,
        budget=Decimal("500.00"),
        group_size=4,
        interests=["waterfall"],
        experience_preference="Calm and peaceful",
        departure_time="now",
        max_distance_km=150.0,
    )
    resp_4 = svc.recommend(req_4)
    assert resp_4.contains_sample_data is False
    assert resp_4.travel_time_data_available is True
    assert resp_4.total_matches == 1

    rec = resp_4.recommendations[0]
    assert rec.venue.id == "VEN-BGM-GOKAK-FALLS"
    assert rec.distance_type == "road_routing"
    assert rec.outbound_distance_km == 24.5
    assert rec.return_distance_km == 25.5
    assert rec.total_round_trip_distance_km == 50.0
    assert rec.outbound_travel_minutes == 30
    assert rec.return_travel_minutes == 30
    assert rec.estimated_round_trip_travel_minutes == 60
    assert rec.remaining_available_time_minutes == 120
    assert rec.total_selected_duration_minutes is None
    assert rec.total_outing_minutes is None
    assert rec.travel_time_status == "route_estimates_available"
    assert rec.time_fit_status == "travel_fit_user_controlled_stay"
    assert rec.travel_mode == "driving-car"
    assert rec.travel_time_is_estimate is True
    assert rec.departure_time_ist == fixed_now
    assert rec.expected_arrival_at_ist == datetime(2026, 12, 15, 10, 30, tzinfo=ist)
    assert rec.expected_return_at_ist is None
    assert rec.cost_breakdown.max_group_budget == Decimal("2000.00")

    # Group size 1 must yield identical distance/ETA and different max_group_budget
    resp_1 = svc.recommend(req_4.model_copy(update={"group_size": 1}))
    rec_1 = resp_1.recommendations[0]
    assert rec_1.outbound_distance_km == rec.outbound_distance_km
    assert rec_1.estimated_round_trip_travel_minutes == rec.estimated_round_trip_travel_minutes
    assert rec_1.cost_breakdown.max_group_budget == Decimal("500.00")

    # Supplying planned_stay_minutes calculates expected_return_at_ist and total_outing_minutes without inventing it
    resp_stay = svc.recommend(req_4.model_copy(update={"planned_stay_minutes": 45}))
    rec_stay = resp_stay.recommendations[0]
    assert rec_stay.total_outing_minutes == 105
    assert rec_stay.expected_return_at_ist == datetime(2026, 12, 15, 11, 45, tzinfo=ist)


@pytest.mark.parametrize("fail_outbound", [True, False])
def test_ors_partial_only_outbound_or_return_failure_never_claims_round_trip(
    fail_outbound: bool,
) -> None:
    """When either outbound or return ORS fails, return partial_only with no round-trip or remaining time."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    ist = ZoneInfo("Asia/Kolkata")
    fixed_now = datetime(2026, 12, 15, 10, 0, tzinfo=ist)
    origin = Coordinates(latitude=15.8497, longitude=74.4977, is_verified=True)
    real_ds = load_real_world_venues_and_offerings()
    fort = next(v for v in real_ds.venues if v.id == "VEN-BGM-BELAGAVI-FORT")

    def partial_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        is_outbound = abs(body["coordinates"][0][0] - origin.longitude) < 1e-4
        if (is_outbound and fail_outbound) or (not is_outbound and not fail_outbound):
            return httpx.Response(503, json={"error": {"message": "Leg failed"}})
        return httpx.Response(200, json={"routes": [{"summary": {"distance": 3600.0, "duration": 480.0}}]})

    svc = VenueRecommendationService(
        dataset=VenueDataset(venues=[fort], offerings=[], offerings_by_venue={fort.id: []}),
        location_service=LocationService(
            ExternalServicesConfig(None, None, None, None, "test-ors-key"),
            _build_mock_ors_provider(partial_handler),
        ),
        now_provider=lambda: fixed_now,
    )
    resp = svc.recommend(
        VenueRecommendationRequest(
            location="Tilakwadi, Belagavi",
            coordinates=origin,
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=2,
            include_unknown_prices=True,
        )
    )
    assert resp.travel_time_data_available is False
    assert resp.total_matches == 1
    rec = resp.recommendations[0]
    assert rec.travel_time_status == "partial_only"
    assert rec.time_fit_status == "conditional_activity_only"
    assert rec.total_round_trip_distance_km is None
    assert rec.estimated_round_trip_travel_minutes is None
    assert rec.remaining_available_time_minutes is None
    assert rec.total_outing_minutes is None
    assert rec.expected_return_at_ist is None
    assert rec.route_provider == "openrouteservice"
    assert rec.travel_mode == "driving-car"
    if fail_outbound:
        assert rec.outbound_travel_minutes is None
        assert rec.return_travel_minutes == 8
        assert rec.expected_arrival_at_ist is None
    else:
        assert rec.outbound_travel_minutes == 8
        assert rec.return_travel_minutes is None
        assert rec.expected_arrival_at_ist == datetime(2026, 12, 15, 10, 8, tzinfo=ist)


def test_stage1_safe_distance_prefilter_skips_distant_ors_calls() -> None:
    """Venues beyond Haversine max_distance_km never trigger ORS HTTP calls while near venues do."""
    origin = Coordinates(latitude=15.8369, longitude=74.5019, is_verified=True)  # Tilakwadi approx
    real_ds = load_real_world_venues_and_offerings()
    fort = next(v for v in real_ds.venues if v.id == "VEN-BGM-BELAGAVI-FORT")  # ~3-4 km away
    gokak = next(v for v in real_ds.venues if v.id == "VEN-BGM-GOKAK-FALLS")  # ~49 km away
    kapileshwara = next(v for v in real_ds.venues if v.id == "VEN-BGM-KAPILESHWARA-TEMPLE")  # unmapped

    ors_called_for_coords: list[list[list[float]]] = []

    def tracking_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        ors_called_for_coords.append(body["coordinates"])
        return httpx.Response(200, json={"routes": [{"summary": {"distance": 4500.0, "duration": 600.0}}]})

    svc = VenueRecommendationService(
        dataset=VenueDataset(
            venues=[fort, gokak, kapileshwara],
            offerings=[],
            offerings_by_venue={fort.id: [], gokak.id: [], kapileshwara.id: []},
        ),
        location_service=LocationService(
            ExternalServicesConfig(None, None, None, None, "test-ors-key"),
            _build_mock_ors_provider(tracking_handler),
        ),
    )

    resp = svc.recommend(
        VenueRecommendationRequest(
            location="Tilakwadi, Belagavi",
            coordinates=origin,
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=2,
            max_distance_km=15.0,
            include_unknown_prices=True,
        )
    )
    assert [r.venue.id for r in resp.recommendations] == [fort.id]
    assert resp.recommendations[0].distance_type == "road_routing"
    assert resp.recommendations[0].travel_time_status == "route_estimates_available"
    # Only Belagavi Fort triggered outbound + return ORS requests (2 total, 0 for Gokak/Kapileshwara)
    assert len(ors_called_for_coords) == 2
    assert len(resp.excluded_interest_matches) == 0

    # Also verify distant matched interest records honest proximity exclusion reason without invoking ORS
    ors_called_for_coords.clear()
    waterfall_resp = svc.recommend(
        VenueRecommendationRequest(
            location="Tilakwadi, Belagavi",
            coordinates=origin,
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=2,
            interests=["waterfall"],
            max_distance_km=15.0,
            include_unknown_prices=True,
        )
    )
    assert [r.venue.id for r in waterfall_resp.recommendations] == [fort.id]
    assert len(ors_called_for_coords) == 2  # Gokak Falls (waterfall) excluded before ORS
    assert len(waterfall_resp.excluded_interest_matches) == 1
    excl = waterfall_resp.excluded_interest_matches[0]
    assert excl.venue_id == gokak.id
    assert "approximate straight-line proximity" in excl.exclusion_reason.lower()
    assert "road_routing" not in excl.exclusion_reason.lower()


def test_stage2_pooled_http_clients_and_injected_client_isolation(
    verified_origin: Coordinates,
    verified_destination: Coordinates,
) -> None:
    """Verify reusable pooled httpx clients for ORS/geocoding keep injected MockTransports untouched."""
    from services.location_service import (
        OsmNominatimGeocodingProvider,
        _get_shared_geocoding_client,
        _get_shared_ors_client,
        close_shared_http_clients,
    )

    close_shared_http_clients()
    ors_client_1 = _get_shared_ors_client()
    ors_client_2 = _get_shared_ors_client()
    geo_client_1 = _get_shared_geocoding_client()
    geo_client_2 = _get_shared_geocoding_client()

    assert ors_client_1 is ors_client_2
    assert geo_client_1 is geo_client_2
    assert ors_client_1 is not geo_client_1
    assert not ors_client_1.is_closed
    assert not geo_client_1.is_closed

    # Lifecycle cleanup closes active pools and allocates fresh ones afterward
    close_shared_http_clients()
    assert ors_client_1.is_closed
    assert geo_client_1.is_closed
    fresh_ors = _get_shared_ors_client()
    assert fresh_ors is not ors_client_1
    close_shared_http_clients()

    # Injected _http_client takes precedence and avoids pooled singleton state
    injected_calls = 0

    def mock_ors(_req: httpx.Request) -> httpx.Response:
        nonlocal injected_calls
        injected_calls += 1
        return httpx.Response(200, json={"routes": [{"summary": {"distance": 3000.0, "duration": 360.0}}]})

    injected_client = httpx.Client(transport=httpx.MockTransport(mock_ors))
    provider = OpenRouteServiceProvider(http_client=injected_client)
    res = LocationService(
        config=ExternalServicesConfig(None, None, None, None, "test-ors-key"),
        routing_provider=provider,
    ).get_route_distance_and_time(verified_origin, verified_destination)
    assert res.available is True
    assert injected_calls == 1
    assert not injected_client.is_closed

    geo_calls = 0

    def mock_geo(_req: httpx.Request) -> httpx.Response:
        nonlocal geo_calls
        geo_calls += 1
        return httpx.Response(
            200,
            json=[
                {
                    "osm_type": "node",
                    "osm_id": 1,
                    "lat": "15.8369",
                    "lon": "74.5019",
                    "addresstype": "suburb",
                    "display_name": "Tilakwadi, Belagavi, India",
                }
            ],
        )

    injected_geo_client = httpx.Client(transport=httpx.MockTransport(mock_geo))
    geo_provider = OsmNominatimGeocodingProvider(http_client=injected_geo_client)
    geo_res = geo_provider.geocode("Tilakwadi, Belagavi")
    assert geo_res.resolved is True
    assert geo_calls == 1
    injected_client.close()
    injected_geo_client.close()


def test_stage3_route_cache_hits_ttl_expiry_failure_skip_and_isolation(
    verified_origin: Coordinates,
    verified_destination: Coordinates,
) -> None:
    """Verify TTL route cache: hits, coordinate normalization, expiry, failure skipping, bounds, and secret isolation."""
    from services.location_service import RouteTTLCache, clear_route_cache

    fake_now = 1000.0
    cache = RouteTTLCache(max_entries=2, ttl_seconds=600.0, clock=lambda: fake_now)
    http_calls = 0
    return_error = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal http_calls
        http_calls += 1
        if return_error:
            return httpx.Response(503, json={"error": {"message": "Temporarily unavailable"}})
        return httpx.Response(200, json={"routes": [{"summary": {"distance": 6200.0, "duration": 720.0}}]})

    raw_secret_key = "ors-super-secret-token-xyz"
    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = OpenRouteServiceProvider(http_client=client, route_cache=cache)
    svc = LocationService(
        config=ExternalServicesConfig(None, None, None, None, raw_secret_key),
        routing_provider=provider,
    )

    # 1. Cache miss -> HTTP call -> Cache hit with equivalent precision coords
    r1 = svc.get_route_distance_and_time(verified_origin, verified_destination)
    origin_near = Coordinates(
        latitude=verified_origin.latitude + 1e-8,
        longitude=verified_origin.longitude - 1e-8,
        is_verified=True,
    )
    r2 = svc.get_route_distance_and_time(origin_near, verified_destination)
    assert r1.available is True and r2 == r1
    assert http_calls == 1
    assert len(cache) == 1

    # Verify raw API key NEVER stored in cache keys
    for key_tuple in cache.keys_snapshot():
        assert raw_secret_key not in str(key_tuple)

    # 2. Isolation across travel_mode, base_url, and API key
    other_mode = OpenRouteServiceProvider(
        travel_mode="foot-walking",
        http_client=client,
        route_cache=cache,
    )
    LocationService(
        ExternalServicesConfig(None, None, None, None, raw_secret_key),
        routing_provider=other_mode,
    ).get_route_distance_and_time(verified_origin, verified_destination)
    assert http_calls == 2

    other_url = OpenRouteServiceProvider(
        base_url="https://custom.ors.example/v2/directions",
        http_client=client,
        route_cache=cache,
    )
    LocationService(
        ExternalServicesConfig(None, None, None, None, raw_secret_key),
        routing_provider=other_url,
    ).get_route_distance_and_time(verified_origin, verified_destination)
    assert http_calls == 3
    # Bounded LRU eviction kept size <= max_entries (2)
    assert len(cache) == 2

    # Different API key isolates cache key
    LocationService(
        ExternalServicesConfig(None, None, None, None, "another-ors-key"),
        routing_provider=provider,
    ).get_route_distance_and_time(verified_origin, verified_destination)
    assert http_calls == 4

    # 3. TTL expiry forces refresh (populate clean entry then advance fake clock >= 600s)
    cache.clear()
    http_calls = 0
    svc.get_route_distance_and_time(verified_origin, verified_destination)
    assert http_calls == 1
    fake_now += 599.0
    svc.get_route_distance_and_time(verified_origin, verified_destination)
    assert http_calls == 1  # still cached
    fake_now += 2.0  # past 600s TTL
    svc.get_route_distance_and_time(verified_origin, verified_destination)
    assert http_calls == 2

    # 4. Failures are NEVER cached
    cache.clear()
    http_calls = 0
    return_error = True
    err_res_1 = svc.get_route_distance_and_time(verified_origin, verified_destination)
    err_res_2 = svc.get_route_distance_and_time(verified_origin, verified_destination)
    assert err_res_1.available is False and err_res_2.available is False
    assert http_calls == 2
    assert len(cache) == 0

    # 5. Bypass mode & global clear_route_cache()
    return_error = False
    http_calls = 0
    bypass_provider = OpenRouteServiceProvider(http_client=client, use_cache=False, route_cache=cache)
    bypass_svc = LocationService(
        ExternalServicesConfig(None, None, None, None, raw_secret_key),
        routing_provider=bypass_provider,
    )
    bypass_svc.get_route_distance_and_time(verified_origin, verified_destination)
    bypass_svc.get_route_distance_and_time(verified_origin, verified_destination)
    assert http_calls == 2
    assert len(cache) == 0

    clear_route_cache()
    client.close()


def test_stage4_bounded_parallel_routing_outcomes_ordering_and_sequential_mock_fallback() -> None:
    """
    Verify Stage 4 bounded ThreadPoolExecutor routing:
    1. Successful outbound + return routes.
    2. Outbound success + return failure (partial_only).
    3. Return success + outbound failure (partial_only).
    4. Both routes failing + unexpected leg exception degradation (unavailable).
    5. Deterministic recommendation ordering regardless of future completion order.
    6. Automatic sequential fallback when an injected _http_client or non-ORS stub is used.
    """
    import threading
    import time
    from services.location_service import DistanceResult

    origin = Coordinates(latitude=15.8500, longitude=74.5100, is_verified=True)
    real_ds = load_real_world_venues_and_offerings()
    fort = next(v for v in real_ds.venues if v.id == "VEN-BGM-BELAGAVI-FORT")
    basadi = next(v for v in real_ds.venues if v.id == "VEN-BGM-KAMALA-BASADI")
    kava = next(v for v in real_ds.venues if v.id == "VEN-BGM-KAVA-FAIRFIELD")
    niyaaz = next(v for v in real_ds.venues if v.id == "VEN-BGM-NIYAAZ-KHADE-BAZAR")
    fern = next(v for v in real_ds.venues if v.id == "VEN-BGM-MELANGE-THE-FERN")

    venues_5 = [fort, basadi, kava, niyaaz, fern]
    ds_5 = VenueDataset(venues=venues_5, offerings=[], offerings_by_venue={v.id: [] for v in venues_5})

    class _ThreadSafeScenarioRouter:
        provider_name = "openrouteservice"

        def __init__(self) -> None:
            self.lock = threading.Lock()
            self.thread_ids: set[int] = set()

        def fetch_route_metrics(
            self,
            origin: Coordinates,
            destination: Coordinates,
            api_key: str,
        ) -> DistanceResult:
            with self.lock:
                self.thread_ids.add(threading.get_ident())

            # Identify whether leg touches fort, basadi, kava, niyaaz, or fern
            def _matches(pt: Coordinates, v: Venue) -> bool:
                assert v.coordinates is not None
                return (
                    abs(pt.latitude - v.coordinates.latitude) < 1e-4
                    and abs(pt.longitude - v.coordinates.longitude) < 1e-4
                )

            is_outbound = abs(origin.latitude - 15.8500) < 1e-4 and abs(origin.longitude - 74.5100) < 1e-4
            target_coord = destination if is_outbound else origin
            target_v = next((v for v in venues_5 if _matches(target_coord, v)), None)
            assert target_v is not None

            # Simulate staggered network latency so completions happen out of dataset order
            if target_v.id == fort.id:
                time.sleep(0.03)  # Case 1: slowest, both succeed
                km = 2.0 if is_outbound else 2.2
                mins = 5 if is_outbound else 6
                return DistanceResult(
                    available=True,
                    distance_type="road_routing",
                    road_distance_km=km,
                    estimated_travel_time_minutes=mins,
                    is_live_maps_data=True,
                    provider="openrouteservice",
                    travel_mode="driving-car",
                    message="ok",
                )
            if target_v.id == basadi.id:
                time.sleep(0.01)  # Case 2: outbound ok, return fails
                if is_outbound:
                    return DistanceResult(
                        available=True,
                        distance_type="road_routing",
                        road_distance_km=2.5,
                        estimated_travel_time_minutes=6,
                        is_live_maps_data=True,
                        provider="openrouteservice",
                        travel_mode="driving-car",
                        message="ok",
                    )
                return DistanceResult(
                    available=False,
                    distance_type="unavailable",
                    is_live_maps_data=False,
                    provider="openrouteservice",
                    travel_mode="driving-car",
                    message="return failed",
                )
            if target_v.id == kava.id:
                # Case 3: outbound fails, return succeeds
                if not is_outbound:
                    return DistanceResult(
                        available=True,
                        distance_type="road_routing",
                        road_distance_km=8.0,
                        estimated_travel_time_minutes=14,
                        is_live_maps_data=True,
                        provider="openrouteservice",
                        travel_mode="driving-car",
                        message="ok",
                    )
                return DistanceResult(
                    available=False,
                    distance_type="unavailable",
                    is_live_maps_data=False,
                    provider="openrouteservice",
                    travel_mode="driving-car",
                    message="outbound failed",
                )
            if target_v.id == niyaaz.id:
                # Case 4a: both routes fail cleanly
                return DistanceResult(
                    available=False,
                    distance_type="unavailable",
                    is_live_maps_data=False,
                    provider="openrouteservice",
                    travel_mode="driving-car",
                    message="both failed",
                )
            # Case 4b (fern): unexpected exception inside parallel worker future degrades safely
            raise RuntimeError("Simulated unexpected socket exception")

    cfg = ExternalServicesConfig(None, None, None, None, "test-ors-key")
    thread_safe_router = _ThreadSafeScenarioRouter()
    svc_parallel = VenueRecommendationService(
        dataset=ds_5,
        location_service=LocationService(cfg, routing_provider=thread_safe_router),
        parallelize_routing=True,
    )
    svc_sequential = VenueRecommendationService(
        dataset=ds_5,
        location_service=LocationService(cfg, routing_provider=thread_safe_router),
        parallelize_routing=False,
    )

    req = VenueRecommendationRequest(
        location="Belagavi Fort Area",
        coordinates=origin,
        available_time_minutes=180,
        budget=Decimal("500"),
        group_size=2,
        max_distance_km=20.0,
        include_unknown_prices=True,
    )
    resp_parallel = svc_parallel.recommend(req)
    assert len(thread_safe_router.thread_ids) > 1  # Executed across worker threads

    # Confirm deterministic ordering & exact parity with sequential evaluation
    # (Skip fern in sequential only? Wait: sequential shouldn't crash either? Notice sequential calls get_route_distance_and_time directly,
    # whereas _prefetch_routes_for_candidates catches future exceptions! Verify fern degrades cleanly in parallel response first.)
    assert resp_parallel.total_matches == 5
    by_id = {r.venue.id: r for r in resp_parallel.recommendations}

    assert by_id[fort.id].travel_time_status == "route_estimates_available"
    assert by_id[fort.id].outbound_travel_minutes == 5
    assert by_id[fort.id].return_travel_minutes == 6
    assert by_id[fort.id].estimated_round_trip_travel_minutes == 11

    assert by_id[basadi.id].travel_time_status == "partial_only"
    assert by_id[basadi.id].outbound_travel_minutes == 6
    assert by_id[basadi.id].return_travel_minutes is None
    assert by_id[basadi.id].estimated_round_trip_travel_minutes is None

    assert by_id[kava.id].travel_time_status == "partial_only"
    assert by_id[kava.id].outbound_travel_minutes is None
    assert by_id[kava.id].return_travel_minutes == 14
    assert by_id[kava.id].estimated_round_trip_travel_minutes is None

    assert by_id[niyaaz.id].travel_time_status == "unavailable"
    assert by_id[niyaaz.id].distance_type == "unavailable"

    assert by_id[fern.id].travel_time_status == "unavailable"
    assert by_id[fern.id].distance_type == "unavailable"

    # Compare exact parity & identical ordering between parallel & sequential on the 4 non-raising venues
    ds_4 = VenueDataset(venues=venues_5[:4], offerings=[], offerings_by_venue={v.id: [] for v in venues_5[:4]})
    p_4 = VenueRecommendationService(
        dataset=ds_4,
        location_service=LocationService(cfg, routing_provider=thread_safe_router),
        parallelize_routing=True,
    ).recommend(req)
    s_4 = VenueRecommendationService(
        dataset=ds_4,
        location_service=LocationService(cfg, routing_provider=thread_safe_router),
        parallelize_routing=False,
    ).recommend(req)
    assert [r.venue.id for r in p_4.recommendations] == [r.venue.id for r in s_4.recommendations]
    assert [r.match_score for r in p_4.recommendations] == [r.match_score for r in s_4.recommendations]

    # Case 6: Injected _http_client or non-ORS stub automatically defaults to sequential (parallelize disabled)
    injected_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(200, json={"routes": [{"summary": {"distance": 2000.0, "duration": 300.0}}]})
        )
    )
    svc_injected = VenueRecommendationService(
        dataset=ds_4,
        location_service=LocationService(
            cfg,
            routing_provider=OpenRouteServiceProvider(http_client=injected_client),
        ),
    )
    assert svc_injected._should_parallelize_routing() is False
    svc_stub = VenueRecommendationService(
        dataset=ds_4,
        location_service=LocationService(cfg, routing_provider=thread_safe_router),
    )
    assert svc_stub._should_parallelize_routing() is False

    # Production-shaped OpenRouteServiceProvider (_http_client=None + has_maps_config=True) enables parallelism
    svc_prod_shape = VenueRecommendationService(
        dataset=ds_4,
        location_service=LocationService(cfg, routing_provider=OpenRouteServiceProvider()),
    )
    assert svc_prod_shape._should_parallelize_routing() is True
    injected_client.close()
