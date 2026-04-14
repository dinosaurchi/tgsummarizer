"""Tests for the /healthz endpoint."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def setup_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set up required environment variables before importing app."""
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")


@pytest.fixture()
def client() -> TestClient:
    """Create a test client."""
    from app.main import app

    with TestClient(app) as c:
        yield c


class TestHealthzEndpoint:
    """Tests for the /healthz endpoint."""

    def test_healthz_returns_ok(self, client: TestClient) -> None:
        """Test that /healthz returns ok=True."""
        response = client.get("/healthz")
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True

    def test_healthz_returns_service_name(self, client: TestClient) -> None:
        """Test that /healthz returns correct service name."""
        response = client.get("/healthz")
        assert response.status_code == 200
        data = response.json()
        assert data["service"] == "telegram-topic-summary-bot"

    def test_healthz_returns_version(self, client: TestClient) -> None:
        """Test that /healthz returns version."""
        response = client.get("/healthz")
        assert response.status_code == 200
        data = response.json()
        assert "version" in data
        assert data["version"] == "0.1.0"

    def test_healthz_returns_start_time(self, client: TestClient) -> None:
        """Test that /healthz returns start_time."""
        response = client.get("/healthz")
        assert response.status_code == 200
        data = response.json()
        assert "start_time" in data
        # start_time should be an ISO format string
        assert isinstance(data["start_time"], str)

    def test_healthz_response_structure(self, client: TestClient) -> None:
        """Test that /healthz returns expected structure."""
        response = client.get("/healthz")
        assert response.status_code == 200
        data = response.json()
        assert set(data.keys()) == {"service", "version", "start_time", "ok"}
