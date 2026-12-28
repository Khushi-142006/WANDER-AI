"""
Shared pytest fixtures for WANDER-AI Feature 1 backend tests.

Ensures tests run deterministically without real API keys or network calls.
"""

from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest

# Ensure backend/ is importable regardless of where pytest is invoked from.
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from data.loader import load_sample_activities  # noqa: E402
from main import app  # noqa: E402
from models.schemas import Activity, Coordinates  # noqa: E402
from services.location_service import clear_route_cache  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_route_cache_per_test():
    """Keep the shared route cache isolated across tests."""
    clear_route_cache()
    yield
    clear_route_cache()


@pytest.fixture()
def client() -> TestClient:
    """Provide a FastAPI TestClient wired to the WANDER-AI app."""
    return TestClient(app)


@pytest.fixture()
def isolated_unconfigured_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Force Weather and Maps env variables to blank values so tests never read
    real keys from a local .env file or shell environment.
    """
    for var_name in (
        "WEATHER_PROVIDER",
        "WEATHER_API_KEY",
        "MAPS_PROVIDER",
        "MAPS_API_KEY",
        "OPENROUTESERVICE_API_KEY",
    ):
        monkeypatch.setenv(var_name, "")


@pytest.fixture()
def verified_origin() -> Coordinates:
    """Sample verified origin coordinates for deterministic unit tests."""
    return Coordinates(latitude=12.9716, longitude=77.5946, is_verified=True)


@pytest.fixture()
def verified_destination() -> Coordinates:
    """Sample verified destination coordinates for deterministic unit tests."""
    return Coordinates(latitude=12.9352, longitude=77.6245, is_verified=True)


@pytest.fixture()
def unverified_coords() -> Coordinates:
    """Sample unverified coordinates (is_verified=False)."""
    return Coordinates(latitude=12.9716, longitude=77.5946, is_verified=False)


@pytest.fixture()
def sample_activities() -> list[Activity]:
    """Load the validated sample activity dataset."""
    return load_sample_activities()
