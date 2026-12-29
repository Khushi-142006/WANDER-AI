"""Regression tests verifying strict separation of Waterfalls vs Nature & Scenic Places
across both Explore Destinations and What Can I Do Right Now? backend pipelines."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
import pytest

from data.venue_loader import DEFAULT_BELAGAVI_DATASET_PATH, load_real_world_venues_and_offerings
from models.schemas import Coordinates, DiscoveryCategory, PlaceType, PriceInfo, PricingUnit, Venue, WeatherCondition
from services.crowd_predictor_service import (
    CrowdPredictorService,
    _classify_place_nature_or_type,
    _map_geoapify_category,
    resolve_filter_mode,
)
from services.geoapify_service import GeoapifyService
from services.venue_recommendation_service import (
    VenueRecommendationService,
    _find_related_interest_matches,
    _match_requested_interests,
    classify_canonical_category,
)


def _make_sample_venue(
    vid: str,
    name: str,
    place_type: PlaceType,
    tags: list[str],
    desc: str = "",
) -> Venue:
    return Venue(
        id=vid,
        name=name,
        place_type=place_type,
        discovery_categories=[DiscoveryCategory.NATURE_AND_TOURIST],
        description=desc or f"{name} in Belagavi",
        location="Belagavi, Karnataka",
        coordinates=Coordinates(latitude=15.85, longitude=74.50, is_verified=True),
        indoor_outdoor="outdoor",
        weather_suitability=[WeatherCondition.ANY],
        entry_charge=PriceInfo(pricing_unit=PricingUnit.UNKNOWN),
        supports_standalone_visit=True,
        estimated_visit_duration_minutes=60,
        is_sample_data=True,
        interest_tags=tags,
    )


def test_mandoli_and_sunset_point_belong_to_nature_and_gokak_godachinmalki_to_waterfalls() -> None:
    assert _classify_place_nature_or_type("Mandoli View Point", "Viewpoint") == "nature"
    assert _classify_place_nature_or_type("Sunset Point, Belagavi", "Viewpoint") == "nature"
    # Even if a viewpoint description/title references nearby falls, it remains Nature & Scenic
    assert _classify_place_nature_or_type("Sunset Point near Falls", "scenic viewpoint") == "nature"

    assert _classify_place_nature_or_type("Gokak Falls", "Waterfall") == "waterfalls"
    assert _classify_place_nature_or_type("Godachinamalki Falls", "Waterfall") == "waterfalls"

    pt_mandoli, cat_mandoli = _map_geoapify_category("Viewpoint", "Mandoli View Point")
    pt_sunset, cat_sunset = _map_geoapify_category("Viewpoint", "Sunset Point, Belagavi")
    pt_gokak, _ = _map_geoapify_category("Waterfall", "Gokak Falls")
    pt_godach, _ = _map_geoapify_category("Waterfall", "Godachinamalki Falls")

    assert pt_mandoli == PlaceType.VIEWPOINT and cat_mandoli == DiscoveryCategory.NATURE_AND_TOURIST
    assert pt_sunset == PlaceType.VIEWPOINT and cat_sunset == DiscoveryCategory.NATURE_AND_TOURIST
    assert pt_gokak == PlaceType.WATERFALL
    assert pt_godach == PlaceType.WATERFALL

    assert classify_canonical_category(_make_sample_venue("VEN-1", "Mandoli View Point", PlaceType.VIEWPOINT, ["viewpoint", "scenic", "nature"])) == "nature"
    assert classify_canonical_category(_make_sample_venue("VEN-2", "Sunset Point, Belagavi", PlaceType.VIEWPOINT, ["sunset", "viewpoint", "nature"])) == "nature"
    assert classify_canonical_category(_make_sample_venue("VEN-3", "Gokak Falls", PlaceType.WATERFALL, ["waterfall", "falls"])) == "waterfalls"
    assert classify_canonical_category(_make_sample_venue("VEN-4", "Godachinamalki Falls", PlaceType.WATERFALL, ["waterfall", "falls"])) == "waterfalls"


def test_waterfall_search_excludes_ordinary_viewpoints_and_nature_does_not_reclassify_waterfalls(
    client: TestClient,
) -> None:
    dataset = load_real_world_venues_and_offerings(DEFAULT_BELAGAVI_DATASET_PATH)

    # Curated Belagavi waterfall search must never pull ordinary viewpoints (e.g. Navilutirtha, Rakkaskop, Bhimgad)
    svc = VenueRecommendationService(dataset=dataset)
    mandoli = _make_sample_venue("V-MANDOLI", "Mandoli View Point", PlaceType.VIEWPOINT, ["viewpoint", "scenic", "hills", "falls"])
    sunset = _make_sample_venue("V-SUNSET", "Sunset Point, Belagavi", PlaceType.VIEWPOINT, ["sunset", "viewpoint", "scenic", "nature"])
    gokak = next(v for v in dataset.venues if v.id == "VEN-BGM-GOKAK-FALLS")

    assert _match_requested_interests(mandoli, [], ["Waterfalls"]) == []
    assert _match_requested_interests(sunset, [], ["Falls"]) == []
    assert _find_related_interest_matches(mandoli, [], ["Waterfalls"]) == ([], None)
    assert _find_related_interest_matches(sunset, [], ["Waterfalls"]) == ([], None)
    assert _match_requested_interests(gokak, [], ["Waterfalls"]) == ["Waterfalls"]

    # Curated Nature search returns scenic viewpoints and never reclassifies Gokak/Godachinamalki as viewpoints
    nature_resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Belagavi",
            "available_time_minutes": 480,
            "budget": "1500",
            "group_size": 2,
            "interests": ["Nature"],
            "max_distance_km": 120,
            "include_unknown_prices": True,
        },
    )
    assert nature_resp.status_code == 200
    nature_recs = nature_resp.json()["recommendations"]
    by_id = {r["venue"]["id"]: r for r in nature_recs}
    assert by_id["VEN-BGM-GOKAK-FALLS"]["venue"]["place_type"] == "waterfall"
    assert by_id["VEN-BGM-GODACHINMALKI-FALLS"]["venue"]["place_type"] == "waterfall"
    assert by_id["VEN-BGM-NAVILUTIRTHA-DAM"]["venue"]["place_type"] == "viewpoint"
    assert by_id["VEN-BGM-RAKKASKOP"]["venue"]["place_type"] == "lakefront"
    assert by_id["VEN-BGM-BHIMGAD-WLS"]["venue"]["place_type"] == "viewpoint"


def test_consistent_category_separation_in_explore_and_planner_india_journeys(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    geo = GeoapifyService(api_key="", cache_path=tmp_path / "cat_sep.json", allow_osm_fallback=True)

    def fake_osm(destination: str, category_key: str = "all", limit: int = 25) -> dict[str, Any]:
        return {
            "destination": "Belagavi Region, Karnataka, India",
            "center": {
                "display_name": "Belagavi Region, India",
                "city": "Belagavi",
                "state": "Karnataka",
                "lat": 15.85,
                "lon": 74.50,
                "place_id": "osm:rel:bgm",
            },
            "attractions": [
                {
                    "external_id": "osm:node:mandoli",
                    "name": "Mandoli View Point",
                    "city": "Belagavi",
                    "state": "Karnataka",
                    "category": "Viewpoint",
                    "latitude": 15.81,
                    "longitude": 74.46,
                    "address": "Mandoli, Belagavi",
                    "opening_hours": None,
                    "data_source": "openstreetmap_overpass",
                },
                {
                    "external_id": "osm:node:sunset",
                    "name": "Sunset Point, Belagavi",
                    "city": "Belagavi",
                    "state": "Karnataka",
                    "category": "Viewpoint",
                    "latitude": 15.82,
                    "longitude": 74.47,
                    "address": "Belagavi",
                    "opening_hours": None,
                    "data_source": "openstreetmap_overpass",
                },
                {
                    "external_id": "osm:node:jog",
                    "name": "Jog Falls",
                    "city": "Sagara",
                    "state": "Karnataka",
                    "category": "Waterfall",
                    "latitude": 14.2292,
                    "longitude": 74.8125,
                    "address": "Shivamogga District",
                    "opening_hours": None,
                    "data_source": "openstreetmap_overpass",
                },
            ],
            "provider_used": "openstreetmap_overpass",
            "cached_at": datetime.now(timezone.utc).isoformat(),
        }

    monkeypatch.setattr(geo, "_discover_via_osm_overpass", fake_osm)
    svc = CrowdPredictorService()

    # Waterfalls filter yields ONLY Jog Falls (never Mandoli View Point or Sunset Point)
    assert resolve_filter_mode(interests=["Waterfalls"]) == "waterfalls"
    wf_res = svc.build_india_karnataka_heatmap(
        destination="Shivamogga",
        interests=["Waterfalls"],
        geo_service=geo,
    )
    wf_names = [r.venue.name for r in wf_res.recommendations]
    assert "Jog Falls" in wf_names
    assert "Mandoli View Point" not in wf_names
    assert "Sunset Point, Belagavi" not in wf_names

    # Nature filter yields ONLY Mandoli View Point & Sunset Point (never classifies Jog Falls as viewpoint)
    assert resolve_filter_mode(interests=["Nature"]) == "nature"
    nat_res = svc.build_india_karnataka_heatmap(
        destination="Shivamogga",
        interests=["Nature"],
        geo_service=geo,
    )
    nat_names = [r.venue.name for r in nat_res.recommendations]
    assert "Mandoli View Point" in nat_names
    assert "Sunset Point, Belagavi" in nat_names
    assert "Jog Falls" not in nat_names


def test_temples_and_historical_places_are_strictly_separated_in_dataset_and_filters(
    client: TestClient,
) -> None:
    """Verify Temples & Religious Places and Historical Places are disjoint, non-duplicated, and cover all 4 named temples."""
    ds = load_real_world_venues_and_offerings(DEFAULT_BELAGAVI_DATASET_PATH)
    by_id = {v.id: v for v in ds.venues}

    # All 4 named temple destinations exist in the verified dataset as PlaceType.TEMPLE
    expected_temple_ids = {
        "VEN-BGM-KAMALA-BASADI",
        "VEN-BGM-YELLAMMA-TEMPLE",
        "VEN-BGM-KAPILESHWARA-TEMPLE",
        "VEN-BGM-ISKCON-TEMPLE",
        "VEN-BGM-MILITARY-MAHADEV-TEMPLE",
        "VEN-BGM-BHOOTHNATH-TEMPLE",
        "VEN-BGM-SIDDHESHWAR-TEMPLE",
    }
    expected_historical_ids = {
        "VEN-BGM-BELAGAVI-FORT",
        "VEN-BGM-KITTUR-FORT",
        "VEN-BGM-RAJHANSGAD-FORT",
    }

    assert expected_temple_ids.issubset(set(by_id.keys()))
    assert expected_historical_ids.issubset(set(by_id.keys()))

    for tid in expected_temple_ids:
        assert by_id[tid].place_type == PlaceType.TEMPLE
        assert classify_canonical_category(by_id[tid]) == "temples"

    for hid in expected_historical_ids:
        assert by_id[hid].place_type == PlaceType.HERITAGE_SITE
        assert classify_canonical_category(by_id[hid]) == "historical"

    # Zero overlap across canonical categories
    temples_in_ds = {v.id for v in ds.venues if classify_canonical_category(v) == "temples"}
    historical_in_ds = {v.id for v in ds.venues if classify_canonical_category(v) == "historical"}
    assert temples_in_ds == expected_temple_ids
    assert historical_in_ds == expected_historical_ids
    assert temples_in_ds.isdisjoint(historical_in_ds)

    # Rajhansgad description mentions 'Siddheshwar temple heritage' — must STILL NOT match temple queries
    rajhansgad = by_id["VEN-BGM-RAJHANSGAD-FORT"]
    assert _match_requested_interests(rajhansgad, [], ["Temples"]) == []
    assert _find_related_interest_matches(rajhansgad, [], ["Temples"]) == ([], None)

    # Kamala Basadi sits inside 'Belagavi Fort' — must STILL NOT match fort/historical queries
    kamala = by_id["VEN-BGM-KAMALA-BASADI"]
    assert _match_requested_interests(kamala, [], ["History", "Fort"]) == []
    assert _find_related_interest_matches(kamala, [], ["History", "Fort"]) == ([], None)

    # Geoapify/OSM classifier keeps temples vs forts separate
    pt_iskcon, _ = _map_geoapify_category("Place Of Worship", "ISKCON Temple Belagavi")
    pt_fort, _ = _map_geoapify_category("Historical / Heritage", "Belagavi Fort")
    assert pt_iskcon == PlaceType.TEMPLE
    assert pt_fort == PlaceType.HERITAGE_SITE

    # API planner request with Temples interest ranks ONLY temples as direct matches (zero forts)
    temple_resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Belagavi",
            "available_time_minutes": 480,
            "budget": "1500",
            "group_size": 2,
            "interests": ["Temples"],
            "max_distance_km": 150,
            "include_unknown_prices": True,
        },
    )
    assert temple_resp.status_code == 200
    direct_temple_ids = [
        r["venue"]["id"]
        for r in temple_resp.json()["recommendations"]
        if r["interest_match_type"] in ("direct_match", "related_match")
    ]
    assert set(direct_temple_ids) == expected_temple_ids
    assert set(direct_temple_ids).isdisjoint(expected_historical_ids)

    # API planner request with History interest ranks ONLY historical forts (zero temples)
    hist_resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Belagavi",
            "available_time_minutes": 480,
            "budget": "1500",
            "group_size": 2,
            "interests": ["History"],
            "max_distance_km": 150,
            "include_unknown_prices": True,
        },
    )
    assert hist_resp.status_code == 200
    direct_hist_ids = [
        r["venue"]["id"]
        for r in hist_resp.json()["recommendations"]
        if r["interest_match_type"] in ("direct_match", "related_match")
    ]
    assert set(direct_hist_ids) == expected_historical_ids
    assert set(direct_hist_ids).isdisjoint(expected_temple_ids)
