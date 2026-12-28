"""Unit tests for Stage 4 external service modules (WeatherService & LocationService)."""

from pydantic import ValidationError
import pytest

from models.schemas import Coordinates, WeatherCondition
from services.config import ExternalServicesConfig, load_external_services_config
from services.location_service import LocationService
from services.weather_service import WeatherLookupResult, WeatherService


class _StubWeatherProvider:
    """Deterministic mock WeatherProvider to verify live-adapter wiring."""

    provider_name = "stub_weather"

    def fetch_current_weather(
        self, coordinates: Coordinates, api_key: str
    ) -> WeatherLookupResult:
        return WeatherLookupResult(
            available=True,
            is_live_data=True,
            status="live",
            condition=WeatherCondition.SUNNY,
            temperature_celsius=26.5,
            provider=self.provider_name,
            source="live_api",
            message="Stub live weather fetched.",
        )


def test_weather_missing_api_key(
    isolated_unconfigured_env: None, verified_origin: Coordinates
) -> None:
    """Missing WEATHER_API_KEY must return an explicit unavailable result."""
    service = WeatherService()
    result = service.get_current_weather(coordinates=verified_origin, location_name="Test")

    assert result.available is False
    assert result.is_live_data is False
    assert result.status == "unavailable"
    assert result.condition is None
    assert "WEATHER_API_KEY" in result.message


def test_weather_placeholder_secret_treated_as_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Example placeholder values from .env.example must not count as configured keys."""
    monkeypatch.setenv("WEATHER_API_KEY", "your_weather_api_key_here")
    monkeypatch.setenv("MAPS_API_KEY", "your_maps_api_key_here")
    cfg = load_external_services_config()

    assert cfg.weather_api_key is None
    assert cfg.maps_api_key is None


def test_weather_missing_coordinates() -> None:
    """Missing coordinates must return unavailable even when config is present."""
    service = WeatherService(
        config=ExternalServicesConfig("stub_weather", "fake-key", None, None)
    )
    result = service.get_current_weather(coordinates=None, location_name="Sample Zone")

    assert result.available is False
    assert result.is_live_data is False
    assert result.status == "unavailable"
    assert result.condition is None


def test_weather_unverified_coordinates(unverified_coords: Coordinates) -> None:
    """Unverified coordinates must not be used for weather lookup."""
    service = WeatherService(
        config=ExternalServicesConfig("stub_weather", "fake-key", None, None)
    )
    result = service.get_current_weather(coordinates=unverified_coords)

    assert result.available is False
    assert result.status == "unavailable"
    assert "unverified" in result.message.lower()


def test_weather_with_mock_provider(verified_origin: Coordinates) -> None:
    """A connected WeatherProvider returns live weather clearly marked is_live_data=True."""
    service = WeatherService(
        config=ExternalServicesConfig("stub_weather", "fake-key", None, None),
        provider=_StubWeatherProvider(),
    )
    result = service.get_current_weather(coordinates=verified_origin)

    assert result.available is True
    assert result.is_live_data is True
    assert result.status == "live"
    assert result.condition == WeatherCondition.SUNNY
    assert result.temperature_celsius == 26.5


@pytest.mark.parametrize(
    ("bad_lat", "bad_lon"),
    [
        (95.0, 77.0),
        (-91.0, 10.0),
        (12.0, 181.0),
        (12.0, -181.0),
        (float("nan"), 77.0),
        (float("inf"), 77.0),
    ],
)
def test_invalid_coordinates_rejected(bad_lat: float, bad_lon: float) -> None:
    """Out-of-range or non-finite coordinates must fail Pydantic validation."""
    with pytest.raises(ValidationError):
        Coordinates(latitude=bad_lat, longitude=bad_lon, is_verified=True)


def test_location_missing_maps_config(
    isolated_unconfigured_env: None,
    verified_origin: Coordinates,
    verified_destination: Coordinates,
) -> None:
    """Missing Maps configuration must return explicit unavailable routing status."""
    service = LocationService()
    result = service.get_route_distance_and_time(verified_origin, verified_destination)

    assert result.available is False
    assert result.distance_type == "unavailable"
    assert result.road_distance_km is None
    assert result.estimated_travel_time_minutes is None
    assert result.is_live_maps_data is False


def test_location_unverified_coordinates_rejected(
    verified_origin: Coordinates, unverified_coords: Coordinates
) -> None:
    """Unverified coordinates must be rejected for both straight-line and routing calls."""
    service = LocationService(
        config=ExternalServicesConfig(None, None, "stub_maps", "fake-key")
    )
    straight = service.calculate_straight_line_distance(verified_origin, unverified_coords)
    route = service.get_route_distance_and_time(verified_origin, unverified_coords)

    assert straight.available is False
    assert straight.distance_type == "unavailable"
    assert straight.straight_line_distance_km is None
    assert route.available is False
    assert route.distance_type == "unavailable"


def test_location_missing_coordinates_rejected(verified_origin: Coordinates) -> None:
    """Missing origin or destination must return unavailable distance."""
    service = LocationService()
    result = service.calculate_straight_line_distance(verified_origin, None)

    assert result.available is False
    assert result.distance_type == "unavailable"
    assert result.straight_line_distance_km is None


def test_straight_line_never_confused_with_road_distance(
    verified_origin: Coordinates, verified_destination: Coordinates
) -> None:
    """Straight-line Haversine distance must never populate road distance or travel time."""
    service = LocationService()
    result = service.calculate_straight_line_distance(
        verified_origin, verified_destination
    )

    assert result.available is True
    assert result.distance_type == "straight_line_haversine"
    assert result.straight_line_distance_km is not None
    assert result.straight_line_distance_km > 0
    assert result.road_distance_km is None
    assert result.estimated_travel_time_minutes is None
    assert result.is_live_maps_data is False
