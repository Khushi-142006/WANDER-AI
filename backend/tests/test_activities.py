"""Tests for the GET /activities retrieval endpoint."""

from fastapi.testclient import TestClient
import pytest

from models.schemas import ActivityCategory


def test_get_all_sample_activities(client: TestClient) -> None:
    """GET /activities without filters should return all 9 sample records."""
    response = client.get("/activities")
    assert response.status_code == 200

    payload = response.json()
    assert payload["total"] == 9
    assert payload["contains_sample_data"] is True
    assert len(payload["activities"]) == 9

    first = payload["activities"][0]
    for required_field in (
        "id",
        "name",
        "category",
        "location",
        "estimated_cost",
        "estimated_duration_minutes",
        "min_group_size",
        "max_group_size",
        "interest_tags",
        "weather_suitability",
        "is_sample_data",
        "data_source",
    ):
        assert required_field in first
    assert all(item["is_sample_data"] is True for item in payload["activities"])


@pytest.mark.parametrize(
    "category",
    [
        ActivityCategory.ADVENTURE.value,
        ActivityCategory.THEMED.value,
        ActivityCategory.ACTIVITY.value,
    ],
)
def test_get_activities_by_each_category(client: TestClient, category: str) -> None:
    """Each of the 3 Feature 1 categories should return 3 matching sample activities."""
    response = client.get("/activities", params={"category": category})
    assert response.status_code == 200

    payload = response.json()
    assert payload["total"] == 3
    assert len(payload["activities"]) == 3
    assert all(item["category"] == category for item in payload["activities"])


def test_filter_activities_by_interest_case_insensitive(client: TestClient) -> None:
    """Interest filtering should be case-insensitive and match tag membership."""
    response = client.get("/activities", params={"interest": "Nature"})
    assert response.status_code == 200

    payload = response.json()
    assert payload["total"] == 3
    assert all("nature" in item["interest_tags"] for item in payload["activities"])


def test_combine_category_and_interest_filters(client: TestClient) -> None:
    """Supplying both category and interest should apply both filters together."""
    response = client.get(
        "/activities",
        params={"category": "Adventure Finder", "interest": "nature"},
    )
    assert response.status_code == 200

    payload = response.json()
    assert payload["total"] == 2
    assert {item["id"] for item in payload["activities"]} == {
        "ACT-ADV-001",
        "ACT-ADV-002",
    }


def test_reject_invalid_category(client: TestClient) -> None:
    """Unknown categories should return a 422 validation error."""
    response = client.get("/activities", params={"category": "Nightlife Finder"})
    assert response.status_code == 422


@pytest.mark.parametrize("bad_interest", ["", "   "])
def test_reject_empty_or_whitespace_interest(
    client: TestClient, bad_interest: str
) -> None:
    """Empty or whitespace-only interest parameters should not be silently ignored."""
    response = client.get("/activities", params={"interest": bad_interest})
    assert response.status_code == 422


def test_zero_matches_returns_empty_list(client: TestClient) -> None:
    """A valid filter with no matches should return 200 with total=0 and empty list."""
    response = client.get("/activities", params={"interest": "skydiving"})
    assert response.status_code == 200

    payload = response.json()
    assert payload == {
        "total": 0,
        "contains_sample_data": False,
        "activities": [],
    }
