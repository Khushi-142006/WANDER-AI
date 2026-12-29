"""Tests for opt-in device-based live crowd estimation, Shapely geofences, and arrival validation."""

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi.testclient import TestClient
import httpx
import pytest

from data import DEFAULT_BELAGAVI_DATASET_PATH, load_real_world_venues_and_offerings
import routes.crowd_predictor as cp_route
import routes.live_crowd as live_crowd_route
from services.live_crowd_service import (
    DestinationGeofence,
    InMemoryLiveCrowdStore,
    LiveCrowdConfig,
    LiveCrowdService,
)
from services.location_service import LocationService, OsrmPublicRoutingProvider


def _make_service(
    clock_ref: list[datetime],
    min_devices: int = 3,
    moderate: int = 5,
    high: int = 8,
    min_interval: float = 2.0,
) -> LiveCrowdService:
    return LiveCrowdService(
        store=InMemoryLiveCrowdStore(),
        config=LiveCrowdConfig(
            window_seconds=300,
            max_allowed_accuracy_meters=250.0,
            small_geofence_accuracy_multiplier=1.2,
            min_update_interval_seconds=min_interval,
            min_devices_for_coverage=min_devices,
            moderate_threshold=moderate,
            high_threshold=high,
        ),
        now_provider=lambda: clock_ref[0],
    )


def test_geofence_containment_inside_outside_polygon_and_approx_radius() -> None:
    clock = [datetime(2026, 9, 12, 12, 0, tzinfo=timezone.utc)]
    svc = _make_service(clock)

    # 1. Gokak Falls is an approximate radius geofence (~350m around 16.1923761, 74.7769884)
    gf_gokak = svc.geofences["VEN-BGM-GOKAK-FALLS"]
    assert gf_gokak.boundary_type == "approximate_radius"
    assert gf_gokak.approx_radius_meters == 350.0

    # Venues without verified coordinates cannot form guessed polygons
    assert svc.geofences["VEN-BGM-KAPILESHWARA-TEMPLE"].boundary_type == "coordinates_unverified"
    assert svc.geofences["VEN-BGM-GAMEBREW-TILAKWADI"].boundary_type == "coordinates_unverified"

    inside = svc.submit_observation("sess-dev-0001", 16.1924, 74.7770, 25.0)
    assert inside["accepted"] is True
    assert inside["status"] == "assigned"
    assert inside["assigned_venue_id"] == "VEN-BGM-GOKAK-FALLS"
    assert inside["boundary_type"] == "approximate_radius"

    # 2. Outside all geofences (middle of Atlantic Ocean)
    outside = svc.submit_observation("sess-dev-0002", 0.0, 0.0, 15.0)
    assert outside["accepted"] is True
    assert outside["status"] == "outside_geofences"
    assert outside["assigned_venue_id"] is None

    # 3. Verified GeoJSON Polygon geofence beats approximate radius
    custom_poly = {
        "type": "Polygon",
        "coordinates": [
            [
                [74.50, 15.83],
                [74.51, 15.83],
                [74.51, 15.84],
                [74.50, 15.84],
                [74.50, 15.83],
            ]
        ],
    }
    from shapely.geometry import shape

    poly_geom = shape(custom_poly)
    svc.geofences["VEN-CUSTOM-POLY"] = DestinationGeofence(
        venue_id="VEN-CUSTOM-POLY",
        venue_name="Verified Poly Park",
        place_type="viewpoint",
        boundary_type="verified_polygon",
        geometry=poly_geom,
        centroid_lat=poly_geom.centroid.y,
        centroid_lon=poly_geom.centroid.x,
        approx_radius_meters=None,
        geographical_area="Belagavi City",
        min_devices_for_coverage=1,
        moderate_threshold=3,
        high_threshold=6,
    )
    poly_hit = svc.submit_observation("sess-dev-0003", 15.835, 74.505, 10.0)
    assert poly_hit["assigned_venue_id"] == "VEN-CUSTOM-POLY"
    assert poly_hit["boundary_type"] == "verified_polygon"


