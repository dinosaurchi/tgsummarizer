"""Telegram Topic Summary Bot configuration."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(env_prefix="", case_sensitive=False, extra="ignore")

    # Telegram settings
    telegram_bot_token: str = Field(..., description="Telegram bot token (required)")
    telegram_bot_username: str | None = Field(
        None, description="Telegram bot username (resolved at startup via getMe)"
    )
    telegram_test_chat_id: int | None = Field(None, description="Telegram chat ID for testing")
    telegram_api_base: str = Field("https://api.telegram.org", description="Telegram API base URL")

    # Database settings
    database_url: str = Field(
        "postgresql+asyncpg://postgres:postgres@db:5432/tgsumbot",
        description="Database connection URL",
    )

    # Timezone
    tz: str = Field("Asia/Ho_Chi_Minh", description="Timezone")

    # API settings
    api_host: str = Field("0.0.0.0", description="API host")
    api_port: int = Field(8080, description="API port")

    # OpenCode settings
    opencode_bin: str = Field("opencode", description="OpenCode binary path")
    opencode_config_dir: str = Field("/app/.opencode", description="OpenCode config directory")
    opencode_default_model: str = Field("opencode/big-pickle", description="OpenCode default model")
    opencode_default_agent: str | None = Field(None, description="OpenCode default agent")
    opencode_workspace_dir: str = Field(
        "/app/runtime/opencode-workspace", description="OpenCode workspace directory"
    )

    # Artifacts settings
    artifacts_dir: str = Field("/app/runtime/artifacts", description="Artifacts output directory")

    # Logging settings
    log_level: str = Field("INFO", description="Logging level")

    @field_validator("telegram_bot_token")
    @classmethod
    def validate_bot_token(cls, v: str) -> str:
        """Ensure TELEGRAM_BOT_TOKEN is set and not empty."""
        if not v or not v.strip():
            raise ValueError("TELEGRAM_BOT_TOKEN is required and cannot be empty")
        return v.strip()

    @property
    def api_bind(self) -> str:
        """Return API bind address as host:port string."""
        return f"{self.api_host}:{self.api_port}"

    # Backward compatibility alias
    @property
    def timezone(self) -> str:
        """Alias for tz for backward compatibility."""
        return self.tz


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and validate settings from environment (cached)."""
    return Settings()


__all__ = ["Settings", "get_settings"]
