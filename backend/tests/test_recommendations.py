"""Tests for POST /recommendations and RecommendationService rule logic."""

from fastapi.testclient import TestClient
import pytest

from models.schemas import Activity, Coordinates, RecommendationRequest
from services.config import ExternalServicesConfig
from services.location_service import DistanceResult, LocationService
from services.recommendation_service import RecommendationService


class _StubMapsRoutingProvider:
    """Deterministic mock Maps routing provider for verified travel-time tests."""

    provider_name = "stub_maps_router"

    def fetch_route_metrics(
        self,
        origin: Coordinates,
        destination: Coordinates,
        api_key: str,
    ) -> DistanceResult:
        # Destinations north of lat 13.0 take 25 min one-way (50 min round-trip);
        # nearer destinations take 10 min one-way (20 min round-trip).
        one_way = 25 if destination.latitude > 13.0 else 10
        return DistanceResult(
            available=True,
            distance_type="road_routing",
            straight_line_distance_km=None,
            road_distance_km=4.5,
            estimated_travel_time_minutes=one_way,
            is_live_maps_data=True,
            provider=self.provider_name,
            message="Stub verified routing metrics.",
        )


def test_valid_recommendation_request(
    client: TestClient, isolated_unconfigured_env: None
) -> None:
    """Valid POST /recommendations returns ranked sample recommendations and metadata."""
    response = client.post(
        "/recommendations",
        json={
            "location": "Sample City Center",
            "available_time_minutes": 120,
            "budget": 700,
            "group_size": 2,
            "interests": ["art", "crafts"],
            "max_distance_km": 10,
        },
    )
    assert response.status_code == 200

    payload = response.json()
    assert payload["total_matches"] == len(payload["recommendations"])
    assert payload["total_matches"] > 0
    assert payload["contains_sample_data"] is True
    assert "weather_context" in payload
    assert "message" in payload and payload["message"]

    for item in payload["recommendations"]:
        assert 0.0 <= item["match_score"] <= 100.0
        assert item["is_sample_data"] is True
        assert item["suitability_reasons"]
        assert item["estimated_group_cost"] == round(item["estimated_cost"] * 2, 2)


def test_per_person_budget_filtering(
    client: TestClient, isolated_unconfigured_env: None
) -> None:
    """Budget filters against per-person cost while also reporting total group cost."""
    group_size = 4
    budget = 300.0
    response = client.post(
        "/recommendations",
        json={
            "location": "Sample Center",
            "available_time_minutes": 240,
            "budget": budget,
            "group_size": group_size,
        },
    )
    assert response.status_code == 200

    recs = response.json()["recommendations"]
    assert len(recs) == 4
    for item in recs:
        assert item["estimated_cost"] <= budget
        assert item["estimated_group_cost"] == round(
            item["estimated_cost"] * group_size, 2
        )
    assert any(item["estimated_group_cost"] == 1200.0 for item in recs)


def test_group_capacity_filtering(
    client: TestClient, isolated_unconfigured_env: None
) -> None:
    """Activities outside [min_group_size, max_group_size] must be excluded."""
    big_group = client.post(
        "/recommendations",
        json={
            "location": "Sample Zone",
            "available_time_minutes": 240,
            "budget": 2000,
            "group_size": 12,
        },
    )
    assert big_group.status_code == 200
    big_ids = {item["id"] for item in big_group.json()["recommendations"]}
    assert big_ids == {"ACT-ACT-003", "ACT-THM-003", "ACT-THM-001"}

    solo = client.post(
        "/recommendations",
        json={
            "location": "Sample Zone",
            "available_time_minutes": 240,
            "budget": 2000,
            "group_size": 1,
        },
    )
    assert solo.status_code == 200
    solo_ids = {item["id"] for item in solo.json()["recommendations"]}
    # ACT-THM-002 requires min_group_size=2
    assert "ACT-THM-002" not in solo_ids


def test_activity_duration_filtering(
    client: TestClient, isolated_unconfigured_env: None
) -> None:
    """Activities longer than available_time_minutes must be excluded."""
    response = client.post(
        "/recommendations",
        json={
            "location": "Sample Zone",
            "available_time_minutes": 60,
            "budget": 2000,
            "group_size": 2,
        },
    )
    assert response.status_code == 200

    recs = response.json()["recommendations"]
    assert len(recs) == 3
    assert all(item["estimated_duration_minutes"] <= 60 for item in recs)