def test_accuracy_rejection_overlap_tiebreak_dedup_staleness_and_thresholds() -> None:
    clock = [datetime(2026, 9, 12, 12, 0, tzinfo=timezone.utc)]
    svc = _make_service(clock, min_devices=2, moderate=3, high=5, min_interval=3.0)

    # 1. Global low GPS accuracy rejected (>250m)
    bad_acc = svc.submit_observation("sess-coarse-1", 16.1924, 74.7770, 500.0)
    assert bad_acc["accepted"] is False
    assert bad_acc["status"] == "rejected_low_accuracy"

    # 2. Small geofence accuracy guard (Fort Caffe Cibus has 120m radius -> 160m GPS > 120*1.2=144m)
    caffe = svc.geofences["VEN-BGM-FORT-CAFFE-CIBUS"]
    coarse_cafe = svc.submit_observation(
        "sess-coarse-2",
        caffe.centroid_lat,
        caffe.centroid_lon,
        180.0,
    )
    assert coarse_cafe["accepted"] is False
    assert coarse_cafe["status"] == "insufficient_accuracy_for_small_geofence"

    # 3. Overlap determinism: midpoint between Kamala Basadi (74.52139) and Belagavi Fort (74.52416) falls inside BOTH 250m geofences!
    overlap_lat = 15.85820
    overlap_lon = 74.52270
    overlap = svc.submit_observation(
        "sess-overlap-1",
        overlap_lat,
        overlap_lon,
        15.0,
    )
    assert overlap["accepted"] is True
    assert overlap["assigned_venue_id"] == "VEN-BGM-KAMALA-BASADI"
    assert overlap["overlap_note"] is not None

    agg_overlap = svc.get_aggregates()
    by_id = {d["venue_id"]: d for d in agg_overlap["destinations"]}
    # Counted ONLY at Kamala Basadi, NOT double-counted at Belagavi Fort
    assert by_id["VEN-BGM-KAMALA-BASADI"]["active_participating_devices"] == 1
    assert by_id["VEN-BGM-BELAGAVI-FORT"]["active_participating_devices"] == 0
    # Insufficient coverage (< min_devices=2) rather than claiming Low crowd
    assert by_id["VEN-BGM-KAMALA-BASADI"]["crowd_density_classification"] == "Insufficient location coverage"

    # 4. Duplicate rapid submission from same session is rate-limited & never double-counts
    rapid = svc.submit_observation("sess-overlap-1", overlap_lat, overlap_lon, 15.0)
    assert rapid["accepted"] is False
    assert rapid["status"] == "rate_limited"
    assert svc.get_aggregates("VEN-BGM-KAMALA-BASADI")["destinations"][0]["active_participating_devices"] == 1

    # 5. Multiple distinct devices trigger Low -> Moderate -> High, never exposing device IDs/coords
    gokak_ids = [f"sess-gokak-{i:04d}" for i in range(5)]
    for gid in gokak_ids[:2]:
        svc.submit_observation(gid, 16.1924, 74.7770, 20.0)
    low_agg = svc.get_aggregates("VEN-BGM-GOKAK-FALLS")["destinations"][0]
    assert low_agg["active_participating_devices"] == 2
    assert low_agg["crowd_density_classification"] == "Low participating-device density"

    svc.submit_observation(gokak_ids[2], 16.1924, 74.7770, 20.0)
    mod_agg = svc.get_aggregates("VEN-BGM-GOKAK-FALLS")["destinations"][0]
    assert mod_agg["active_participating_devices"] == 3
    assert mod_agg["crowd_density_classification"] == "Moderate participating-device density"

    for gid in gokak_ids[3:]:
        svc.submit_observation(gid, 16.1924, 74.7770, 20.0)
    high_agg_resp = svc.get_aggregates("VEN-BGM-GOKAK-FALLS")
    assert high_agg_resp["destinations"][0]["active_participating_devices"] == 5
    assert high_agg_resp["destinations"][0]["crowd_density_classification"] == "High participating-device density"
    # Privacy check: aggregate JSON must not leak session IDs or raw coordinates
    serialized = str(high_agg_resp)
    for gid in gokak_ids:
        assert gid not in serialized

    # 6. Stopping sharing immediately removes that participant
    svc.end_session(gokak_ids[0])
    after_stop = svc.get_aggregates("VEN-BGM-GOKAK-FALLS")["destinations"][0]
    assert after_stop["active_participating_devices"] == 4

    # 7. Stale reports expire automatically after 5 minutes (300s)
    clock[0] = clock[0] + timedelta(seconds=305)
    after_expiry = svc.get_aggregates("VEN-BGM-GOKAK-FALLS")["destinations"][0]
    assert after_expiry["active_participating_devices"] == 0
    assert after_expiry["crowd_density_classification"] == "Insufficient location coverage"


