"""Tests for WANDER-AI official WR0001-WR0037 tourist crowd annual dataset and predictor."""

from fastapi.testclient import TestClient
import pytest

from data.crowd_dataset import load_tourist_crowd_annual_dataset
from services.crowd_predictor_service import CrowdPredictorService


def test_annual_dataset_loads_all_37_records_and_enforces_hourly_ineligibility() -> None:
    records = load_tourist_crowd_annual_dataset()
    assert len(records) == 37
    assert records[0].record_id == "WR0001"
    assert records[-1].record_id == "WR0037"
    assert all(r.observation_type == "annual" for r in records)
    assert all(r.hourly_training_eligible is False for r in records)

    by_id = {r.record_id: r for r in records}
    assert by_id["WR0001"].total_visitors == 305048773
    assert by_id["WR0002"].total_visitors == 320957820
    assert by_id["WR0027"].total_visitors == 233487
    assert by_id["WR0029"].total_visitors == 325000
    assert by_id["WR0035"].total_visitors == 972303

    svc = CrowdPredictorService()
    with pytest.raises(ValueError, match="hourly_training_eligible=True"):
        svc.train_hourly_model_if_eligible(records)


def test_crowd_endpoints_return_verified_benchmarks(client: TestClient) -> None:
    health = client.get("/crowd/health")
    assert health.status_code == 200
    h = health.json()
    assert h["dataset_record_count"] == 37
    assert h["hourly_training_eligible_records"] == 0
    assert h["hourly_model_status"] == "not_trained_annual_only"

    ds = client.get("/crowd/dataset")
    assert ds.status_code == 200
    assert ds.json()["total_records"] == 37

    bel = client.get("/crowd/belagavi-benchmarks")
    assert bel.status_code == 200
    assert len(bel.json()["attractions"]) == 11

    asi = client.get("/crowd/asi-monuments")
    assert asi.status_code == 200
    assert len(asi.json()["monuments"]) == 24


def test_belagavi_preview_includes_crowd_estimates_and_visiting_order(
    client: TestClient,
    isolated_unconfigured_env: None,
) -> None:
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

    summary = payload["crowd_predictor_summary"]
    assert summary["dataset_record_count"] == 37
    assert summary["hourly_training_eligible_records"] == 0
    assert summary["hourly_model_status"] == "not_trained_annual_only"
    assert summary["matched_venues_with_annual_data"] == 3

    by_venue = {rec["venue"]["id"]: rec for rec in payload["recommendations"]}

    kamala = by_venue["VEN-BGM-KAMALA-BASADI"]["crowd_estimate"]
    assert kamala["crowd_estimate_status"] == "annual_reference_only"
    assert kamala["record_id"] == "WR0027"
    assert kamala["annual_visitors"] == 233487
    assert kamala["crowd_level"] == "Moderate"
    assert kamala["hourly_prediction_status"] == "insufficient_data"

    kapileshwar = by_venue["VEN-BGM-KAPILESHWARA-TEMPLE"]["crowd_estimate"]
    assert kapileshwar["record_id"] == "WR0029"
    assert kapileshwar["annual_visitors"] == 325000
    assert kapileshwar["crowd_level"] == "Very High"

    rajhansgad = by_venue["VEN-BGM-RAJHANSGAD-FORT"]["crowd_estimate"]
    assert rajhansgad["record_id"] == "WR0035"
    assert rajhansgad["annual_visitors"] == 972303
    assert rajhansgad["crowd_level"] == "Very High"

    # Kittur Fort & Palace must NOT be falsely matched to Kittur Zoo (WR0030)
    kittur = by_venue["VEN-BGM-KITTUR-FORT"]["crowd_estimate"]
    assert kittur["crowd_estimate_status"] == "insufficient_data"
    assert kittur["crowd_level"] == "Insufficient data"

    order = payload["suggested_visiting_order"]
    assert len(order) == len(payload["recommendations"])
    assert [s["stop_number"] for s in order] == list(range(1, len(order) + 1))


