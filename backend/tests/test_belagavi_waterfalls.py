"""Comprehensive tests for expanded Belagavi & border waterfalls and filtering behavior."""

from math import atan2, cos, radians, sin, sqrt
from typing import Any

from fastapi.testclient import TestClient
import httpx
import pytest

from data import DEFAULT_BELAGAVI_DATASET_PATH, load_real_world_venues_and_offerings
from models.schemas import DiscoveryCategory, PricingUnit, VerificationStatus
import routes.belagavi_preview as bp_route
from services.location_service import LocationService, OsrmPublicRoutingProvider
from services.venue_recommendation_service import VenueRecommendationService


ALL_16_WATERFALL_IDS = {
    "VEN-BGM-GOKAK-FALLS",
    "VEN-BGM-GODACHINMALKI-FALLS",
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

MAHARASHTRA_WATERFALL_IDS = {
    "VEN-BGM-MH-KITWAD-FALLS",
    "VEN-BGM-MH-SUNDI-FALLS",
    "VEN-BGM-MH-TILARI-FALLS",
    "VEN-BGM-MH-AMBOLI-FALLS",
}


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2 * r * atan2(sqrt(a), sqrt(1 - a))


def _install_mock_osrm_routing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Install deterministic mocked OSRM road routing derived from request coords."""

    def osrm_handler(request: httpx.Request) -> httpx.Response:
        # OSRM URL suffix: /route/v1/driving/lon1,lat1;lon2,lat2
        coords_part = request.url.path.rsplit("/", 1)[-1]
        p1, p2 = coords_part.split(";")
        lon1, lat1 = (float(x) for x in p1.split(","))
        lon2, lat2 = (float(x) for x in p2.split(","))
        straight = _haversine_km(lat1, lon1, lat2, lon2)
        road_m = max(1000.0, round(straight * 1.28 * 1000.0, 1))
        duration_s = max(180.0, round((road_m / 1000.0) / 42.0 * 3600.0, 1))
        return httpx.Response(
            200,
            json={
                "routes": [
                    {
                        "distance": road_m,
                        "duration": duration_s,
                        "geometry": {
                            "type": "LineString",
                            "coordinates": [[lon1, lat1], [lon2, lat2]],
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

    orig_init = VenueRecommendationService.__init__

    def patched_init(self, *args: Any, **kwargs: Any) -> None:
        kwargs["location_service"] = mocked_loc
        orig_init(self, *args, **kwargs)

    monkeypatch.setattr(VenueRecommendationService, "__init__", patched_init)


def test_waterfall_dataset_provenance_states_areas_and_seasonality() -> None:
    dataset = load_real_world_venues_and_offerings(DEFAULT_BELAGAVI_DATASET_PATH)
    waterfalls = [v for v in dataset.venues if v.place_type == "waterfall"]
    by_id = {v.id: v for v in waterfalls}

    assert len(waterfalls) == 16
    assert set(by_id.keys()) == ALL_16_WATERFALL_IDS

    areas = {v.geographical_area for v in waterfalls}
    assert {
        "Gokak and Eastern Belagavi",
        "Khanapur and Jamboti",
        "Chorla and Western Ghats",
        "Maharashtra Border",
        "Bailhongal and Savadatti",
    }.issubset(areas)

    for vid, venue in by_id.items():
        assert venue.is_sample_data is False
        assert venue.coordinates is not None
        assert venue.coordinates.is_verified is True
        assert DiscoveryCategory.NATURE_AND_TOURIST in venue.discovery_categories
        assert venue.seasonal_availability is not None
        if vid in MAHARASHTRA_WATERFALL_IDS:
            assert venue.location_details is not None
            assert venue.location_details.state == "Maharashtra"
        else:
            assert venue.location_details is not None
            assert venue.location_details.state == "Karnataka"

        # Unknown prices stay honest unless verified free (Gokak & Sogal)
        if vid in {"VEN-BGM-GOKAK-FALLS", "VEN-BGM-SOGAL-FALLS"}:
            assert venue.entry_charge.pricing_unit == PricingUnit.FREE
        else:
            assert venue.entry_charge.pricing_unit == PricingUnit.UNKNOWN
            assert venue.entry_charge.amount is None

        # Only Gokak, Amboli, and Sogal have verified hours text
        if vid in {"VEN-BGM-GOKAK-FALLS", "VEN-BGM-MH-AMBOLI-FALLS", "VEN-BGM-SOGAL-FALLS"}:
            assert venue.opening_hours.verification_status == VerificationStatus.VERIFIED
        else:
            assert venue.opening_hours.verification_status == VerificationStatus.UNKNOWN


@pytest.mark.parametrize(
    ("location_input", "coords", "interest", "max_dist", "expected_min_direct"),
    [
        ("Belagavi", None, "Waterfalls", 120.0, 16),
        ("Belagavi", None, "Waterfall", 120.0, 16),
        ("Belagavi", None, "Falls", 120.0, 16),
        ("Belagavi", None, "Hidden Waterfalls", 120.0, 16),
        ("Belagavi", None, "Nature", 120.0, 16),
        ("Khanapur", None, "Waterfalls", 120.0, 16),
        ("Jamboti", None, "Waterfalls", 120.0, 16),
        ("Chorla", None, "Waterfalls", 120.0, 16),
        (
            "Tilakwadi, Belagavi",
            {"latitude": 15.838, "longitude": 74.505, "is_verified": True},
            "Waterfalls",
            15.0,
            16,
        ),
        (
            "Tilakwadi, Belagavi",
            {"latitude": 15.838, "longitude": 74.505, "is_verified": True},
            "Waterfalls",
            120.0,
            16,
        ),
    ],
)
def test_ten_required_waterfall_search_scenarios(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    location_input: str,
    coords: dict[str, Any] | None,
    interest: str,
    max_dist: float,
    expected_min_direct: int,
) -> None:
    _install_mock_osrm_routing(monkeypatch)

    resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": location_input,
            "coordinates": coords,
            "available_time_minutes": 480,
            "budget": "1500",
            "group_size": 2,
            "interests": [interest],
            "preferred_categories": [],
            "max_distance_km": max_dist,
            "include_unknown_prices": True,
            "departure_time": "2026-09-12T08:00:00+05:30",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["contains_sample_data"] is False

    in_radius_direct = [
        r for r in body["recommendations"] if r["interest_match_type"] == "direct_match"
    ]
    extended_direct = [
        r for r in body["extended_interest_matches"] if r["interest_match_type"] == "direct_match"
    ]
    all_direct = in_radius_direct + extended_direct
    direct_ids = [r["venue"]["id"] for r in all_direct]

    # No duplicates allowed
    assert len(direct_ids) == len(set(direct_ids))
    # Every verified waterfall must be discoverable
    assert len(all_direct) >= expected_min_direct
    assert ALL_16_WATERFALL_IDS.issubset(set(direct_ids))

    # Non-waterfall unrelated sites must never contaminate direct waterfall matches
    if "waterfall" in interest.lower() or interest.lower() == "falls":
        for r in all_direct:
            assert r["venue"]["place_type"] == "waterfall"

    # Restrictive 15 km search from Tilakwadi puts outer waterfalls into extended_interest_matches with honest warning
    if max_dist == 15.0:
        assert len(extended_direct) == 16
        for ext in extended_direct:
            assert "Outside your selected radius." in ext["constraint_warnings"]

    # Larger 120 km search from Tilakwadi brings waterfalls inside main recommendations with Maharashtra state & crowd honesty
    if coords is not None and max_dist == 120.0:
        assert len(in_radius_direct) >= 12
        by_direct_id = {r["venue"]["id"]: r for r in all_direct}
        for mh_id in MAHARASHTRA_WATERFALL_IDS:
            assert by_direct_id[mh_id]["venue"]["location_details"]["state"] == "Maharashtra"

        # Road routes, journey times, and arrival timestamps present for in-radius matches
        for r in in_radius_direct:
            assert r["distance_type"] == "road_routing"
            assert r["distance_km"] > 0
            assert r["outbound_travel_minutes"] > 0
            assert r["expected_arrival_at_ist"] is not None

        # Trained Belagavi ML crowd model applies to Gokak, Godachinmalki, Vajrapoha; unmeasured falls stay ineligible
        assert by_direct_id["VEN-BGM-VAJRAPOHA-FALLS"]["belagavi_peak_crowd_prediction"]["crowd_level"] in {
            "Low",
            "Moderate",
            "High",
            "Very High",
        }
        assert by_direct_id["VEN-BGM-GOKAK-FALLS"]["belagavi_peak_crowd_prediction"]["crowd_level"] in {
            "Low",
            "Moderate",
            "High",
            "Very High",
        }
        assert by_direct_id["VEN-BGM-CHIKHALE-FALLS"]["belagavi_peak_crowd_prediction"] is None
        assert by_direct_id["VEN-BGM-CHIKHALE-FALLS"]["crowd_estimate"]["crowd_estimate_status"] == "insufficient_data"


def test_sample_recommendations_remain_isolated_from_belagavi_waterfalls(
    client: TestClient,
) -> None:
    resp = client.post(
        "/venue-recommendations",
        json={
            "location": "Sample Central Zone",
            "available_time_minutes": 180,
            "budget": "1000",
            "group_size": 2,
            "interests": ["waterfalls"],
            "max_distance_km": 50,
            "include_unknown_prices": True,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["contains_sample_data"] is True
    sample_ids = {r["venue"]["id"] for r in body["recommendations"]} | {
        r["venue"]["id"] for r in body.get("extended_interest_matches", [])
    }
    assert ALL_16_WATERFALL_IDS.isdisjoint(sample_ids)


def test_directions_route_endpoint_works_for_newly_added_waterfalls(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import routes.crowd_predictor as cp_route

    def osrm_handler(request: httpx.Request) -> httpx.Response:
        coords_part = request.url.path.rsplit("/", 1)[-1]
        p1, p2 = coords_part.split(";")
        lon1, lat1 = (float(x) for x in p1.split(","))
        lon2, lat2 = (float(x) for x in p2.split(","))
        straight = _haversine_km(lat1, lon1, lat2, lon2)
        road_m = round(straight * 1.3 * 1000.0, 1)
        duration_s = round((road_m / 1000.0) / 40.0 * 3600.0, 1)
        return httpx.Response(
            200,
            json={
                "routes": [
                    {
                        "distance": road_m,
                        "duration": duration_s,
                        "geometry": {
                            "type": "LineString",
                            "coordinates": [[lon1, lat1], [lon2, lat2]],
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

    dataset = load_real_world_venues_and_offerings(DEFAULT_BELAGAVI_DATASET_PATH)
    by_id = {v.id: v for v in dataset.venues}
    for vid in sorted(ALL_16_WATERFALL_IDS):
        coords = by_id[vid].coordinates
        assert coords is not None
        res = client.post(
            "/crowd/directions-route",
            json={
                "origin_coordinates": {"latitude": 15.838, "longitude": 74.505, "is_verified": True},
                "destination_coordinates": {
                    "latitude": coords.latitude,
                    "longitude": coords.longitude,
                    "is_verified": True,
                },
                "departure_time": "2026-09-12T08:00:00+05:30",
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["available"] is True
        assert body["provider"] == "osrm_openstreetmap"
        assert body["road_distance_km"] > 0
        assert body["estimated_travel_time_minutes"] > 0
        assert body["expected_arrival_at_ist"] is not None
        assert len(body["route_geometry"]) >= 2


def test_excluded_interest_matches_preserve_accurate_constraint_categories_and_venues(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_mock_osrm_routing(monkeypatch)

    # 1. Radius exclusion classifies under 'radius' and retains full venue + availability warnings
    rad_resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Tilakwadi, Belagavi",
            "coordinates": {"latitude": 15.838, "longitude": 74.505, "is_verified": True},
            "available_time_minutes": 480,
            "budget": "1500",
            "group_size": 2,
            "interests": ["Waterfalls"],
            "max_distance_km": 12.0,
            "include_unknown_prices": True,
        },
    )
    assert rad_resp.status_code == 200
    rad_body = rad_resp.json()
    assert len(rad_body["excluded_interest_matches"]) == 16
    for ex in rad_body["excluded_interest_matches"]:
        assert ex["constraint_category"] == "radius"
        assert ex["constraint_label"] == "Outside Selected Radius"
        assert ex["venue"] is not None
        assert ex["venue"]["id"] in ALL_16_WATERFALL_IDS
        if ex["venue"]["id"] == "VEN-BGM-CHIKHALE-FALLS":
            assert "Entry price unavailable" in ex["unavailable_warnings"]
            assert "Opening hours unavailable" in ex["unavailable_warnings"]
            assert "Current water flow unavailable" in ex["unavailable_warnings"]

    # 2. Unknown price filter without include_unknown_prices classifies as 'budget', while verified free Gokak & Sogal pass
    bud_resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Belagavi",
            "available_time_minutes": 480,
            "budget": "500",
            "group_size": 2,
            "interests": ["Waterfalls"],
            "max_distance_km": 120.0,
            "include_unknown_prices": False,
        },
    )
    assert bud_resp.status_code == 200
    bud_body = bud_resp.json()
    passed_ids = {r["venue"]["id"] for r in bud_body["recommendations"]}
    assert "VEN-BGM-GOKAK-FALLS" in passed_ids
    assert "VEN-BGM-SOGAL-FALLS" in passed_ids
    assert len(bud_body["excluded_interest_matches"]) == 14
    for ex in bud_body["excluded_interest_matches"]:
        assert ex["constraint_category"] == "budget"

    # 3. Tight available_time_minutes with verified origin coordinates classifies as 'available_time'
    time_resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Tilakwadi, Belagavi",
            "coordinates": {"latitude": 15.838, "longitude": 74.505, "is_verified": True},
            "available_time_minutes": 20,
            "budget": "500",
            "group_size": 2,
            "interests": ["Waterfalls"],
            "max_distance_km": 120.0,
            "include_unknown_prices": True,
        },
    )
    assert time_resp.status_code == 200
    time_body = time_resp.json()
    assert len(time_body["excluded_interest_matches"]) == 16
    assert all(
        ex["constraint_category"] == "available_time"
        for ex in time_body["excluded_interest_matches"]
    )
    # Time-excluded matches still carry verified road distance & ETA when route ran
    assert all(
        ex["distance_type"] == "road_routing"
        and ex["distance_km"] > 0
        and ex["outbound_travel_minutes"] > 0
        and ex["expected_arrival_at_ist"] is not None
        and "May exceed available time." in ex["constraint_warnings"]
        for ex in time_body["excluded_interest_matches"]
    )


def test_waterfall_dynamic_radii_10km_30km_120km_no_duplicates_and_complete_coverage(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_mock_osrm_routing(monkeypatch)

    counts_by_radius: list[tuple[float, set[str], set[str]]] = []
    for radius_km in (10.0, 30.0, 120.0):
        resp = client.post(
            "/belagavi-preview-recommendations",
            json={
                "location": "Tilakwadi, Belagavi",
                "coordinates": {"latitude": 15.838, "longitude": 74.505, "is_verified": True},
                "available_time_minutes": 480,
                "budget": "500",
                "group_size": 2,
                "interests": ["Waterfalls"],
                "max_distance_km": radius_km,
                "include_unknown_prices": True,
                "departure_time": "2026-09-12T08:00:00+05:30",
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        primary_ids = [
            r["venue"]["id"]
            for r in body["recommendations"]
            if r["venue"]["place_type"] == "waterfall"
        ]
        remaining_ids = [
            ex["venue_id"]
            for ex in body["excluded_interest_matches"]
            if ex.get("venue") and ex["venue"]["place_type"] == "waterfall"
        ]
        # Zero duplicates within or across sections
        assert len(primary_ids) == len(set(primary_ids))
        assert len(remaining_ids) == len(set(remaining_ids))
        assert set(primary_ids).isdisjoint(set(remaining_ids))
        # Together both sections always cover 100% of the 16 waterfalls
        assert set(primary_ids) | set(remaining_ids) == ALL_16_WATERFALL_IDS
        counts_by_radius.append((radius_km, set(primary_ids), set(remaining_ids)))

    p10, p30, p120 = (item[1] for item in counts_by_radius)
    r10, r30, r120 = (item[2] for item in counts_by_radius)
    assert len(p10) == 0 and len(r10) == 16
    assert 0 < len(p30) < len(p120)
    assert p10 <= p30 <= p120
    assert r120 <= r30 <= r10
    assert len(p120) == 16 and len(r120) == 0


def test_complete_waterfall_catalogue_never_drops_waterfalls_when_all_outside_radius(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every dataset waterfall appears exactly once even when 0 waterfalls fit the selected radius."""
    _install_mock_osrm_routing(monkeypatch)

    dataset = load_real_world_venues_and_offerings(DEFAULT_BELAGAVI_DATASET_PATH)
    dataset_wf_ids = [v.id for v in dataset.venues if v.place_type == "waterfall"]
    assert len(dataset_wf_ids) == len(set(dataset_wf_ids))
    assert set(dataset_wf_ids) == ALL_16_WATERFALL_IDS

    # Dedicated unfiltered catalogue endpoint matches dataset IDs 1-for-1
    cat_resp = client.get("/belagavi-preview-recommendations/waterfalls")
    assert cat_resp.status_code == 200
    cat_body = cat_resp.json()
    assert cat_body["total_waterfalls"] == len(dataset_wf_ids)
    assert set(cat_body["waterfall_ids"]) == set(dataset_wf_ids)

    # Restrictive 5 km search from Tilakwadi puts 0 waterfalls in recommendations,
    # yet all_waterfalls_catalogue still returns every dataset waterfall exactly once
    resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Tilakwadi, Belagavi",
            "coordinates": {"latitude": 15.838, "longitude": 74.505, "is_verified": True},
            "available_time_minutes": 90,
            "budget": "100",
            "group_size": 2,
            "interests": ["Waterfalls"],
            "max_distance_km": 5.0,
            "include_unknown_prices": False,
            "departure_time": "2026-09-12T08:00:00+05:30",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["recommendations"]) == 0

    catalogue = body["all_waterfalls_catalogue"]
    catalogue_ids = [item["venue"]["id"] for item in catalogue]
    assert len(catalogue_ids) == len(set(catalogue_ids))
    assert set(catalogue_ids) == set(dataset_wf_ids)
    assert all(
        len(item["constraint_warnings"]) >= 1
        for item in catalogue
    )

    # Explore Destinations mode without waterfall interest also retains the complete waterfall catalogue
    explore_resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Panaji, Goa",
            "coordinates": {"latitude": 15.4909, "longitude": 73.8278, "is_verified": True},
            "available_time_minutes": 180,
            "budget": "500",
            "group_size": 2,
            "interests": [],
            "surprise_me": True,
            "max_distance_km": 50.0,
            "include_unknown_prices": True,
        },
    )
    assert explore_resp.status_code == 200
    explore_ids = [item["venue"]["id"] for item in explore_resp.json()["all_waterfalls_catalogue"]]
    assert len(explore_ids) == len(set(explore_ids))
    assert set(explore_ids) == set(dataset_wf_ids)