def test_live_crowd_api_endpoints_and_invalid_coordinates(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = [datetime(2026, 9, 12, 12, 0, tzinfo=timezone.utc)]
    fresh_svc = _make_service(clock, min_devices=3)
    monkeypatch.setattr(live_crowd_route, "get_live_crowd_service", lambda: fresh_svc)

    # Empty state starts at 0 active sessions
    empty_resp = client.get("/crowd/live/aggregates")
    assert empty_resp.status_code == 200
    assert empty_resp.json()["total_active_participating_sessions"] == 0

    # Invalid coordinates rejected cleanly (lat > 90)
    bad_coord = client.post(
        "/crowd/live/contribute",
        json={
            "session_id": "sess-api-bad-1",
            "latitude": 99.0,
            "longitude": 74.7,
            "accuracy_meters": 20.0,
        },
    )
    assert bad_coord.status_code == 422

    # Valid contribution -> visible on venue aggregate -> end-session removes it
    ok_resp = client.post(
        "/crowd/live/contribute",
        json={
            "session_id": "sess-api-good-1",
            "latitude": 16.1924,
            "longitude": 74.7770,
            "accuracy_meters": 18.0,
        },
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["assigned_venue_id"] == "VEN-BGM-GOKAK-FALLS"

    v_resp = client.get("/crowd/live/aggregates/VEN-BGM-GOKAK-FALLS")
    assert v_resp.status_code == 200
    assert v_resp.json()["destination"]["active_participating_devices"] == 1
    assert v_resp.json()["destination"]["crowd_density_classification"] == "Insufficient location coverage"

    end_resp = client.post("/crowd/live/end-session", json={"session_id": "sess-api-good-1"})
    assert end_resp.status_code == 200
    assert end_resp.json()["session_removed"] is True

    after_end = client.get("/crowd/live/aggregates/VEN-BGM-GOKAK-FALLS")
    assert after_end.json()["destination"]["active_participating_devices"] == 0


def test_directions_route_evaluates_opening_hours_in_ist_for_all_categories(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def osrm_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "routes": [
                    {
                        "distance": 12000.0,
                        "duration": 1800.0,  # 30 min
                        "geometry": {
                            "type": "LineString",
                            "coordinates": [[74.505, 15.838], [74.521, 15.858]],
                        },
                    }
                ]
            },
        )

    mocked_loc = LocationService(
        routing_provider=OsrmPublicRoutingProvider(
            http_client=httpx.Client(transport=httpx.MockTransport(osrm_handler))
        ),
    )
    monkeypatch.setattr(cp_route, "LocationService", lambda: mocked_loc)

    ds = load_real_world_venues_and_offerings(DEFAULT_BELAGAVI_DATASET_PATH)
    by_id = {v.id: v for v in ds.venues}

    # Every curated venue with coordinates retains valid geographical_area
    assert all(v.geographical_area for v in ds.venues)

    # Kittur Fort (09:30 AM - 05:30 PM): arrival 10:30 AM -> Open, arrival 06:30 PM -> Closed warning
    kittur_coords = by_id["VEN-BGM-KITTUR-FORT"].coordinates.model_dump(mode="json")
    open_resp = client.post(
        "/crowd/directions-route",
        json={
            "origin_coordinates": {"latitude": 15.838, "longitude": 74.505, "is_verified": True},
            "destination_coordinates": kittur_coords,
            "departure_time": "2026-09-12T10:00:00+05:30",
            "venue_id": "VEN-BGM-KITTUR-FORT",
        },
    ).json()
    assert open_resp["available"] is True
    assert open_resp["opening_status_label"] == "Open at estimated arrival"
    assert open_resp["traffic_included"] is False

    closed_resp = client.post(
        "/crowd/directions-route",
        json={
            "origin_coordinates": {"latitude": 15.838, "longitude": 74.505, "is_verified": True},
            "destination_coordinates": kittur_coords,
            "departure_time": "2026-09-12T18:00:00+05:30",
            "venue_id": "VEN-BGM-KITTUR-FORT",
        },
    ).json()
    assert closed_resp["opening_status_label"] == "Closed at estimated arrival"
    assert closed_resp["published_hours_warning"] == "This destination is expected to be closed when you arrive."

    # Bhimgad WLS (hours unknown) -> Opening information unavailable
    bhimgad_coords = by_id["VEN-BGM-BHIMGAD-WLS"].coordinates.model_dump(mode="json")
    unk_resp = client.post(
        "/crowd/directions-route",
        json={
            "origin_coordinates": {"latitude": 15.838, "longitude": 74.505, "is_verified": True},
            "destination_coordinates": bhimgad_coords,
            "departure_time": "2026-09-12T10:00:00+05:30",
            "venue_id": "VEN-BGM-BHIMGAD-WLS",
        },
    ).json()
    assert unk_resp["opening_status_label"] == "Opening information unavailable"
