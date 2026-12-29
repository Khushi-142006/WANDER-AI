"""Tests for persistent SQLite authentication, user location onboarding persistence,
Geoapify/OSM provider configuration, and nationwide India discovery + routing."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
import httpx
import pytest

from main import app
from models.schemas import Coordinates
from services.auth_db import AuthDatabase, get_auth_db
from services.crowd_predictor_service import CrowdPredictorService
from services.geoapify_service import GeoapifyService, GeoapifyServiceError
from services.location_service import DistanceResult, LocationService, OsmNominatimGeocodingProvider


@pytest.fixture
def isolated_auth_db(tmp_path: Path) -> Any:
    db = AuthDatabase(db_path=tmp_path / "test_wander_auth.db")
    app.dependency_overrides[get_auth_db] = lambda: db
    try:
        yield db
    finally:
        app.dependency_overrides.pop(get_auth_db, None)


def test_auth_signup_login_logout_and_location_persistence(
    client: TestClient,
    isolated_auth_db: AuthDatabase,
) -> None:
    # 0. Unauthenticated /auth/me fails with 401 before cookie or Bearer header exists
    assert client.get("/auth/me").status_code == 401

    # 1. Sign up
    signup_resp = client.post(
        "/auth/signup",
        json={
            "full_name": "Aarav Kulkarni",
            "email": "aarav@example.com",
            "password": "StrongPassword123",
        },
    )
    assert signup_resp.status_code == 200
    signup_data = signup_resp.json()
    token1 = signup_data["token"]
    assert token1
    assert signup_data["user"]["email"] == "aarav@example.com"
    assert signup_data["user"]["onboarding_completed"] is False
    assert signup_data["user"]["preferred_origin_label"] is None

    # 2. Duplicate signup fails with 409
    dup_resp = client.post(
        "/auth/signup",
        json={
            "full_name": "Aarav Again",
            "email": "aarav@example.com",
            "password": "StrongPassword123",
        },
    )
    assert dup_resp.status_code == 409

    # 3. Wrong password login fails with 401
    bad_login = client.post(
        "/auth/login",
        json={"email": "aarav@example.com", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401

    # 4. Protected GET /auth/me requires Bearer token when no cookie is present
    client.cookies.clear()
    unauth = client.get("/auth/me")
    assert unauth.status_code == 401

    me_resp = client.get("/auth/me", headers={"Authorization": f"Bearer {token1}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["user"]["full_name"] == "Aarav Kulkarni"

    # 5. Save preferred starting origin
    loc_resp = client.put(
        "/auth/me/location",
        headers={"Authorization": f"Bearer {token1}"},
        json={
            "origin_label": "Koramangala, Bengaluru",
            "latitude": 12.9352,
            "longitude": 77.6245,
            "is_verified": True,
            "source": "manual",
            "onboarding_completed": True,
        },
    )
    assert loc_resp.status_code == 200
    updated_user = loc_resp.json()["user"]
    assert updated_user["preferred_origin_label"] == "Koramangala, Bengaluru"
    assert updated_user["preferred_origin_coordinates"]["latitude"] == pytest.approx(12.9352)
    assert updated_user["preferred_origin_coordinates"]["longitude"] == pytest.approx(77.6245)
    assert updated_user["preferred_origin_coordinates"]["is_verified"] is True
    assert updated_user["preferred_origin_source"] == "manual"
    assert updated_user["onboarding_completed"] is True

    # 6. Logout revokes token1 immediately
    logout_resp = client.post("/auth/logout", headers={"Authorization": f"Bearer {token1}"})
    assert logout_resp.status_code == 200
    assert logout_resp.json()["session_revoked"] is True

    revoked_me = client.get("/auth/me", headers={"Authorization": f"Bearer {token1}"})
    assert revoked_me.status_code == 401

    # 7. Returning login recovers persisted starting location from SQLite
    relogin = client.post(
        "/auth/login",
        json={"email": "aarav@example.com", "password": "StrongPassword123"},
    )
    assert relogin.status_code == 200
    token2 = relogin.json()["token"]
    assert token2 != token1
    returning_user = relogin.json()["user"]
    assert returning_user["onboarding_completed"] is True
    assert returning_user["preferred_origin_label"] == "Koramangala, Bengaluru"
    assert returning_user["preferred_origin_coordinates"]["latitude"] == pytest.approx(12.9352)


def test_providers_status_endpoint_and_geoapify_config_behavior(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    status_resp = client.get("/crowd/providers-status")
    assert status_resp.status_code == 200
    body = status_resp.json()
    assert "env_file_exists" in body
    assert "geoapify_configured" in body
    assert "openrouteservice_configured" in body
    assert body["places_fallback_provider"] == "openstreetmap_nominatim_overpass"

    # Unconfigured Geoapify without fallback raises 503 pointing to WANDER-AI-INTEGRATED/backend/.env
    monkeypatch.delenv("GEOAPIFY_API_KEY", raising=False)
    strict_geo = GeoapifyService(api_key="", cache_path=tmp_path / "cache1.json", allow_osm_fallback=False)
    assert strict_geo.is_configured is False
    with pytest.raises(GeoapifyServiceError) as exc_info:
        strict_geo.discover_destination("Goa")
    assert exc_info.value.status_code == 503
    assert "WANDER-AI-INTEGRATED/backend/.env" in exc_info.value.detail

    # Authenticated Geoapify request via mocked HTTP transport
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params.get("apiKey") == "demo-test-key"
        if "geocode/search" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "formatted": "Panaji, Goa, India",
                            "city": "Panaji",
                            "state": "Goa",
                            "lat": 15.4909,
                            "lon": 73.8278,
                            "place_id": "geo:panaji",
                        }
                    ]
                },
            )
        if "v2/places" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "features": [
                        {
                            "properties": {
                                "name": "Fontainhas Heritage Quarter",
                                "city": "Panaji",
                                "state": "Goa",
                                "categories": ["tourism.sights", "heritage"],
                                "lat": 15.4978,
                                "lon": 73.8312,
                                "place_id": "geo:fontainhas",
                                "opening_hours": "00:00-23:59",
                            },
                            "geometry": {"coordinates": [73.8312, 15.4978]},
                        }
                    ]
                },
            )
        return httpx.Response(404)

    auth_geo = GeoapifyService(
        api_key="demo-test-key",
        cache_path=tmp_path / "cache2.json",
        transport=httpx.MockTransport(handler),
        allow_osm_fallback=False,
    )
    assert auth_geo.is_configured is True
    payload = auth_geo.discover_destination("Goa", category_key="historical")
    assert payload["provider_used"] == "geoapify"
    assert payload["center"]["state"] == "Goa"
    assert len(payload["attractions"]) == 1
    assert payload["attractions"][0]["name"] == "Fontainhas Heritage Quarter"


def test_location_service_india_wide_geocode_does_not_force_belagavi() -> None:
    captured_queries: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_queries.append(str(request.url.params.get("q")))
        return httpx.Response(
            200,
            json=[
                {
                    "lat": "12.2958",
                    "lon": "76.6394",
                    "display_name": "Mysuru, Karnataka, India",
                    "addresstype": "city",
                    "osm_type": "relation",
                    "osm_id": "999",
                }
            ],
        )

    mock_http = httpx.Client(transport=httpx.MockTransport(handler))
    geocoder = OsmNominatimGeocodingProvider(http_client=mock_http)
    svc = LocationService(geocoding_provider=geocoder)
    res = svc.geocode_location("Mysuru", scope_bounds=None)
    assert res.resolved is True
    assert res.coordinates is not None
    assert res.coordinates.is_verified is True
    assert captured_queries[0] == "Mysuru, India"
    assert "Belagavi" not in captured_queries[0]


def test_nationwide_heatmap_routing_eta_and_belagavi_dedup(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    # Enable OSM fallback on empty Geoapify key and verify:
    # 1. Dynamic places outside Belagavi get routed from user origin with Asia/Kolkata ETA
    # 2. Places matching curated Belagavi dataset names are deduplicated cleanly
    geo = GeoapifyService(api_key="", cache_path=tmp_path / "cache3.json", allow_osm_fallback=True)

    def fake_osm(
        destination: str,
        category_key: str = "all",
        limit: int = 25,
    ) -> dict[str, Any]:
        return {
            "destination": "Goa, India",
            "center": {
                "display_name": "Goa, India",
                "city": "Panaji",
                "state": "Goa",
                "lat": 15.4909,
                "lon": 73.8278,
                "place_id": "osm:relation:goa",
            },
            "attractions": [
                {
                    "external_id": "osm:node:1",
                    "name": "Aguada Fort",
                    "city": "Candolim",
                    "state": "Goa",
                    "category": "Historical / Heritage",
                    "latitude": 15.4920,
                    "longitude": 73.7736,
                    "address": "Sinquerim, Goa",
                    "opening_hours": "09:30-18:00",
                    "data_source": "openstreetmap_overpass",
                },
                {
                    "external_id": "osm:node:2",
                    "name": "Gokak Falls",
                    "city": "Gokak",
                    "state": "Karnataka",
                    "category": "Waterfall",
                    "latitude": 16.1912,
                    "longitude": 74.7779,
                    "address": "Gokak",
                    "opening_hours": "06:00-18:00",
                    "data_source": "openstreetmap_overpass",
                },
            ],
            "provider_used": "openstreetmap_overpass",
            "cached_at": datetime.now(timezone.utc).isoformat(),
        }

    monkeypatch.setattr(geo, "_discover_via_osm_overpass", fake_osm)

    class FakeLocSvc:
        @staticmethod
        def geocode_location(text: str, scope_bounds: Any = None) -> Coordinates:
            return Coordinates(latitude=15.4989, longitude=73.8278, is_verified=True)

        @staticmethod
        def get_route_distance_and_time(origin: Coordinates, destination: Coordinates) -> DistanceResult:
            return DistanceResult(
                available=True,
                road_distance_km=11.8,
                estimated_travel_time_minutes=24,
                distance_type="road_routing",
                is_live_maps_data=True,
                provider="openrouteservice",
                route_geometry=[[origin.latitude, origin.longitude], [destination.latitude, destination.longitude]],
                message="Mock ORS route",
            )

    svc = CrowdPredictorService()
    resp = svc.build_india_karnataka_heatmap(
        destination="Goa",
        geo_service=geo,
        origin_location="Panaji Bus Stand",
        origin_coordinates=Coordinates(latitude=15.4989, longitude=73.8278, is_verified=True),
        departure_time="10:00",
        location_service=FakeLocSvc(),
    )

    names = [r.venue.name for r in resp.recommendations]
    assert "Aguada Fort" in names
    assert "Gokak Falls" not in names
    aguada = next(r for r in resp.recommendations if r.venue.name == "Aguada Fort")
    assert aguada.distance_type == "road_routing"
    assert aguada.distance_km == pytest.approx(11.8)
    assert aguada.outbound_travel_minutes == 24
    assert aguada.expected_arrival_at_ist is not None
    assert aguada.expected_arrival_at_ist.hour == 10
    assert aguada.expected_arrival_at_ist.minute == 24
    assert aguada.published_hours_status == "within_published_hours"
    # Uncalibrated city remains honest rather than inventing a Belagavi ML score
    assert aguada.crowd_estimate is not None
    assert aguada.crowd_estimate.crowd_estimate_status == "insufficient_data"
    assert aguada.belagavi_peak_crowd_prediction is None


def test_dharwad_sangolli_rayanna_does_not_receive_belagavi_ml_prediction(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Regression: Dharwad attractions (e.g. Sangolli Rayanna) must never match Belagavi ML sites."""
    geo = GeoapifyService(api_key="", cache_path=tmp_path / "cache_dharwad.json", allow_osm_fallback=True)

    def fake_dharwad_osm(
        destination: str,
        category_key: str = "all",
        limit: int = 25,
    ) -> dict[str, Any]:
        return {
            "destination": "Dharwad, Karnataka, India",
            "center": {
                "display_name": "Dharwad, Karnataka, India",
                "city": "Dharwad",
                "state": "Karnataka",
                "lat": 15.4589,
                "lon": 75.0078,
                "place_id": "osm:relation:dharwad",
            },
            "attractions": [
                {
                    "external_id": "osm:node:888",
                    "name": "Sangolli Rayanna",
                    "city": "Dharwad",
                    "state": "Karnataka",
                    "category": "Monument / Landmark",
                    "latitude": 15.4540,
                    "longitude": 75.0120,
                    "address": "Dharwad, Karnataka",
                    "opening_hours": "08:00-20:00",
                    "data_source": "openstreetmap_overpass",
                }
            ],
            "provider_used": "openstreetmap_overpass",
            "cached_at": datetime.now(timezone.utc).isoformat(),
        }

    monkeypatch.setattr(geo, "_discover_via_osm_overpass", fake_dharwad_osm)
    svc = CrowdPredictorService()
    resp = svc.build_india_karnataka_heatmap(
        destination="Dharwad",
        geo_service=geo,
    )

    sangolli = next((r for r in resp.recommendations if "sangolli rayanna" in r.venue.name.lower()), None)
    assert sangolli is not None
    assert sangolli.belagavi_peak_crowd_prediction is None
    assert sangolli.crowd_estimate is not None
    assert sangolli.crowd_estimate.crowd_estimate_status == "insufficient_data"


