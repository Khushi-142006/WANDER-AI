"""Focused regression tests for Feature 1 Test 1 fixes: geocoding, ORS routing, waterfalls, pricing, provenance."""

from decimal import Decimal
import json
from typing import Any

from fastapi.testclient import TestClient
import httpx
import pytest

from data.venue_loader import load_real_world_venues_and_offerings
from models.schemas import Coordinates, PricingUnit, VenueRecommendationRequest, VerificationStatus
import routes.belagavi_preview as belagavi_preview_route
from services.config import ExternalServicesConfig
from services.location_service import (
    BELAGAVI_GEOCODING_BOUNDS,
    LocationService,
    OpenRouteServiceProvider,
    OsmNominatimGeocodingProvider,
)
from services.venue_recommendation_service import VenueRecommendationService


def _mock_geocoder(handler) -> OsmNominatimGeocodingProvider:
    return OsmNominatimGeocodingProvider(
        http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )


def _mock_ors(handler) -> OpenRouteServiceProvider:
    return OpenRouteServiceProvider(
        http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )


def test_tilakwadi_geocoding_success_and_photon_fallback(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """1. Tilakwadi resolves to validated coordinates while preserving user location text."""

    def nominatim_ok(request: httpx.Request) -> httpx.Response:
        if "nominatim.openstreetmap.org" in str(request.url):
            return httpx.Response(
                200,
                json=[
                    {
                        "osm_type": "node",
                        "osm_id": 6039044427,
                        "lat": "15.8368581",
                        "lon": "74.5019281",
                        "addresstype": "suburb",
                        "display_name": "Tilakwadi, Belagavi, Karnataka, 590006, India",
                    }
                ],
            )
        return httpx.Response(404)

    geo_svc = LocationService(geocoding_provider=_mock_geocoder(nominatim_ok))
    res = geo_svc.geocode_location("Tilakwadi, Belagavi", scope_bounds=BELAGAVI_GEOCODING_BOUNDS)
    assert res.resolved is True
    assert res.coordinates is not None
    assert res.coordinates.is_verified is True
    assert abs(res.coordinates.latitude - 15.8368581) < 1e-6
    assert abs(res.coordinates.longitude - 74.5019281) < 1e-6
    assert res.source_name == "OpenStreetMap Nominatim"

    # Also verify Photon fallback when Nominatim fails
    def photon_fallback(request: httpx.Request) -> httpx.Response:
        if "nominatim.openstreetmap.org" in str(request.url):
            return httpx.Response(503)
        return httpx.Response(
            200,
            json={
                "features": [
                    {
                        "properties": {
                            "osm_type": "N",
                            "osm_id": 6039044427,
                            "osm_value": "suburb",
                            "name": "Tilakwadi",
                            "city": "Belagavi",
                            "state": "Karnataka",
                        },
                        "geometry": {"coordinates": [74.5019281, 15.8368581]},
                    }
                ]
            },
        )

    photon_res = LocationService(geocoding_provider=_mock_geocoder(photon_fallback)).geocode_location(
        "Tilakwadi, Belagavi"
    )
    assert photon_res.resolved is True
    assert photon_res.provider == "osm_photon"

    # Wire into POST /belagavi-preview-recommendations with mocked ORS
    monkeypatch.setenv("OPENROUTESERVICE_API_KEY", "test-ors-key")
    orig_loc_init = LocationService.__init__

    def patched_loc_init(self: LocationService, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("geocoding_provider", _mock_geocoder(nominatim_ok))
        kwargs.setdefault(
            "routing_provider",
            _mock_ors(
                lambda _req: httpx.Response(
                    200, json={"routes": [{"summary": {"distance": 4200.0, "duration": 600.0}}]}
                )
            ),
        )
        orig_loc_init(self, *args, **kwargs)

    monkeypatch.setattr(LocationService, "__init__", patched_loc_init)

    resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Tilakwadi, Belagavi",
            "coordinates": None,
            "available_time_minutes": 180,
            "budget": "500",
            "group_size": 1,
            "interests": ["coffee"],
            "max_distance_km": 15.0,
            "include_unknown_prices": True,
        },
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["request_summary"]["location"] == "Tilakwadi, Belagavi"
    assert payload["request_summary"]["coordinates"] is None
    assert payload["origin_resolution_status"] == "geocoded_locality"
    assert payload["resolved_origin_coordinates"]["latitude"] == pytest.approx(15.8368581, abs=1e-5)
    assert payload["travel_time_data_available"] is True


def test_geocoding_failure_never_substitutes_default_origin(
    client: TestClient,
    isolated_unconfigured_env: None,
) -> None:
    """2. Failed/broad geocoding stays None with GPS prompt and never invents default origin."""
    # Broad district-only string is refused for point geocoding
    district_res = LocationService(geocoding_provider=_mock_geocoder(lambda _r: httpx.Response(200, json=[]))).geocode_location("Belagavi")
    assert district_res.resolved is False
    assert district_res.coordinates is None
    assert "gps" in district_res.message.lower()

    # Empty / failed geocoder result stays None
    fail_res = LocationService(geocoding_provider=_mock_geocoder(lambda _r: httpx.Response(503))).geocode_location("Tilakwadi, Belagavi")
    assert fail_res.resolved is False
    assert fail_res.coordinates is None

    # Endpoint preserves failed/missing status cleanly without inventing default coordinates
    resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Tilakwadi, Belagavi",
            "coordinates": None,
            "available_time_minutes": 180,
            "budget": "500",
            "group_size": 1,
            "interests": ["waterfall"],
            "max_distance_km": 15.0,
            "include_unknown_prices": True,
        },
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["origin_resolution_status"] == "failed_or_missing"
    assert payload["resolved_origin_coordinates"] is None
    assert "browser gps" in (payload["origin_resolution_message"] or "").lower()


