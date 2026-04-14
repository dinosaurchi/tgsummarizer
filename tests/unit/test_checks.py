"""Tests for the /checks/telegram and /checks/opencode endpoints."""

from __future__ import annotations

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


class TestChecksTelegramEndpoint:
    """Tests for the /checks/telegram endpoint."""

    @patch("app.api.routes_checks._telegram_get", new_callable=AsyncMock)
    def test_telegram_check_success(self, mock_get: AsyncMock, client: TestClient) -> None:
        """Test successful Telegram check returns bot and webhook info."""
        mock_get.side_effect = [
            {"id": 123456789, "is_bot": True, "first_name": "SumBot", "username": "sumbot"},
            {"url": "", "has_webhook": False, "last_error_date": None},
        ]

        response = client.get("/checks/telegram")
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert data["bot"]["username"] == "sumbot"
        assert data["bot"]["id"] == 123456789
        assert data["webhook"]["url"] == ""
        assert data["test_chat"] is None

    @patch("app.api.routes_checks._telegram_get", new_callable=AsyncMock)
    def test_telegram_check_failure(self, mock_get: AsyncMock, client: TestClient) -> None:
        """Test Telegram check with invalid token returns ok=False."""
        mock_get.side_effect = RuntimeError("Unauthorized")

        response = client.get("/checks/telegram")
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is False
        assert data["bot"] is None
        assert data["webhook"] is None
        assert "Unauthorized" in data["error"]

    @patch("app.api.routes_checks._telegram_get", new_callable=AsyncMock)
    def test_telegram_check_with_test_chat(self, mock_get: AsyncMock, client: TestClient) -> None:
        """Test Telegram check with test_chat_id returns chat info."""
        mock_get.side_effect = [
            {"id": 123456789, "is_bot": True, "first_name": "SumBot", "username": "sumbot"},
            {"url": "", "has_webhook": False, "last_error_date": None},
            {"id": -1001, "title": "Test Chat", "type": "group"},
        ]

        # Set test_chat_id on settings
        client.app.state.settings.telegram_test_chat_id = -1001  # type: ignore[union-attr]

        response = client.get("/checks/telegram")
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert data["test_chat"]["title"] == "Test Chat"

    def test_telegram_check_response_structure(self, client: TestClient) -> None:
        """Test that /checks/telegram returns expected structure on failure."""
        # Without mocking, the real httpx call will fail
        response = client.get("/checks/telegram")
        assert response.status_code == 200
        data = response.json()
        assert "ok" in data
        assert "bot" in data
        assert "webhook" in data
        assert "test_chat" in data


class TestChecksOpencodeEndpoint:
    """Tests for the /checks/opencode endpoint."""

    @patch("app.opencode.preflight.opencode_preflight", new_callable=AsyncMock)
    def test_opencode_binary_available(self, mock_preflight: AsyncMock, client: TestClient) -> None:
        """Test /checks/opencode when binary is available and config is valid."""
        from app.opencode.preflight import OpenCodePreflightResult

        mock_preflight.return_value = OpenCodePreflightResult(
            ok=True,
            binary_available=True,
            config_valid=True,
            detail="OpenCode is ready",
        )

        response = client.get("/checks/opencode")
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert data["binary_available"] is True

    @patch("app.opencode.preflight.opencode_preflight", new_callable=AsyncMock)
    def test_opencode_binary_not_found(self, mock_preflight: AsyncMock, client: TestClient) -> None:
        """Test /checks/opencode when binary is not found."""
        from app.opencode.preflight import OpenCodePreflightResult

        mock_preflight.return_value = OpenCodePreflightResult(
            ok=False,
            binary_available=False,
            config_valid=False,
            detail="OpenCode binary 'opencode' not found in PATH",
        )

        response = client.get("/checks/opencode")
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is False
        assert data["binary_available"] is False
        assert "not found" in data["detail"]

    @patch("app.opencode.preflight.opencode_preflight", new_callable=AsyncMock)
    def test_opencode_config_dir_missing(
        self, mock_preflight: AsyncMock, client: TestClient
    ) -> None:
        """Test /checks/opencode when config directory is missing."""
        from app.opencode.preflight import OpenCodePreflightResult

        mock_preflight.return_value = OpenCodePreflightResult(
            ok=False,
            binary_available=True,
            config_valid=False,
            detail="OpenCode config dir '/some/path' does not exist",
        )

        response = client.get("/checks/opencode")
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is False
        assert data["binary_available"] is True
        assert "does not exist" in data["detail"]

    def test_opencode_response_structure(self, client: TestClient) -> None:
        """Test that /checks/opencode returns expected structure."""
        response = client.get("/checks/opencode")
        assert response.status_code == 200
        data = response.json()
        expected_keys = {
            "ok",
            "configured",
            "binary",
            "binary_available",
            "model",
            "config_dir",
            "workspace_dir",
            "detail",
        }
        assert set(data.keys()) == expected_keys

    def test_opencode_does_not_leak_token(self, client: TestClient) -> None:
        """Test that /checks/opencode does not leak the bot token."""
        response = client.get("/checks/opencode")
        data = response.json()
        response_str = str(data)
        assert "test-token" not in response_str