def test_karnataka_and_india_heatmap_endpoint(
    client: TestClient,
    monkeypatch,
) -> None:
    ka_resp = client.post(
        "/crowd/explore-heatmap",
        json={"destination": "Karnataka", "hour": 11, "include_synthetic_preview": False},
    )
    assert ka_resp.status_code == 200
    ka = ka_resp.json()
    assert ka["total_matches"] >= 12
    assert len(ka["heatmap_points"]) >= 12
    assert ka["is_synthetic_preview"] is False
    for pt in ka["heatmap_points"]:
        assert 0.0 <= pt[2] <= 1.0

    from services.geoapify_service import GeoapifyService

    def fake_discover(self, destination: str, ttl_hours: int = 24, force_refresh: bool = False, category_key: str = "all"):
        return {
            "destination": "Jaipur, Rajasthan, India",
            "center": {"display_name": "Jaipur, Rajasthan, India", "city": "Jaipur", "lat": 26.9155, "lon": 75.8190},
            "attractions": [
                {
                    "external_id": "geo-amber",
                    "name": "Amber Fort",
                    "city": "Jaipur",
                    "category": "Heritage",
                    "latitude": 26.9855,
                    "longitude": 75.8513,
                    "address": "Amer, Jaipur",
                    "opening_hours": "Mo-Su 08:00-17:30",
                    "data_source": "geoapify",
                }
            ],
            "cached": True,
        }

    monkeypatch.setattr(GeoapifyService, "discover_destination", fake_discover)

    real_only = client.post(
        "/crowd/explore-heatmap",
        json={"destination": "Jaipur", "hour": 11, "include_synthetic_preview": False},
    )
    assert real_only.status_code == 200
    assert real_only.json()["recommendations"][0]["crowd_estimate"]["crowd_level"] == "Insufficient data"
    assert real_only.json()["heatmap_points"] == []

    syn_preview = client.post(
        "/crowd/explore-heatmap",
        json={"destination": "Jaipur", "hour": 11, "include_synthetic_preview": True},
    )
    assert syn_preview.status_code == 200
    sp = syn_preview.json()
    assert sp["is_synthetic_preview"] is True
    assert len(sp["heatmap_points"]) == 1
    assert sp["recommendations"][0]["crowd_estimate"]["crowd_estimate_status"] == "synthetic_test"


def test_category_filtering_for_karnataka_nature_food_adventure(
    client: TestClient,
    monkeypatch,
) -> None:
    from services.geoapify_service import GeoapifyService

    def fake_discover_by_cat(self, destination: str, ttl_hours: int = 24, force_refresh: bool = False, category_key: str = "all"):
        if category_key == "food":
            items = [
                {
                    "external_id": "geo-cafe-1",
                    "name": "Third Wave Coffee",
                    "city": "Bengaluru",
                    "category": "Cafe",
                    "latitude": 12.9716,
                    "longitude": 77.5946,
                    "address": "Indiranagar, Bengaluru",
                    "opening_hours": None,
                    "data_source": "geoapify",
                }
            ]
        elif category_key == "adventure":
            items = [
                {
                    "external_id": "geo-adv-1",
                    "name": "Wonderla Adventure Park",
                    "city": "Bengaluru",
                    "category": "Theme Park",
                    "latitude": 12.8343,
                    "longitude": 77.4010,
                    "address": "Mysore Road, Bengaluru",
                    "opening_hours": None,
                    "data_source": "geoapify",
                }
            ]
        else:
            items = [
                {
                    "external_id": "geo-nat-1",
                    "name": "Jog Falls Viewpoint",
                    "city": "Shivamogga",
                    "category": "Waterfall",
                    "latitude": 14.2294,
                    "longitude": 74.8124,
                    "address": "Jog Falls, Karnataka",
                    "opening_hours": None,
                    "data_source": "geoapify",
                }
            ]
        return {
            "destination": destination,
            "center": {"display_name": destination, "city": destination, "lat": 12.9716, "lon": 77.5946},
            "attractions": items,
            "cached": True,
        }

    monkeypatch.setattr(GeoapifyService, "discover_destination", fake_discover_by_cat)

    nat = client.post(
        "/crowd/explore-heatmap",
        json={"destination": "Karnataka", "preferred_categories": ["Nature & Tourist Places"]},
    )
    assert nat.status_code == 200
    nat_names = [r["venue"]["name"] for r in nat.json()["recommendations"]]
    assert "Jog Falls Viewpoint" in nat_names
    assert "Gol-Gumbaz, Vijayapura" not in nat_names

    food = client.post(
        "/crowd/explore-heatmap",
        json={"destination": "Karnataka", "preferred_categories": ["Food & Cafés"]},
    )
    assert food.status_code == 200
    assert all(
        "Food & Cafés" in r["venue"]["discovery_categories"]
        for r in food.json()["recommendations"]
    )

    adv = client.post(
        "/crowd/explore-heatmap",
        json={"destination": "Karnataka", "preferred_categories": ["Adventure & Fun"]},
    )
    assert adv.status_code == 200
    assert all(
        "Adventure & Fun" in r["venue"]["discovery_categories"]
        for r in adv.json()["recommendations"]
    )