def test_browser_gps_origin_handling(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """3. Verified Browser GPS origin is used directly without overriding."""
    monkeypatch.setenv("OPENROUTESERVICE_API_KEY", "test-ors-key")
    orig_ors_init = OpenRouteServiceProvider.__init__

    def patched_ors_init(self: OpenRouteServiceProvider, *args: Any, **kwargs: Any) -> None:
        orig_ors_init(
            self,
            *args,
            http_client=httpx.Client(
                transport=httpx.MockTransport(
                    lambda _r: httpx.Response(
                        200, json={"routes": [{"summary": {"distance": 3800.0, "duration": 540.0}}]}
                    )
                )
            ),
            **kwargs,
        )

    monkeypatch.setattr(OpenRouteServiceProvider, "__init__", patched_ors_init)

    resp = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Tilakwadi, Belagavi",
            "coordinates": {"latitude": 15.8369, "longitude": 74.5019, "is_verified": True},
            "available_time_minutes": 180,
            "budget": "500",
            "group_size": 1,
            "interests": ["coffee"],
            "max_distance_km": 15.0,
            "include_unknown_prices": True,
        },
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["origin_resolution_status"] == "user_coordinates"
    assert payload["origin_coordinates_source"] == "User / Browser GPS"
    assert payload["travel_time_data_available"] is True


