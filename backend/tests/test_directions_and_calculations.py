"""Tests for road route geometry, OSRM fallback, arrival time, opening hours warning, and /crowd/directions-route."""

import json
from typing import Any

from fastapi.testclient import TestClient
import httpx
import pytest

from models.schemas import Coordinates
import routes.crowd_predictor as crowd_predictor_route
from services.location_service import (
    LocationService,
    OpenRouteServiceProvider,
    OsrmPublicRoutingProvider,
    OsmNominatimGeocodingProvider,
)


def test_ors_polyline5_decoding_and_osrm_geojson_geometry(
    verified_origin: Coordinates,
    verified_destination: Coordinates,
) -> None:
    # Encoded polyline5 for [(12.9716, 77.5946), (12.9352, 77.6245)]
    # Check round-trip accuracy using known polyline string "_p~iF~ps|U_ulLnnqC_mqNvxq`@"
    def ors_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "routes": [
                    {
                        "summary": {"distance": 12400.0, "duration": 2700.0},
                        "geometry": "_p~iF~ps|U_ulLnnqC_mqNvxq`@",
                    }
                ]
            },
        )

    ors_client = httpx.Client(transport=httpx.MockTransport(ors_handler))
    ors = OpenRouteServiceProvider(http_client=ors_client)
    res_ors = ors.fetch_route_metrics(verified_origin, verified_destination, api_key="test-key")
    assert res_ors.available is True
    assert res_ors.road_distance_km == 12.4
    assert res_ors.estimated_travel_time_minutes == 45
    assert res_ors.route_geometry is not None
    assert len(res_ors.route_geometry) == 3
    assert res_ors.route_geometry[0] == pytest.approx([38.5, -120.2], abs=1e-4)

    # OSRM GeoJSON [lon, lat] -> [lat, lon] conversion
    def osrm_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "routes": [
                    {
                        "distance": 18250.0,
                        "duration": 1860.0,
                        "geometry": {
                            "type": "LineString",
                            "coordinates": [
                                [74.5100, 15.8500],
                                [74.6000, 15.9500],
                                [74.7770, 16.1924],
                            ],
                        },
                    }
                ]
            },
        )

    osrm_client = httpx.Client(transport=httpx.MockTransport(osrm_handler))
    osrm = OsrmPublicRoutingProvider(http_client=osrm_client)
    res_osrm = osrm.fetch_route_metrics(verified_origin, verified_destination)
    assert res_osrm.available is True
    assert res_osrm.distance_type == "road_routing"
    assert res_osrm.road_distance_km == 18.25
    assert res_osrm.estimated_travel_time_minutes == 31
    assert res_osrm.provider == "osrm_openstreetmap"
    assert res_osrm.route_geometry == [
        [15.85, 74.51],
        [15.95, 74.6],
        [16.1924, 74.777],
    ]


