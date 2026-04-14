"""Tests for the OpenCode preflight module."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from app.config import Settings
from app.opencode.preflight import OpenCodePreflightResult, opencode_preflight


def _make_settings() -> Settings:
    """Create Settings with minimal required fields for testing."""
    return Settings(
        telegram_bot_token="test-token",
        database_url="postgresql://u:p@localhost:5432/db",
    )


class TestOpenCodePreflight:
    """Tests for the opencode_preflight function."""

    @patch("app.opencode.preflight.shutil.which", return_value="/usr/bin/opencode")
    @patch("app.opencode.preflight.Path.exists", return_value=True)
    async def test_binary_available_config_valid(
        self, mock_exists: MagicMock, mock_which: MagicMock
    ) -> None:
        """Test preflight when binary is available and config is valid."""
        settings = _make_settings()
        result = await opencode_preflight(settings)
        assert isinstance(result, OpenCodePreflightResult)
        assert result.ok is True
        assert result.binary_available is True
        assert result.config_valid is True
        assert result.detail == "ready"

    @patch("app.opencode.preflight.shutil.which", return_value=None)
    async def test_binary_not_found(self, mock_which: MagicMock) -> None:
        """Test preflight when binary is not found in PATH."""
        settings = _make_settings()
        result = await opencode_preflight(settings)
        assert result.ok is False
        assert result.binary_available is False
        assert result.config_valid is False
        assert "not found" in result.detail

    @patch("app.opencode.preflight.shutil.which", return_value="/usr/bin/opencode")
    @patch("app.opencode.preflight.Path.exists", return_value=False)
    async def test_config_dir_missing(self, mock_exists: MagicMock, mock_which: MagicMock) -> None:
        """Test preflight when config directory does not exist."""
        settings = _make_settings()
        result = await opencode_preflight(settings)
        assert result.ok is False
        assert result.binary_available is True
        assert result.config_valid is False
        assert "config directory not found" in result.detail

    @patch("app.opencode.preflight.shutil.which", return_value=None)
    async def test_custom_binary_name(self, mock_which: MagicMock) -> None:
        """Test preflight with custom binary name."""
        settings = _make_settings()
        result = await opencode_preflight(settings)
        mock_which.assert_called_once_with("opencode")
        assert result.ok is False