def test_ors_outbound_return_partial_failure_and_180_min_time_fit() -> None:
    """4, 5, 6. Outbound/return ORS legs, partial/full failures, and 180-min fit checks."""
    ds = load_real_world_venues_and_offerings()
    tilakwadi = Coordinates(latitude=15.8368581, longitude=74.5019281, is_verified=True)

    # Scenario A: Outbound (82 min, 64 km) + Return (85 min, 64.5 km) = 167 min <= 180 min -> fits!
    def ors_fits_180(request: httpx.Request) -> httpx.Response:
        coords = json.loads(request.content.decode("utf-8"))["coordinates"]
        is_outbound = coords[0][1] < 16.0  # Tilakwadi -> Gokak
        if is_outbound:
            return httpx.Response(200, json={"routes": [{"summary": {"distance": 64000.0, "duration": 4920.0}}]})
        return httpx.Response(200, json={"routes": [{"summary": {"distance": 64500.0, "duration": 5100.0}}]})

    svc_fits = VenueRecommendationService(
        dataset=ds,
        location_service=LocationService(
            ExternalServicesConfig(None, None, None, None, "test-ors-key"),
            routing_provider=_mock_ors(ors_fits_180),
        ),
    )
    fits_resp = svc_fits.recommend(
        VenueRecommendationRequest(
            location="Tilakwadi, Belagavi",
            coordinates=tilakwadi,
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=1,
            interests=["waterfall"],
            max_distance_km=80.0,
            include_unknown_prices=True,
        )
    )
    gokak = next(r for r in fits_resp.recommendations if r.venue.id == "VEN-BGM-GOKAK-FALLS")
    assert gokak.travel_time_status == "route_estimates_available"
    assert gokak.outbound_distance_km == 64.0
    assert gokak.return_distance_km == 64.5
    assert gokak.total_round_trip_distance_km == 128.5
    assert gokak.outbound_travel_minutes == 82
    assert gokak.return_travel_minutes == 85
    assert gokak.estimated_round_trip_travel_minutes == 167
    assert gokak.remaining_available_time_minutes == 13
    assert gokak.total_outing_minutes is None
    assert gokak.time_fit_status == "travel_fit_user_controlled_stay"

    # Scenario B: Round-trip (95 + 95 = 190 min) > 180 min -> Gokak Falls excluded cleanly!
    def ors_exceeds_180(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"routes": [{"summary": {"distance": 70000.0, "duration": 5700.0}}]})

    svc_exceeds = VenueRecommendationService(
        dataset=ds,
        location_service=LocationService(
            ExternalServicesConfig(None, None, None, None, "test-ors-key"),
            routing_provider=_mock_ors(ors_exceeds_180),
        ),
    )
    exceeds_resp = svc_exceeds.recommend(
        VenueRecommendationRequest(
            location="Tilakwadi, Belagavi",
            coordinates=tilakwadi,
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=1,
            interests=["waterfall"],
            max_distance_km=80.0,
            include_unknown_prices=True,
        )
    )
    assert all(r.venue.id != "VEN-BGM-GOKAK-FALLS" for r in exceeds_resp.recommendations)
    ex_gokak = next(e for e in exceeds_resp.excluded_interest_matches if e.venue_id == "VEN-BGM-GOKAK-FALLS")
    assert "exceeds available_time_minutes" in ex_gokak.exclusion_reason

    # Scenario C: Partial failure (return leg fails) -> partial_only, no round-trip sum
    def ors_partial(request: httpx.Request) -> httpx.Response:
        coords = json.loads(request.content.decode("utf-8"))["coordinates"]
        if coords[0][1] < 16.0:
            return httpx.Response(200, json={"routes": [{"summary": {"distance": 64000.0, "duration": 4800.0}}]})
        return httpx.Response(503)

    partial_resp = VenueRecommendationService(
        dataset=ds,
        location_service=LocationService(
            ExternalServicesConfig(None, None, None, None, "test-ors-key"),
            routing_provider=_mock_ors(ors_partial),
        ),
    ).recommend(
        VenueRecommendationRequest(
            location="Tilakwadi, Belagavi",
            coordinates=tilakwadi,
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=1,
            interests=["waterfall"],
            max_distance_km=80.0,
            include_unknown_prices=True,
        )
    )
    gokak_p = next(r for r in partial_resp.recommendations if r.venue.id == "VEN-BGM-GOKAK-FALLS")
    assert gokak_p.travel_time_status == "partial_only"
    assert gokak_p.estimated_round_trip_travel_minutes is None
    assert gokak_p.total_round_trip_distance_km is None

    # Scenario D: Complete ORS failure -> distance_type='unavailable' (never Haversine)
    fail_resp = VenueRecommendationService(
        dataset=ds,
        location_service=LocationService(
            ExternalServicesConfig(None, None, None, None, "test-ors-key"),
            routing_provider=_mock_ors(lambda _r: httpx.Response(503)),
        ),
    ).recommend(
        VenueRecommendationRequest(
            location="Tilakwadi, Belagavi",
            coordinates=tilakwadi,
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=1,
            interests=["coffee"],
            max_distance_km=15.0,
            include_unknown_prices=True,
        )
    )
    assert fail_resp.travel_time_data_available is False
    for rec in fail_resp.recommendations:
        assert rec.distance_type == "unavailable"
        assert rec.distance_km is None