def test_verified_round_trip_travel_time_filtering(
    sample_activities: list[Activity],
    verified_origin: Coordinates,
    isolated_unconfigured_env: None,
) -> None:
    """
    When verified road routing is available, outbound + activity + return
    must fit within available_time_minutes.
    """
    # ACT-THM-003 has duration 60 min
    base_activity = next(a for a in sample_activities if a.id == "ACT-THM-003")
    near_activity = base_activity.model_copy(
        update={
            "id": "TEST-NEAR",
            "coordinates": Coordinates(latitude=12.98, longitude=77.60, is_verified=True),
        }
    )
    far_activity = base_activity.model_copy(
        update={
            "id": "TEST-FAR",
            "coordinates": Coordinates(latitude=13.10, longitude=77.60, is_verified=True),
        }
    )

    location_service = LocationService(
        config=ExternalServicesConfig(None, None, "stub_maps_router", "stub-key"),
        routing_provider=_StubMapsRoutingProvider(),
    )
    service = RecommendationService(
        activities=[near_activity, far_activity],
        location_service=location_service,
    )

    request = RecommendationRequest(
        location="Verified Origin",
        coordinates=verified_origin,
        available_time_minutes=90,  # near: 60+20=80 fits; far: 60+50=110 exceeds 90
        budget=1000,
        group_size=2,
    )
    response = service.recommend(request)

    assert response.travel_time_data_available is True
    assert response.total_matches == 1
    match = response.recommendations[0]
    assert match.id == "TEST-NEAR"
    assert match.travel_time_status == "verified"
    assert match.time_fit_status == "confirmed_complete_outing"
    assert match.estimated_round_trip_travel_minutes == 20
    assert match.total_outing_minutes == 80
    assert match.distance_type == "road_routing"


def test_unknown_travel_time_returns_conditional_match(
    client: TestClient, isolated_unconfigured_env: None
) -> None:
    """Without routing data, matches are clearly marked conditional and unverified."""
    response = client.post(
        "/recommendations",
        json={
            "location": "Sample Zone",
            "available_time_minutes": 120,
            "budget": 1000,
            "group_size": 2,
        },
    )
    assert response.status_code == 200

    payload = response.json()
    assert payload["travel_time_data_available"] is False
    for item in payload["recommendations"]:
        assert item["travel_time_status"] == "unavailable"
        assert item["time_fit_status"] == "conditional_activity_only"
        assert item["estimated_round_trip_travel_minutes"] is None
        assert item["total_outing_minutes"] is None


def test_interest_based_ranking(
    client: TestClient, isolated_unconfigured_env: None
) -> None:
    """Activities matching requested interests must rank above non-matching ones."""
    response = client.post(
        "/recommendations",
        json={
            "location": "Sample Zone",
            "available_time_minutes": 120,
            "budget": 1000,
            "group_size": 2,
            "interests": ["art", "crafts"],
        },
    )
    assert response.status_code == 200

    recs = response.json()["recommendations"]
    assert recs[0]["id"] == "ACT-ACT-001"
    assert recs[0]["match_score"] > recs[1]["match_score"]
    scores = [item["match_score"] for item in recs]
    assert scores == sorted(scores, reverse=True)
    assert all(0.0 <= score <= 100.0 for score in scores)


def test_preferred_category_filtering(
    client: TestClient, isolated_unconfigured_env: None
) -> None:
    """Supplying preferred_categories should exclude activities from other categories."""
    response = client.post(
        "/recommendations",
        json={
            "location": "Sample Zone",
            "available_time_minutes": 240,
            "budget": 2000,
            "group_size": 2,
            "preferred_categories": ["Adventure Finder"],
        },
    )
    assert response.status_code == 200

    payload = response.json()
    assert payload["total_matches"] == 3
    assert all(
        item["category"] == "Adventure Finder" for item in payload["recommendations"]
    )


def test_missing_weather_handling(
    client: TestClient, isolated_unconfigured_env: None
) -> None:
    """Missing weather info must not be invented and must not reject activities."""
    response = client.post(
        "/recommendations",
        json={
            "location": "Sample Zone",
            "available_time_minutes": 240,
            "budget": 2000,
            "group_size": 2,
        },
    )
    assert response.status_code == 200

    payload = response.json()
    weather = payload["weather_context"]
    assert weather["available"] is False
    assert weather["status"] == "unavailable"
    assert weather["condition"] is None
    assert weather["is_live_data"] is False
    assert payload["total_matches"] == 9
    assert all(
        item["weather_data_status"] == "unavailable"
        for item in payload["recommendations"]
    )


def test_no_matching_activities(
    client: TestClient, isolated_unconfigured_env: None
) -> None:
    """When nothing fits, return 200 with zero matches and a helpful message."""
    response = client.post(
        "/recommendations",
        json={
            "location": "Sample Zone",
            "available_time_minutes": 30,
            "budget": 0,
            "group_size": 2,
        },
    )
    assert response.status_code == 200

    payload = response.json()
    assert payload["total_matches"] == 0
    assert payload["recommendations"] == []
    assert payload["contains_sample_data"] is False
    assert "No activities matched" in payload["message"]


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"location": "   ", "available_time_minutes": 60, "budget": 500, "group_size": 2},
        {"location": "City", "available_time_minutes": 0, "budget": 500, "group_size": 2},
        {"location": "City", "available_time_minutes": 60, "budget": -1, "group_size": 2},
        {"location": "City", "available_time_minutes": 60, "budget": 500, "group_size": 0},
        {
            "location": "City",
            "available_time_minutes": 60,
            "budget": 500,
            "group_size": 2,
            "preferred_categories": ["Unknown Category"],
        },
        {"available_time_minutes": 60, "budget": 500, "group_size": 2},
    ],
)
def test_invalid_recommendation_requests(
    client: TestClient, bad_payload: dict
) -> None:
    """Missing or invalid request fields should be rejected with 422."""
    response = client.post("/recommendations", json=bad_payload)
    assert response.status_code == 422
