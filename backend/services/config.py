"""
Configuration helpers for external service integrations.

Reads API keys and provider names from environment variables (and .env if present),
treating blank values and example placeholders as unconfigured.
"""

from dataclasses import dataclass
import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

BACKEND_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"

PLACEHOLDER_VALUES = {
    "your_weather_api_key_here",
    "your_maps_api_key_here",
    "your_openrouteservice_api_key_here",
    "your_ors_api_key_here",
    "your_api_key_here",
    "changeme",
}


def is_configured_secret(value: Optional[str]) -> bool:
    """Return True only when an env value is non-empty and not an example placeholder."""
    if not value:
        return False
    cleaned = value.strip()
    return bool(cleaned) and cleaned.lower() not in PLACEHOLDER_VALUES


def get_clean_env(name: str) -> Optional[str]:
    """Return a stripped environment variable value, or None if missing/placeholder."""
    if BACKEND_ENV_FILE.exists():
        load_dotenv(dotenv_path=BACKEND_ENV_FILE)
    else:
        load_dotenv()
    raw = os.getenv(name)
    if not is_configured_secret(raw):
        return None
    return raw.strip()


@dataclass(frozen=True)
class ExternalServicesConfig:
    """Snapshot of external weather and maps/routing provider configuration."""

    weather_provider: Optional[str]
    weather_api_key: Optional[str]
    maps_provider: Optional[str]
    maps_api_key: Optional[str]
    openrouteservice_api_key: Optional[str] = None

    @property
    def has_weather_config(self) -> bool:
        """True only if both weather provider and API key are configured."""
        return bool(self.weather_provider and self.weather_api_key)

    @property
    def effective_maps_api_key(self) -> Optional[str]:
        """Return OPENROUTESERVICE_API_KEY when present, else MAPS_API_KEY."""
        if (
            self.maps_provider is None
            or self.maps_provider.strip().lower() == "openrouteservice"
        ) and self.openrouteservice_api_key:
            return self.openrouteservice_api_key
        return self.maps_api_key

    @property
    def effective_maps_provider(self) -> Optional[str]:
        """Return configured MAPS_PROVIDER or infer 'openrouteservice' when ORS key is set."""
        if self.maps_provider:
            return self.maps_provider
        if self.openrouteservice_api_key:
            return "openrouteservice"
        return None

    @property
    def has_maps_config(self) -> bool:
        """True only when a maps/routing provider and API key are configured."""
        if self.openrouteservice_api_key and (
            self.maps_provider is None
            or self.maps_provider.strip().lower() == "openrouteservice"
        ):
            return True
        return bool(self.maps_provider and self.maps_api_key)


def load_external_services_config() -> ExternalServicesConfig:
    """Load current Weather and Maps/OpenRouteService configuration from environment variables."""
    return ExternalServicesConfig(
        weather_provider=get_clean_env("WEATHER_PROVIDER"),
        weather_api_key=get_clean_env("WEATHER_API_KEY"),
        maps_provider=get_clean_env("MAPS_PROVIDER"),
        maps_api_key=get_clean_env("MAPS_API_KEY"),
        openrouteservice_api_key=get_clean_env("OPENROUTESERVICE_API_KEY"),
    )