def test_unrelated_nature_venues_not_matched_as_waterfalls(
    isolated_unconfigured_env: None,
) -> None:
    """7. Dams/wildlife sanctuaries do not receive direct or related waterfall match."""
    ds = load_real_world_venues_and_offerings()
    resp = VenueRecommendationService(dataset=ds).recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=1,
            interests=["waterfall"],
            include_unknown_prices=True,
        )
    )
    direct = [r.venue.id for r in resp.recommendations if r.interest_match_type == "direct_match"]
    related = [r.venue.id for r in resp.recommendations if r.interest_match_type == "related_match"]
    assert {"VEN-BGM-GOKAK-FALLS", "VEN-BGM-GODACHINMALKI-FALLS"}.issubset(set(direct))
    assert len(direct) == 16
    assert related == []
    by_id = {r.venue.id: r for r in resp.recommendations}
    for vid in ("VEN-BGM-BHIMGAD-WLS", "VEN-BGM-NAVILUTIRTHA-DAM", "VEN-BGM-RAKKASKOP"):
        assert by_id[vid].interest_match_type == "general_fallback"
        assert by_id[vid].score_breakdown["interests"] == 0.0


def test_gokak_verified_free_entry_and_unknown_prices_not_free() -> None:
    """8. Gokak Falls retains Karnataka Tourism verified free entry; unknown stays None."""
    ds = load_real_world_venues_and_offerings()
    by_id = {v.id: v for v in ds.venues}
    gokak = by_id["VEN-BGM-GOKAK-FALLS"]
    assert gokak.entry_charge.pricing_unit == PricingUnit.FREE
    assert gokak.entry_charge.amount == Decimal("0.00")
    assert gokak.entry_charge.verification_status == VerificationStatus.VERIFIED
    assert any("karnatakatourism.org/en/attractions/gokak-falls" in (s.source_url or "") for s in gokak.entry_charge.sources)

    for vid, v in by_id.items():
        if vid not in {"VEN-BGM-GOKAK-FALLS", "VEN-BGM-SOGAL-FALLS"}:
            assert v.entry_charge.pricing_unit == PricingUnit.UNKNOWN
            assert v.entry_charge.amount is None


def test_duplicate_provenance_cleanup_across_belagavi_venues() -> None:
    """9. Venue sources contain no duplicate URLs/citations and do not repeat Stage 9G coordinate OSM pins."""
    ds = load_real_world_venues_and_offerings()
    for venue in ds.venues:
        urls = [s.source_url for s in venue.sources]
        assert len(urls) == len(set(urls)), f"Duplicate source_url inside {venue.id}.sources"

    by_id = {v.id: v for v in ds.venues}
    for vid in (
        "VEN-BGM-RAJHANSGAD-FORT",
        "VEN-BGM-YELLAMMA-TEMPLE",
        "VEN-BGM-NAVILUTIRTHA-DAM",
        "VEN-BGM-BHIMGAD-WLS",
        "VEN-BGM-MELANGE-THE-FERN",
    ):
        v = by_id[vid]
        venue_urls = {s.source_url for s in v.sources}
        coord_urls = {s.source_url for s in (v.coordinates.sources if v.coordinates else [])}
        assert venue_urls.isdisjoint(coord_urls)
        assert len(venue_urls) >= 1
        assert len(coord_urls) >= 1

    rakkaskop_notes = by_id["VEN-BGM-RAKKASKOP"].sources[0].notes or ""
    assert "excluded" not in rakkaskop_notes.lower()


def test_real_world_and_sample_endpoints_remain_isolated(
    client: TestClient,
    isolated_unconfigured_env: None,
) -> None:
    """10. Real-world Belagavi preview and sample venue endpoint stay strictly separated."""
    belagavi = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Belagavi",
            "available_time_minutes": 180,
            "budget": "500",
            "group_size": 1,
            "interests": ["waterfall"],
            "include_unknown_prices": True,
        },
    ).json()
    sample = client.post(
        "/venue-recommendations",
        json={
            "location": "Sample City",
            "available_time_minutes": 180,
            "budget": "1000",
            "group_size": 2,
            "surprise_me": True,
        },
    ).json()
    assert belagavi["contains_sample_data"] is False
    assert all(r["venue"]["is_sample_data"] is False for r in belagavi["recommendations"])
    assert sample["contains_sample_data"] is True
    assert all(r["venue"]["is_sample_data"] is True for r in sample["recommendations"])


