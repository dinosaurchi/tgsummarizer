"""Tests for the OpenCode preflight module."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from app.config import Settings
from app.opencode.errors import OpenCodeBinaryNotFoundError, OpenCodeConfigError
from app.opencode.preflight import OpenCodePreflightResult, opencode_preflight


def _make_settings() -> Settings:
    """Create Settings with minimal required fields for testing."""
    return Settings(
        telegram_bot_token="test-token",
        database_url="postgresql://u:p@localhost:5432/db",
    )


class TestOpenCodePreflight:
    """Tests for the opencode_preflight function."""

    @patch("app.opencode.preflight.OpenCodeRunner")
    async def test_binary_available_config_valid(self, mock_runner_cls) -> None:
        """Test preflight when binary is available and config is valid."""
        mock_instance = MagicMock()
        mock_instance.validate = AsyncMock(return_value=None)
        mock_runner_cls.return_value = mock_instance

        settings = _make_settings()
        result = await opencode_preflight(settings)
        assert isinstance(result, OpenCodePreflightResult)
        assert result.ok is True
        assert result.binary_available is True
        assert result.config_valid is True
        assert result.detail == "OpenCode is ready"
        mock_instance.validate.assert_called_once()

    @patch("app.opencode.preflight.OpenCodeRunner")
    async def test_binary_not_found(self, mock_runner_cls) -> None:
        """Test preflight when binary is not found in PATH."""
        mock_instance = MagicMock()
        mock_instance.validate = MagicMock(side_effect=OpenCodeBinaryNotFoundError("not found"))
        mock_runner_cls.return_value = mock_instance

        settings = _make_settings()
        result = await opencode_preflight(settings)
        assert result.ok is False
        assert result.binary_available is False
        assert result.config_valid is False
        assert "not found" in result.detail

    @patch("app.opencode.preflight.OpenCodeRunner")
    async def test_config_dir_missing(self, mock_runner_cls) -> None:
        """Test preflight when config directory does not exist."""
        mock_instance = MagicMock()
        mock_instance.validate = MagicMock(side_effect=OpenCodeConfigError("does not exist"))
        mock_runner_cls.return_value = mock_instance

        settings = _make_settings()
        result = await opencode_preflight(settings)
        assert result.ok is False
        assert result.binary_available is True
        assert result.config_valid is False
        assert "does not exist" in result.detail

    @patch("app.opencode.preflight.OpenCodeRunner")
    async def test_custom_binary_name(self, mock_runner_cls) -> None:
        """Test preflight with custom binary name."""
        mock_instance = MagicMock()
        mock_instance.validate = MagicMock(side_effect=OpenCodeBinaryNotFoundError("not found"))
        mock_runner_cls.return_value = mock_instance

        settings = _make_settings()
        result = await opencode_preflight(settings)
        assert result.ok is False
