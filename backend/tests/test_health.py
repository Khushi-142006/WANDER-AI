"""Tests for core application, health-check, and documentation endpoints."""

from datetime import datetime

from fastapi.testclient import TestClient


def test_root_endpoint(client: TestClient) -> None:
    """GET / should return welcome metadata and discovery URLs."""
    response = client.get("/")
    assert response.status_code == 200

    payload = response.json()
    assert "WANDER-AI" in payload["message"]
    assert payload["docs_url"] == "/docs"
    assert payload["health_url"] == "/health"
    assert isinstance(payload["version"], str) and payload["version"]


def test_health_endpoint(client: TestClient) -> None:
    """GET /health should return ok status, service name, and valid UTC timestamp."""
    response = client.get("/health")
    assert response.status_code == 200

    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "wander-ai-feature-1-backend"
    assert payload["environment"]
    # Verify timestamp parses cleanly as ISO-8601
    parsed_time = datetime.fromisoformat(payload["timestamp"])
    assert parsed_time is not None


def test_docs_and_openapi_endpoints(client: TestClient) -> None:
    """Swagger /docs and /openapi.json should expose all Feature 1 routes."""
    docs_response = client.get("/docs")
    assert docs_response.status_code == 200

    openapi_response = client.get("/openapi.json")
    assert openapi_response.status_code == 200
    paths = openapi_response.json()["paths"]
    for expected_path in ("/", "/health", "/activities", "/recommendations"):
        assert expected_path in paths