def test_relevant_vs_fallback_ranking_and_honest_messages(
    isolated_unconfigured_env: None,
) -> None:
    """Direct/related matches rank ahead of fallbacks; fallback-only responses say so explicitly."""
    ds = load_real_world_venues_and_offerings()
    svc = VenueRecommendationService(dataset=ds)

    # 1. Mixed direct + fallback (waterfall) ranks direct first and labels fallback count
    waterfall_resp = svc.recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=1,
            interests=["waterfall"],
            include_unknown_prices=True,
        )
    )
    assert "ranked 16 direct/related match(es) first" in waterfall_resp.message.lower()
    assert "general fallback venue(s) do not match (waterfall)" in waterfall_resp.message.lower()

    # 2. Genuine direct + related + fallback ordering (e.g. "lake" matches Rakkaskop directly, Navilutirtha related)
    lake_resp = svc.recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=1,
            interests=["lake"],
            include_unknown_prices=True,
        )
    )
    tier_order = {"direct_match": 0, "related_match": 1, "no_preferences_neutral": 2, "general_fallback": 3}
    tiers = [tier_order[r.interest_match_type] for r in lake_resp.recommendations]
    assert tiers == sorted(tiers)
    assert 0 in tiers and 1 in tiers and 3 in tiers

    # 3. Fallback-only when filters exclude direct matches (tilakwadi 15km waterfall)
    tilakwadi = Coordinates(latitude=15.8368581, longitude=74.5019281, is_verified=True)
    fallback_only = VenueRecommendationService(
        dataset=ds,
        location_service=LocationService(
            ExternalServicesConfig(None, None, None, None, "test-ors-key"),
            routing_provider=_mock_ors(
                lambda req: httpx.Response(
                    200,
                    json={
                        "routes": [
                            {
                                "summary": {
                                    "distance": 65000.0
                                    if any(pt[1] > 16.0 for pt in json.loads(req.content.decode())["coordinates"])
                                    else 3500.0,
                                    "duration": 4200.0
                                    if any(pt[1] > 16.0 for pt in json.loads(req.content.decode())["coordinates"])
                                    else 480.0,
                                }
                            }
                        ]
                    },
                )
            ),
        ),
    ).recommend(
        VenueRecommendationRequest(
            location="Tilakwadi, Belagavi",
            coordinates=tilakwadi,
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=1,
            interests=["waterfall"],
            max_distance_km=15.0,
            include_unknown_prices=True,
        )
    )
    assert all(r.interest_match_type == "general_fallback" for r in fallback_only.recommendations)
    assert "no direct or related matches were found" in fallback_only.message.lower()
    assert "do not match your requested interest" in fallback_only.message.lower()


def test_arrival_after_closing_warning_and_unknown_hours_presentation() -> None:
    """After-closing IST arrival emits explicit warning; unknown schedules stay unverified/unknown."""
    ds = load_real_world_venues_and_offerings()
    tilakwadi = Coordinates(latitude=15.8368581, longitude=74.5019281, is_verified=True)
    svc = VenueRecommendationService(
        dataset=ds,
        location_service=LocationService(
            ExternalServicesConfig(None, None, None, None, "test-ors-key"),
            routing_provider=_mock_ors(
                lambda _req: httpx.Response(
                    200, json={"routes": [{"summary": {"distance": 3500.0, "duration": 1800.0}}]}
                )
            ),
        ),
    )

    resp = svc.recommend(
        VenueRecommendationRequest(
            location="Tilakwadi, Belagavi",
            coordinates=tilakwadi,
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=2,
            max_distance_km=10.0,
            departure_time="2026-12-17T22:45:00+05:30",  # +30 min -> 23:15 IST (after Niyaaz 23:00 closing)
            include_unknown_prices=True,
        )
    )
    by_id = {r.venue.id: r for r in resp.recommendations}

    niyaaz = by_id["VEN-BGM-NIYAAZ-KHADE-BAZAR"]
    assert niyaaz.opening_hours_verified_live is False
    assert niyaaz.expected_arrival_at_ist is not None
    assert niyaaz.published_hours_status == "after_closing"
    assert niyaaz.published_hours_warning is not None
    assert "after closing" in niyaaz.published_hours_warning.lower()

    fort = by_id["VEN-BGM-BELAGAVI-FORT"]
    assert fort.opening_hours_verified_live is False
    assert fort.venue.opening_hours.schedule_text is None
    assert fort.published_hours_status == "unknown_or_indeterminate"
    assert any("opening hours are unknown" in reason.lower() for reason in fort.suitability_reasons)


