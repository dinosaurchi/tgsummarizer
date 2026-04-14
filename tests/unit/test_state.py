"""Tests for the /state endpoint."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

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


class TestStateEndpoint:
    """Tests for the /state endpoint."""

    @patch("app.api.routes_state._get_totals", new_callable=AsyncMock)
    def test_state_returns_uptime_and_totals(
        self, mock_totals: AsyncMock, client: TestClient
    ) -> None:
        """Test that /state returns uptime_seconds and totals."""
        mock_totals.return_value = {
            "stored_messages": 100,
            "archived_versions": 20,
            "completed_summary_runs": 5,
            "completed_export_runs": 3,
        }

        response = client.get("/state")
        assert response.status_code == 200
        data = response.json()
        assert "uptime_seconds" in data
        assert isinstance(data["uptime_seconds"], int)
        assert data["uptime_seconds"] >= 0
        assert data["totals"] == {
            "stored_messages": 100,
            "archived_versions": 20,
            "completed_summary_runs": 5,
            "completed_export_runs": 3,
        }

    @patch("app.api.routes_state._get_totals", new_callable=AsyncMock)
    def test_null_timestamps_handled_gracefully(
        self, mock_totals: AsyncMock, client: TestClient
    ) -> None:
        """Test that None timestamps are returned as null in JSON."""
        mock_totals.return_value = {
            "stored_messages": 0,
            "archived_versions": 0,
            "completed_summary_runs": 0,
            "completed_export_runs": 0,
        }

        response = client.get("/state")
        assert response.status_code == 200
        data = response.json()
        # These should all be null since no activity has occurred
        assert data["last_poll_timestamp"] is None
        assert data["last_update_id"] is None
        assert data["latest_ingested_message_timestamp"] is None
        assert data["latest_summary_request_timestamp"] is None
        assert data["latest_summary_success_timestamp"] is None
        assert data["latest_export_success_timestamp"] is None

    @patch("app.api.routes_state._get_totals", new_callable=AsyncMock)
    def test_populated_timestamps_serialized(
        self, mock_totals: AsyncMock, client: TestClient
    ) -> None:
        """Test that non-None timestamps are serialized as ISO strings."""
        mock_totals.return_value = {
            "stored_messages": 10,
            "archived_versions": 2,
            "completed_summary_runs": 1,
            "completed_export_runs": 0,
        }

        now = datetime(2026, 4, 14, 10, 30, 0, tzinfo=UTC)
        client.app.state.runtime_state.last_poll_timestamp = now  # type: ignore[union-attr]
        client.app.state.runtime_state.last_update_id = 42  # type: ignore[union-attr]

        response = client.get("/state")
        assert response.status_code == 200
        data = response.json()
        assert data["last_poll_timestamp"] == "2026-04-14T10:30:00+00:00"
        assert data["last_update_id"] == 42

    @patch("app.api.routes_state._get_totals", new_callable=AsyncMock)
    def test_uptime_calculation(self, mock_totals: AsyncMock, client: TestClient) -> None:
        """Test that uptime_seconds is calculated correctly."""
        mock_totals.return_value = {
            "stored_messages": 0,
            "archived_versions": 0,
            "completed_summary_runs": 0,
            "completed_export_runs": 0,
        }

        # Set start_time to 60 seconds ago
        past = datetime.now(UTC) - timedelta(seconds=60)
        client.app.state.runtime_state.start_time = past  # type: ignore[union-attr]

        response = client.get("/state")
        assert response.status_code == 200
        data = response.json()
        # Allow some tolerance for test execution time
        assert 55 <= data["uptime_seconds"] <= 65

    @patch("app.api.routes_state._get_totals", new_callable=AsyncMock)
    def test_response_structure(self, mock_totals: AsyncMock, client: TestClient) -> None:
        """Test that /state returns expected response structure."""
        mock_totals.return_value = {
            "stored_messages": 0,
            "archived_versions": 0,
            "completed_summary_runs": 0,
            "completed_export_runs": 0,
        }

        response = client.get("/state")
        data = response.json()
        expected_keys = {
            "uptime_seconds",
            "last_poll_timestamp",
            "last_update_id",
            "latest_ingested_message_timestamp",
            "latest_summary_request_timestamp",
            "latest_summary_success_timestamp",
            "latest_export_success_timestamp",
            "totals",
        }
        assert set(data.keys()) == expected_keys

    def test_totals_default_when_db_unavailable(self, client: TestClient) -> None:
        """Test that totals default to zeros when DB is unavailable."""
        # No mocking — the real _get_totals will fail and return defaults
        response = client.get("/state")
        assert response.status_code == 200
        data = response.json()
        assert data["totals"] == {
            "stored_messages": 0,
            "archived_versions": 0,
            "completed_summary_runs": 0,
            "completed_export_runs": 0,
        }
