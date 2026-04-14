"""Tests for the /readyz endpoint."""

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


class TestReadyzEndpoint:
    """Tests for the /readyz endpoint."""

    @patch("app.api.routes_readyz._check_opencode", new_callable=AsyncMock)
    @patch("app.api.routes_readyz._check_telegram", new_callable=AsyncMock)
    @patch("app.api.routes_readyz._check_database", new_callable=AsyncMock)
    def test_all_checks_healthy(
        self,
        mock_db: AsyncMock,
        mock_telegram: AsyncMock,
        mock_opencode: AsyncMock,
        client: TestClient,
    ) -> None:
        """Test that /readyz returns ok=True when all checks pass."""
        mock_db.return_value = {"ok": True, "detail": "connected"}
        mock_telegram.return_value = {"ok": True, "detail": "token valid, bot: @sumbot"}
        mock_opencode.return_value = {"ok": True, "detail": "ready"}

        client.app.state.runtime_state.polling_active = True  # type: ignore[union-attr]

        response = client.get("/readyz")
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert data["checks"]["database"]["ok"] is True
        assert data["checks"]["telegram"]["ok"] is True
        assert data["checks"]["polling"]["ok"] is True
        assert data["checks"]["opencode"]["ok"] is True

    @patch("app.api.routes_readyz._check_opencode", new_callable=AsyncMock)
    @patch("app.api.routes_readyz._check_telegram", new_callable=AsyncMock)
    @patch("app.api.routes_readyz._check_database", new_callable=AsyncMock)
    def test_database_failure_returns_503(
        self,
        mock_db: AsyncMock,
        mock_telegram: AsyncMock,
        mock_opencode: AsyncMock,
        client: TestClient,
    ) -> None:
        """Test that /readyz returns 503 when database check fails."""
        mock_db.return_value = {"ok": False, "detail": "connection refused"}
        mock_telegram.return_value = {"ok": True, "detail": "token valid, bot: @sumbot"}
        mock_opencode.return_value = {"ok": True, "detail": "ready"}

        client.app.state.runtime_state.polling_active = True  # type: ignore[union-attr]

        response = client.get("/readyz")
        assert response.status_code == 503
        data = response.json()
        assert data["ok"] is False
        assert data["checks"]["database"]["ok"] is False
        assert "connection refused" in data["checks"]["database"]["detail"]

    @patch("app.api.routes_readyz._check_opencode", new_callable=AsyncMock)
    @patch("app.api.routes_readyz._check_telegram", new_callable=AsyncMock)
    @patch("app.api.routes_readyz._check_database", new_callable=AsyncMock)
    def test_telegram_failure_returns_503(
        self,
        mock_db: AsyncMock,
        mock_telegram: AsyncMock,
        mock_opencode: AsyncMock,
        client: TestClient,
    ) -> None:
        """Test that /readyz returns 503 when telegram check fails."""
        mock_db.return_value = {"ok": True, "detail": "connected"}
        mock_telegram.return_value = {"ok": False, "detail": "Unauthorized"}
        mock_opencode.return_value = {"ok": True, "detail": "ready"}

        client.app.state.runtime_state.polling_active = True  # type: ignore[union-attr]

        response = client.get("/readyz")
        assert response.status_code == 503
        data = response.json()
        assert data["ok"] is False
        assert data["checks"]["telegram"]["ok"] is False

    @patch("app.api.routes_readyz._check_opencode", new_callable=AsyncMock)
    @patch("app.api.routes_readyz._check_telegram", new_callable=AsyncMock)
    @patch("app.api.routes_readyz._check_database", new_callable=AsyncMock)
    def test_opencode_not_configured_still_ok(
        self,
        mock_db: AsyncMock,
        mock_telegram: AsyncMock,
        mock_opencode: AsyncMock,
        client: TestClient,
    ) -> None:
        """Test that /readyz returns 200 when opencode is not ready but essential services are OK.

        OpenCode is non-essential — export must continue to work even if
        OpenCode is unavailable.
        """
        mock_db.return_value = {"ok": True, "detail": "connected"}
        mock_telegram.return_value = {"ok": True, "detail": "token valid, bot: @sumbot"}
        mock_opencode.return_value = {"ok": False, "detail": "opencode binary not found in PATH"}

        client.app.state.runtime_state.polling_active = True  # type: ignore[union-attr]

        response = client.get("/readyz")
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert data["checks"]["opencode"]["ok"] is False
        assert "not found" in data["checks"]["opencode"]["detail"]

    @patch("app.api.routes_readyz._check_opencode", new_callable=AsyncMock)
    @patch("app.api.routes_readyz._check_telegram", new_callable=AsyncMock)
    @patch("app.api.routes_readyz._check_database", new_callable=AsyncMock)
    def test_polling_not_active_still_ok(
        self,
        mock_db: AsyncMock,
        mock_telegram: AsyncMock,
        mock_opencode: AsyncMock,
        client: TestClient,
    ) -> None:
        """Test that /readyz returns 200 when polling is not active but essential services are OK.

        Polling is informational — it may not be active on startup and should
        not make the service unhealthy.
        """
        mock_db.return_value = {"ok": True, "detail": "connected"}
        mock_telegram.return_value = {"ok": True, "detail": "token valid, bot: @sumbot"}
        mock_opencode.return_value = {"ok": True, "detail": "ready"}

        # Ensure polling_active is False
        client.app.state.runtime_state.polling_active = False  # type: ignore[union-attr]

        response = client.get("/readyz")
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert data["checks"]["polling"]["ok"] is False

    @patch("app.api.routes_readyz._check_opencode", new_callable=AsyncMock)
    @patch("app.api.routes_readyz._check_telegram", new_callable=AsyncMock)
    @patch("app.api.routes_readyz._check_database", new_callable=AsyncMock)
    def test_response_structure(
        self,
        mock_db: AsyncMock,
        mock_telegram: AsyncMock,
        mock_opencode: AsyncMock,
        client: TestClient,
    ) -> None:
        """Test that /readyz returns expected response structure."""
        mock_db.return_value = {"ok": True, "detail": "connected"}
        mock_telegram.return_value = {"ok": True, "detail": "token valid, bot: @sumbot"}
        mock_opencode.return_value = {"ok": True, "detail": "ready"}

        client.app.state.runtime_state.polling_active = True  # type: ignore[union-attr]

        response = client.get("/readyz")
        data = response.json()
        assert "ok" in data
        assert "checks" in data
        assert set(data["checks"].keys()) == {"database", "telegram", "polling", "opencode"}
        for _check_name, check_data in data["checks"].items():
            assert "ok" in check_data
            assert "detail" in check_data