def test_unknown_entry_fee_and_known_subtotal_cost_presentation(
    isolated_unconfigured_env: None,
) -> None:
    """Unknown entry fees stay None (subtotal ₹0 unconfirmed); known offering adds to known subtotal cleanly."""
    ds = load_real_world_venues_and_offerings()
    svc = VenueRecommendationService(dataset=ds)

    resp = svc.recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=2,
            interests=["waterfall"],
            include_unknown_prices=True,
        )
    )
    by_id = {r.venue.id: r for r in resp.recommendations}

    godachinmalki = by_id["VEN-BGM-GODACHINMALKI-FALLS"].cost_breakdown
    assert godachinmalki.venue_entry_price_known is False
    assert godachinmalki.venue_entry_group_cost is None
    assert godachinmalki.venue_entry_per_person_cost is None
    assert godachinmalki.total_group_cost == Decimal("0.00")
    assert godachinmalki.has_unknown_price_component is True
    assert godachinmalki.is_final_total_confirmed is False
    assert godachinmalki.budget_fit_status == "conditional_partial_known_only"

    # Mixed: GAMEBREW unknown cover + selected known PS5 offering (150.00 group) stays unconfirmed subtotal
    gamebrew_resp = svc.recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=2,
            selected_offering_ids=["OFF-BGM-GAMEBREW-PS5-ROOM"],
            include_unknown_prices=True,
        )
    )
    gb = next(r for r in gamebrew_resp.recommendations if r.venue.id == "VEN-BGM-GAMEBREW-TILAKWADI")
    assert gb.cost_breakdown.venue_entry_price_known is False
    assert gb.cost_breakdown.total_group_cost == Decimal("150.00")
    assert gb.cost_breakdown.total_per_person_cost == Decimal("75.00")
    assert gb.cost_breakdown.has_unknown_price_component is True
    assert gb.cost_breakdown.is_final_total_confirmed is False
    assert gb.cost_breakdown.budget_fit_status == "conditional_partial_known_only"


