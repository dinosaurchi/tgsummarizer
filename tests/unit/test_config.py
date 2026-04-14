"""Tests for the configuration module."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.config import Settings


class TestSettings:
    """Tests for Settings class."""

    def test_missing_token_raises_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test that missing TELEGRAM_BOT_TOKEN raises validation error."""
        monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
        monkeypatch.delenv("telegram_bot_token", raising=False)
        with pytest.raises(ValidationError) as exc_info:
            Settings()
        assert "telegram_bot_token" in str(exc_info.value)

    def test_empty_token_raises_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test that empty TELEGRAM_BOT_TOKEN raises validation error."""
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "")
        with pytest.raises(ValidationError) as exc_info:
            Settings()
        assert "TELEGRAM_BOT_TOKEN" in str(exc_info.value)

    def test_whitespace_token_raises_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test that whitespace-only TELEGRAM_BOT_TOKEN raises validation error."""
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "   ")
        with pytest.raises(ValidationError) as exc_info:
            Settings()
        assert "TELEGRAM_BOT_TOKEN" in str(exc_info.value)

    def test_valid_token_works(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test that valid TELEGRAM_BOT_TOKEN works."""
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11")
        settings = Settings()
        assert settings.telegram_bot_token == "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11"

    def test_token_is_stripped(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test that TELEGRAM_BOT_TOKEN is stripped of whitespace."""
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "  123456:ABC-DEF  ")
        settings = Settings()
        assert settings.telegram_bot_token == "123456:ABC-DEF"

    def test_default_database_url(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test default DATABASE_URL value."""
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
        settings = Settings()
        assert settings.database_url == "postgresql+asyncpg://postgres:postgres@db:5432/tgsumbot"

    def test_custom_database_url(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test custom DATABASE_URL value."""
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
        monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@host:5432/mydb")
        settings = Settings()
        assert settings.database_url == "postgresql://user:pass@host:5432/mydb"

    def test_default_tz(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test default TZ value."""
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
        settings = Settings()
        assert settings.tz == "Asia/Ho_Chi_Minh"

    def test_custom_tz(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test custom TZ value."""
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
        monkeypatch.setenv("TZ", "UTC")
        settings = Settings()
        assert settings.tz == "UTC"

    def test_default_api_host(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test default API_HOST value."""
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
        settings = Settings()
        assert settings.api_host == "0.0.0.0"

    def test_default_api_port(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test default API_PORT value."""
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
        settings = Settings()
        assert settings.api_port == 8080

    def test_custom_api_port(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test custom API_PORT value."""
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
        monkeypatch.setenv("API_PORT", "3000")
        settings = Settings()
        assert settings.api_port == 3000

    def test_default_log_level(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test default LOG_LEVEL value."""
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
        settings = Settings()
        assert settings.log_level == "INFO"

    def test_custom_log_level(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test custom LOG_LEVEL value."""
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
        monkeypatch.setenv("LOG_LEVEL", "DEBUG")
        settings = Settings()
        assert settings.log_level == "DEBUG"

    def test_optional_bot_username(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test TELEGRAM_BOT_USERNAME is optional."""
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
        settings = Settings()
        assert settings.telegram_bot_username is None

    def test_optional_test_chat_id(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test TELEGRAM_TEST_CHAT_ID is optional."""
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
        settings = Settings()
        assert settings.telegram_test_chat_id is None

    def test_api_bind_property(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test api_bind property."""
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
        settings = Settings()
        assert settings.api_bind == "0.0.0.0:8080"

    def test_timezone_alias(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test timezone alias for tz."""
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
        settings = Settings()
        assert settings.timezone == settings.tz

    def test_opencode_defaults(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test OpenCode default settings."""
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
        settings = Settings()
        assert settings.opencode_bin == "opencode"
        assert settings.opencode_config_dir == "/app/.opencode"
        assert settings.opencode_default_model == "opencode/big-pickle"
        assert settings.opencode_default_agent is None
        assert settings.opencode_workspace_dir == "/app/runtime/opencode-workspace"

    def test_artifacts_dir_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test default ARTIFACTS_DIR value."""
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
        settings = Settings()
        assert settings.artifacts_dir == "/app/runtime/artifacts"