def test_omitted_departure_time_uses_current_ist_and_compares_opening_hours(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """When departure_time is omitted, backend uses actual current Asia/Kolkata time + road duration."""
    from zoneinfo import ZoneInfo

    geo = GeoapifyService(api_key="", cache_path=tmp_path / "cache_eta.json", allow_osm_fallback=True)
    monkeypatch.setattr(
        geo,
        "_discover_via_osm_overpass",
        lambda destination, category_key="all", limit=25: {
            "destination": "Bengaluru, Karnataka, India",
            "center": {
                "display_name": "Bengaluru, Karnataka, India",
                "city": "Bengaluru",
                "state": "Karnataka",
                "lat": 12.9716,
                "lon": 77.5946,
                "place_id": "osm:city:blr",
            },
            "attractions": [
                {
                    "external_id": "osm:node:501",
                    "name": "Lalbagh Botanical Garden",
                    "city": "Bengaluru",
                    "state": "Karnataka",
                    "category": "Nature / Garden",
                    "latitude": 12.9507,
                    "longitude": 77.5848,
                    "address": "Mavalli, Bengaluru",
                    "opening_hours": "06:00-19:00",
                    "data_source": "openstreetmap_overpass",
                }
            ],
            "provider_used": "openstreetmap_overpass",
            "cached_at": datetime.now(timezone.utc).isoformat(),
        },
    )

    class FakeLocSvc:
        @staticmethod
        def geocode_location(text: str, scope_bounds: Any = None) -> Coordinates:
            return Coordinates(latitude=12.9756, longitude=77.6066, is_verified=True)

        @staticmethod
        def get_route_distance_and_time(origin: Coordinates, destination: Coordinates) -> DistanceResult:
            return DistanceResult(
                available=True,
                road_distance_km=5.4,
                estimated_travel_time_minutes=18,
                distance_type="road_routing",
                is_live_maps_data=True,
                provider="openrouteservice",
                route_geometry=[[origin.latitude, origin.longitude], [destination.latitude, destination.longitude]],
                message="ORS route",
            )

    ist = ZoneInfo("Asia/Kolkata")
    before_ist = datetime.now(ist)
    svc = CrowdPredictorService()
    resp = svc.build_india_karnataka_heatmap(
        destination="Bengaluru",
        geo_service=geo,
        origin_location="MG Road",
        origin_coordinates=Coordinates(latitude=12.9756, longitude=77.6066, is_verified=True),
        departure_time=None,
        location_service=FakeLocSvc(),
    )
    after_ist = datetime.now(ist)

    rec = next(r for r in resp.recommendations if "Lalbagh" in r.venue.name)
    assert rec.distance_type == "road_routing"
    assert rec.distance_km == pytest.approx(5.4)
    assert rec.outbound_travel_minutes == 18
    assert rec.departure_time_ist is not None
    assert rec.expected_arrival_at_ist is not None
    assert str(rec.departure_time_ist.tzinfo) == "Asia/Kolkata"
    assert before_ist.replace(microsecond=0) <= rec.departure_time_ist <= after_ist
    diff_min = round((rec.expected_arrival_at_ist - rec.departure_time_ist).total_seconds() / 60)
    assert diff_min == 18
    assert rec.published_hours_status in {"within_published_hours", "after_closing", "closed_on_day"}


def test_httponly_cookie_sessions_crowd_consent_and_account_isolation(
    client: TestClient,
    isolated_auth_db: AuthDatabase,
) -> None:
    """Verify HttpOnly session cookie persistence, crowd consent separation, and multi-user isolation."""
    # User A signup sets HttpOnly session cookie and defaults onboarding_completed=False, crowd_consent_status='unset'
    res_a = client.post(
        "/auth/signup",
        json={
            "full_name": "User Alpha",
            "email": "alpha@wander.ai",
            "password": "AlphaPassword123",
        },
    )
    assert res_a.status_code == 200
    assert "wander_ai_session" in res_a.cookies
    set_cookie = res_a.headers["set-cookie"]
    assert "httponly" in set_cookie.lower()
    assert "samesite=lax" in set_cookie.lower()
    assert "path=/" in set_cookie.lower()
    # Host-only: a Domain attribute would not bridge localhost and 127.0.0.1,
    # and SameSite=Lax is only sent when the page and API share a site.
    assert "domain=" not in set_cookie.lower()
    assert "secure" not in set_cookie.lower()
    user_a = res_a.json()["user"]
    assert user_a["onboarding_completed"] is False
    assert user_a["crowd_consent_status"] == "unset"

    # Cookie-based GET /auth/me (without Authorization header) succeeds
    me_a = client.get("/auth/me")
    assert me_a.status_code == 200
    assert me_a.json()["user"]["email"] == "alpha@wander.ai"

    # Save User A GPS origin & separate crowd consent
    loc_a = client.put(
        "/auth/me/location",
        json={
            "origin_label": "Current GPS Location",
            "latitude": 15.8497,
            "longitude": 74.4977,
            "is_verified": True,
            "source": "gps",
            "onboarding_completed": True,
        },
    )
    assert loc_a.status_code == 200
    assert loc_a.json()["user"]["onboarding_completed"] is True
    assert loc_a.json()["user"]["crowd_consent_status"] == "unset"

    consent_a = client.put("/auth/me/crowd-consent", json={"status": "accepted"})
    assert consent_a.status_code == 200
    assert consent_a.json()["user"]["crowd_consent_status"] == "accepted"

    # Logout clears cookie & revokes server session
    out_a = client.post("/auth/logout")
    assert out_a.status_code == 200
    assert out_a.json()["session_revoked"] is True
    assert client.get("/auth/me").status_code == 401

    # Sign up User B in same client -> starts completely clean (zero leakage from User A)
    res_b = client.post(
        "/auth/signup",
        json={
            "full_name": "User Beta",
            "email": "beta@wander.ai",
            "password": "BetaPassword123",
        },
    )
    assert res_b.status_code == 200
    user_b = res_b.json()["user"]
    assert user_b["email"] == "beta@wander.ai"
    assert user_b["preferred_origin_label"] is None
    assert user_b["preferred_origin_coordinates"] is None
    assert user_b["onboarding_completed"] is False
    assert user_b["crowd_consent_status"] == "unset"

    # User B declines crowd sharing
    consent_b = client.put("/auth/me/crowd-consent", json={"status": "declined"})
    assert consent_b.status_code == 200
    assert consent_b.json()["user"]["crowd_consent_status"] == "declined"

    # Switch back to User A -> User A's saved origin & consent persist independently
    client.post("/auth/logout")
    relogin_a = client.post(
        "/auth/login",
        json={"email": "alpha@wander.ai", "password": "AlphaPassword123"},
    )
    assert relogin_a.status_code == 200
    restored_a = relogin_a.json()["user"]
    assert restored_a["preferred_origin_label"] == "Current GPS Location"
    assert restored_a["onboarding_completed"] is True
    assert restored_a["crowd_consent_status"] == "accepted"


def test_bearer_token_fallback_when_cookie_is_absent(
    client: TestClient,
    isolated_auth_db: AuthDatabase,
) -> None:
    """Regression: protected endpoints return 200 via Bearer token even when no session cookie is sent.

    This reproduces the browser-side failure reported in the bug:
    After login the browser (Safari on localhost in particular) may not transmit
    the HttpOnly session cookie on subsequent XHR requests. The frontend fix stores
    the raw token returned in the login response body and sends it as
    ``Authorization: Bearer <token>`` on every protected call. This test verifies
    the backend accepts that path for /auth/me and /auth/me/crowd-consent.
    """
    # Sign up without cookie jar propagation
    signup_resp = client.post(
        "/auth/signup",
        json={
            "full_name": "Bearer Only User",
            "email": "bearer@example.com",
            "password": "BearerPassword123!",
        },
    )
    assert signup_resp.status_code == 200
    token = signup_resp.json()["token"]
    assert token.startswith("wai_")

    # Clear the TestClient cookie jar to simulate a browser that never sends the cookie
    client.cookies.clear()

    # /auth/me without cookie AND without Bearer -> 401
    assert client.get("/auth/me").status_code == 401

    # /auth/me with Bearer token only -> 200
    me_resp = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["user"]["email"] == "bearer@example.com"
    assert me_resp.json()["user"]["crowd_consent_status"] == "unset"

    # PUT /auth/me/crowd-consent without cookie -> 401
    client.cookies.clear()
    no_cookie_consent = client.put(
        "/auth/me/crowd-consent",
        json={"status": "accepted"},
    )
    assert no_cookie_consent.status_code == 401

    # PUT /auth/me/crowd-consent with Bearer only -> 200
    consent_resp = client.put(
        "/auth/me/crowd-consent",
        json={"status": "accepted"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert consent_resp.status_code == 200
    assert consent_resp.json()["user"]["crowd_consent_status"] == "accepted"

    # PUT /auth/me/location with Bearer only -> 200
    loc_resp = client.put(
        "/auth/me/location",
        json={
            "origin_label": "Belagavi City",
            "latitude": 15.8497,
            "longitude": 74.4977,
            "is_verified": True,
            "source": "manual",
            "onboarding_completed": True,
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert loc_resp.status_code == 200
    assert loc_resp.json()["user"]["preferred_origin_label"] == "Belagavi City"
    assert loc_resp.json()["user"]["onboarding_completed"] is True

    # Logout via Bearer clears the server session
    logout_resp = client.post(
        "/auth/logout",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert logout_resp.status_code == 200
    assert logout_resp.json()["session_revoked"] is True

    # Token is now invalid even with Bearer
    assert (
        client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code
        == 401
    )

