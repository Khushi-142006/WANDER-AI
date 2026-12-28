"""
Weather service module for WANDER-AI Feature 1.

Provides a clean, provider-agnostic interface for retrieving current weather.
When no API key, provider configuration, or valid coordinates are available,
it returns an explicit 'unavailable' result and never invents weather data.
"""

from typing import Literal, Optional, Protocol

from pydantic import BaseModel, Field

from models.schemas import Coordinates, WeatherCondition
from services.config import ExternalServicesConfig, load_external_services_config


class WeatherLookupResult(BaseModel):
    """Structured weather lookup outcome that clearly separates live vs. unavailable data."""

    available: bool = Field(
        default=False,
        description="True only when weather was successfully retrieved from a live provider.",
    )
    is_live_data: bool = Field(
        default=False,
        description="True only for genuine live API responses; False when unavailable.",
    )
    status: Literal["live", "unavailable", "error"] = Field(
        default="unavailable",
        description="Operational status of the weather lookup.",
    )
    condition: Optional[WeatherCondition] = Field(
        default=None,
        description="Normalized weather condition when available; null when unavailable.",
    )
    temperature_celsius: Optional[float] = Field(
        default=None,
        description="Observed temperature in Celsius when provided by a live API.",
    )
    provider: Optional[str] = Field(
        default=None,
        description="Configured weather provider name, if any.",
    )
    source: str = Field(
        default="unavailable",
        description="Data origin label ('live_api' or 'unavailable').",
    )
    message: str = Field(
        ...,
        description="Clear explanation of the weather lookup result or why it is unavailable.",
    )


class WeatherProvider(Protocol):
    """Interface that any future live Weather API client should implement."""

    provider_name: str

    def fetch_current_weather(
        self,
        coordinates: Coordinates,
        api_key: str,
    ) -> WeatherLookupResult:
        """Fetch live weather for the given verified coordinates."""
        ...


class WeatherService:
    """Coordinates weather lookups with strict honesty when external config is missing."""

    def __init__(
        self,
        config: Optional[ExternalServicesConfig] = None,
        provider: Optional[WeatherProvider] = None,
    ) -> None:
        self.config = config or load_external_services_config()
        self.provider = provider

    def get_current_weather(
        self,
        coordinates: Optional[Coordinates] = None,
        location_name: Optional[str] = None,
    ) -> WeatherLookupResult:
        """
        Retrieve live weather for verified coordinates if configured.

        Never invents weather conditions when keys, provider, or coordinates are missing.
        """
        if not self.config.weather_api_key:
            return WeatherLookupResult(
                available=False,
                is_live_data=False,
                status="unavailable",
                condition=None,
                temperature_celsius=None,
                provider=self.config.weather_provider,
                source="unavailable",
                message="Weather data unavailable: WEATHER_API_KEY is not configured.",
            )

        if not self.config.weather_provider and self.provider is None:
            return WeatherLookupResult(
                available=False,
                is_live_data=False,
                status="unavailable",
                condition=None,
                temperature_celsius=None,
                provider=None,
                source="unavailable",
                message="Weather data unavailable: WEATHER_PROVIDER is not configured.",
            )

        if coordinates is None:
            target = f" for '{location_name}'" if location_name else ""
            return WeatherLookupResult(
                available=False,
                is_live_data=False,
                status="unavailable",
                condition=None,
                temperature_celsius=None,
                provider=self.config.weather_provider,
                source="unavailable",
                message=f"Weather data unavailable: verified coordinates are required{target}.",
            )

        if not coordinates.is_verified:
            return WeatherLookupResult(
                available=False,
                is_live_data=False,
                status="unavailable",
                condition=None,
                temperature_celsius=None,
                provider=self.config.weather_provider,
                source="unavailable",
                message="Weather data unavailable: provided coordinates are unverified.",
            )

        if self.provider is None:
            return WeatherLookupResult(
                available=False,
                is_live_data=False,
                status="unavailable",
                condition=None,
                temperature_celsius=None,
                provider=self.config.weather_provider,
                source="unavailable",
                message=(
                    f"Weather provider '{self.config.weather_provider}' is configured, "
                    "but no live HTTP adapter has been connected yet."
                ),
            )

        return self.provider.fetch_current_weather(
            coordinates=coordinates,
            api_key=self.config.weather_api_key,
        )