def test_unknown_price_exclusion_vs_budget_exceeded_regression(
    isolated_unconfigured_env: None,
) -> None:
    """
    Issue 1 regression: unknown-price exclusion when include_unknown_prices=False never claims
    the price exceeds budget; include_unknown_prices=True includes it as conditional.
    """
    ds = load_real_world_venues_and_offerings()
    svc = VenueRecommendationService(dataset=ds)

    # 1. include_unknown_prices=False excludes Godachinmalki ONLY for unknown price
    excluded_resp = svc.recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=1,
            interests=["waterfall"],
            include_unknown_prices=False,
        )
    )
    returned_ids = {r.venue.id for r in excluded_resp.recommendations}
    assert "VEN-BGM-GOKAK-FALLS" in returned_ids
    assert "VEN-BGM-GODACHINMALKI-FALLS" not in returned_ids

    ex_goda = next(
        e for e in excluded_resp.excluded_interest_matches if e.venue_id == "VEN-BGM-GODACHINMALKI-FALLS"
    )
    assert "unknown" in ex_goda.exclusion_reason.lower()
    assert "exceeds per-person budget" not in ex_goda.exclusion_reason.lower()

    # 2. include_unknown_prices=True retains Godachinmalki honestly as conditional (not free)
    included_resp = svc.recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=1,
            interests=["waterfall"],
            include_unknown_prices=True,
        )
    )
    goda = next(r for r in included_resp.recommendations if r.venue.id == "VEN-BGM-GODACHINMALKI-FALLS")
    assert goda.cost_breakdown.venue_entry_price_known is False
    assert goda.cost_breakdown.venue_entry_group_cost is None
    assert goda.cost_breakdown.is_final_total_confirmed is False
    assert goda.cost_breakdown.budget_fit_status == "conditional_partial_known_only"

    # 3. Genuine budget overrun reports known cost exceeding budget
    over_budget = svc.recommend(
        VenueRecommendationRequest(
            location="Belagavi",
            available_time_minutes=180,
            budget=Decimal("50"),  # below PS5 Room 150 INR
            group_size=1,
            interests=["ps5"],
            selected_offering_ids=["OFF-BGM-GAMEBREW-PS5-ROOM"],
            include_unknown_prices=False,
        )
    )
    assert all(r.venue.id != "VEN-BGM-GAMEBREW-TILAKWADI" for r in over_budget.recommendations)
    ex_gb = next(
        e for e in over_budget.excluded_interest_matches if e.venue_id == "VEN-BGM-GAMEBREW-TILAKWADI"
    )
    assert "exceeds your" in ex_gb.exclusion_reason.lower()


def test_daylight_guidance_nighttime_daytime_and_unknown_schedules() -> None:
    """
    Issue 2 regression: Gokak Falls descriptive daylight guidance warns on 09:49 PM IST arrival,
    passes cleanly in daytime, never invents sunset/closing times, and keeps unknown schedules unknown.
    """
    ds = load_real_world_venues_and_offerings()
    tilakwadi = Coordinates(latitude=15.8368581, longitude=74.5019281, is_verified=True)
    svc = VenueRecommendationService(
        dataset=ds,
        location_service=LocationService(
            ExternalServicesConfig(None, None, None, None, "test-ors-key"),
            routing_provider=_mock_ors(
                lambda _req: httpx.Response(
                    200, json={"routes": [{"summary": {"distance": 65000.0, "duration": 4080.0}}]}
                )
            ),
        ),
    )

    # Nighttime test: departure 20:41 IST + 68 min travel = 21:49 IST (09:49 PM IST)
    night_resp = svc.recommend(
        VenueRecommendationRequest(
            location="Tilakwadi, Belagavi",
            coordinates=tilakwadi,
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=1,
            interests=["waterfall"],
            max_distance_km=80.0,
            departure_time="2026-12-17T20:41:00+05:30",
            include_unknown_prices=True,
        )
    )
    night_by_id = {r.venue.id: r for r in night_resp.recommendations}
    gokak_night = night_by_id["VEN-BGM-GOKAK-FALLS"]
    assert gokak_night.opening_hours_verified_live is False
    assert gokak_night.published_hours_status == "outside_daylight_guidance"
    assert (
        gokak_night.published_hours_warning
        == "Estimated arrival is outside the published daylight visiting guidance. Visiting suitability cannot be confirmed."
    )
    assert "closed at" not in (gokak_night.published_hours_warning or "").lower()

    goda_night = night_by_id["VEN-BGM-GODACHINMALKI-FALLS"]
    assert goda_night.venue.opening_hours.schedule_text is None
    assert goda_night.published_hours_status == "unknown_or_indeterminate"
    assert goda_night.published_hours_warning is None

    # Daytime test: departure 10:00 IST + 68 min travel = 11:08 AM IST
    day_resp = svc.recommend(
        VenueRecommendationRequest(
            location="Tilakwadi, Belagavi",
            coordinates=tilakwadi,
            available_time_minutes=180,
            budget=Decimal("500"),
            group_size=1,
            interests=["waterfall"],
            max_distance_km=80.0,
            departure_time="2026-12-17T10:00:00+05:30",
            include_unknown_prices=True,
        )
    )
    gokak_day = next(r for r in day_resp.recommendations if r.venue.id == "VEN-BGM-GOKAK-FALLS")
    assert gokak_day.published_hours_status == "within_daylight_guidance"
    assert gokak_day.published_hours_warning is None
    assert gokak_day.opening_hours_verified_live is False