def test_directions_route_endpoint_gps_manual_and_failure_cases(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def osrm_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "routes": [
                    {
                        "distance": 12400.0,
                        "duration": 2700.0,  # 45 min
                        "geometry": {
                            "type": "LineString",
                            "coordinates": [[74.505, 15.838], [74.7909, 15.6005]],
                        },
                    }
                ]
            },
        )

    def nom_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=[
                {
                    "lat": "15.8380",
                    "lon": "74.5050",
                    "display_name": "Tilakwadi, Belagavi, Karnataka, India",
                    "addresstype": "suburb",
                    "osm_type": "node",
                    "osm_id": 123,
                }
            ],
        )

    mocked_loc = LocationService(
        routing_provider=OsrmPublicRoutingProvider(
            http_client=httpx.Client(transport=httpx.MockTransport(osrm_handler))
        ),
        geocoding_provider=OsmNominatimGeocodingProvider(
            http_client=httpx.Client(transport=httpx.MockTransport(nom_handler))
        ),
    )
    monkeypatch.setattr(crowd_predictor_route, "LocationService", lambda: mocked_loc)

    # 1. GPS origin + departure 6:00 PM -> arrival 6:45 PM
    gps_resp = client.post(
        "/crowd/directions-route",
        json={
            "origin_coordinates": {"latitude": 15.838, "longitude": 74.505, "is_verified": True},
            "destination_coordinates": {"latitude": 15.6005, "longitude": 74.7909, "is_verified": True},
            "departure_time": "2026-12-29T18:00:00+05:30",
        },
    )
    assert gps_resp.status_code == 200
    g = gps_resp.json()
    assert g["available"] is True
    assert g["road_distance_km"] == 12.4
    assert g["estimated_travel_time_minutes"] == 45
    assert g["expected_arrival_at_ist"].startswith("2026-12-29T18:45:00")
    assert g["route_geometry"] == [[15.838, 74.505], [15.6005, 74.7909]]

    # 2. Manual locality origin
    man_resp = client.post(
        "/crowd/directions-route",
        json={
            "origin_text": "Tilakwadi, Belagavi",
            "destination_coordinates": {"latitude": 15.6005, "longitude": 74.7909, "is_verified": True},
            "departure_time": "2026-12-29T18:00:00+05:30",
        },
    )
    assert man_resp.status_code == 200
    m = man_resp.json()
    assert m["available"] is True
    assert m["origin_resolved"] is True
    assert m["road_distance_km"] == 12.4

    # 3. Missing origin -> honest unavailable (never invents distance)
    miss_resp = client.post(
        "/crowd/directions-route",
        json={
            "destination_coordinates": {"latitude": 15.6005, "longitude": 74.7909, "is_verified": True},
        },
    )
    assert miss_resp.status_code == 200
    assert miss_resp.json()["available"] is False
    assert miss_resp.json()["road_distance_km"] is None

    # 4. Routing API failure -> honest unavailable (never falls back to Haversine as road distance)
    failing_loc = LocationService(
        routing_provider=OsrmPublicRoutingProvider(
            http_client=httpx.Client(
                transport=httpx.MockTransport(lambda req: httpx.Response(503))
            )
        ),
    )
    monkeypatch.setattr(crowd_predictor_route, "LocationService", lambda: failing_loc)
    fail_resp = client.post(
        "/crowd/directions-route",
        json={
            "origin_coordinates": {"latitude": 15.838, "longitude": 74.505, "is_verified": True},
            "destination_coordinates": {"latitude": 15.6005, "longitude": 74.7909, "is_verified": True},
        },
    )
    assert fail_resp.status_code == 200
    f = fail_resp.json()
    assert f["available"] is False
    assert f["road_distance_km"] is None
    assert f["expected_arrival_at_ist"] is None


def test_belagavi_preview_arrival_and_after_closing_warning_with_route(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import routes.belagavi_preview as bp_route

    def osrm_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "routes": [
                    {
                        "distance": 42500.0,
                        "duration": 2700.0,  # 45 min
                        "geometry": {
                            "type": "LineString",
                            "coordinates": [[74.505, 15.838], [74.7909, 15.6005]],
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
    monkeypatch.setattr(bp_route, "LocationService", lambda: mocked_loc)

    # Override VenueRecommendationService construction inside belagavi_preview so it uses mocked_loc
    from services.venue_recommendation_service import VenueRecommendationService

    orig_init = VenueRecommendationService.__init__

    def patched_init(self, *args: Any, **kwargs: Any) -> None:
        kwargs["location_service"] = mocked_loc
        orig_init(self, *args, **kwargs)

    monkeypatch.setattr(VenueRecommendationService, "__init__", patched_init)

    resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Tilakwadi, Belagavi",
            "coordinates": {"latitude": 15.838, "longitude": 74.505, "is_verified": True},
            "available_time_minutes": 300,
            "budget": "500",
            "group_size": 2,
            "interests": ["fort"],
            "max_distance_km": 80,
            "include_unknown_prices": True,
            # Kittur Fort closes 05:30 PM -> 5:15 PM departure + 45 min drive = 6:00 PM arrival (after closing)
            "departure_time": "2026-12-29T17:15:00+05:30",
        },
    )
    assert resp.status_code == 200
    by_id = {r["venue"]["id"]: r for r in resp.json()["recommendations"]}
    kittur = by_id["VEN-BGM-KITTUR-FORT"]
    assert kittur["distance_type"] == "road_routing"
    assert kittur["distance_km"] == 42.5
    assert kittur["outbound_travel_minutes"] == 45
    assert kittur["expected_arrival_at_ist"].startswith("2026-12-29T18:00:00")
    assert kittur["published_hours_status"] == "after_closing"
    assert kittur["published_hours_warning"] is not None
    assert kittur["outbound_route_geometry"] == [[15.838, 74.505], [15.6005, 74.7909]]
    assert kittur["belagavi_peak_crowd_prediction"]["crowd_level"] in {
        "Low",
        "Moderate",
        "High",
        "Very High",
    }