def test_daylight_scoring_penalty_and_unknown_hours_with_all_other_inputs_constant() -> None:
    """
    Holding all other inputs constant (coordinates, ORS route, price, category, interests):
    - outside_daylight_guidance receives 0.5/10 opening_hours points vs 6.0/10 for within_daylight_guidance (-5.5 pts).
    - Unknown opening hours receive 1.0/10 and are never falsely treated as open or closed.
    - Expected arrival timestamp used for scoring matches rec.expected_arrival_at_ist identically.
    """
    ds = load_real_world_venues_and_offerings()
    tilakwadi = Coordinates(latitude=15.8368581, longitude=74.5019281, is_verified=True)

    def fixed_ors_handler(request: httpx.Request) -> httpx.Response:
        coords = json.loads(request.content.decode("utf-8"))["coordinates"]
        # Gokak vs Godachinmalki distances held fixed cleanly
        if any(pt[1] > 16.16 for pt in coords):
            return httpx.Response(200, json={"routes": [{"summary": {"distance": 65610.0, "duration": 4080.0}}]})
        return httpx.Response(200, json={"routes": [{"summary": {"distance": 48940.0, "duration": 2940.0}}]})

    svc = VenueRecommendationService(
        dataset=ds,
        location_service=LocationService(
            ExternalServicesConfig(None, None, None, None, "test-ors-key"),
            routing_provider=_mock_ors(fixed_ors_handler),
        ),
    )

    def _run_at(departure_iso: str):
        return svc.recommend(
            VenueRecommendationRequest(
                location="Tilakwadi, Belagavi",
                coordinates=tilakwadi,
                available_time_minutes=180,
                budget=Decimal("500"),
                group_size=1,
                interests=["waterfall"],
                max_distance_km=80.0,
                departure_time=departure_iso,
                include_unknown_prices=True,
            )
        )

    day_resp = _run_at("2026-12-17T11:00:00+05:30")  # Gokak arrives 12:08 IST
    night_resp = _run_at("2026-12-17T21:48:00+05:30")  # Gokak arrives 22:56 IST; Godachinmalki 22:37 IST

    gokak_day = next(r for r in day_resp.recommendations if r.venue.id == "VEN-BGM-GOKAK-FALLS")
    gokak_night = next(r for r in night_resp.recommendations if r.venue.id == "VEN-BGM-GOKAK-FALLS")
    goda_night = next(r for r in night_resp.recommendations if r.venue.id == "VEN-BGM-GODACHINMALKI-FALLS")

    # Identical non-hours dimensions held constant across day vs night
    for dim in ("interests", "category", "budget_fit", "time_fit", "distance_weather", "facilities"):
        assert gokak_day.score_breakdown[dim] == gokak_night.score_breakdown[dim]

    assert gokak_day.published_hours_status == "within_daylight_guidance"
    assert gokak_day.score_breakdown["opening_hours"] == 6.0
    assert gokak_night.published_hours_status == "outside_daylight_guidance"
    assert gokak_night.score_breakdown["opening_hours"] == 0.5
    assert round(gokak_day.match_score - gokak_night.match_score, 2) == 5.5

    # Exact score reproduction matching manual trace (22:56 IST & 22:37 IST)
    assert gokak_night.expected_arrival_at_ist is not None
    assert gokak_night.expected_arrival_at_ist.hour == 22
    assert gokak_night.expected_arrival_at_ist.minute == 56
    assert gokak_night.match_score == 57.2

    # Godachinmalki unknown schedule stays 1.0/10, indeterminate, not verified open or closed
    assert goda_night.expected_arrival_at_ist is not None
    assert goda_night.expected_arrival_at_ist.hour == 22
    assert goda_night.expected_arrival_at_ist.minute == 37
    assert goda_night.published_hours_status == "unknown_or_indeterminate"
    assert goda_night.published_hours_warning is None
    assert goda_night.opening_hours_verified_live is False
    assert goda_night.score_breakdown["opening_hours"] == 1.0
    assert goda_night.match_score == 52.82
