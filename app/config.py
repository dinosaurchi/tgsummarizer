from __future__ import annotations

from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = Field(default="dev", alias="APP_ENV")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    api_host: str = Field(default="0.0.0.0", alias="API_HOST")
    api_port: int = Field(default=8080, alias="API_PORT")
    timezone: str = Field(default="Asia/Ho_Chi_Minh", alias="TIMEZONE")
    artifacts_dir: str = Field(default="/app/runtime/artifacts", alias="ARTIFACTS_DIR")

    database_url: str = Field(alias="DATABASE_URL")

    telegram_bot_token: str = Field(alias="TELEGRAM_BOT_TOKEN")
    telegram_bot_username: str = Field(default="", alias="TELEGRAM_BOT_USERNAME")
    telegram_test_chat_id: str = Field(default="", alias="TELEGRAM_TEST_CHAT_ID")
    telegram_api_base: str = Field(default="https://api.telegram.org", alias="TELEGRAM_API_BASE")

    opencode_bin: str = Field(default="opencode", alias="OPENCODE_BIN")
    opencode_config_dir: str = Field(default="/app/.opencode", alias="OPENCODE_CONFIG_DIR")
    opencode_default_model: str = Field(default="", alias="OPENCODE_DEFAULT_MODEL")
    opencode_default_agent: str = Field(default="", alias="OPENCODE_DEFAULT_AGENT")
    opencode_workspace_dir: str = Field(
        default="/app/runtime/opencode-workspace", alias="OPENCODE_WORKSPACE_DIR"
    )
    opencode_timeout_seconds: int = Field(default=600, alias="OPENCODE_TIMEOUT_SECONDS")

    @field_validator("api_port")
    @classmethod
    def validate_api_port(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("API_PORT must be > 0")
        return value

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown timezone: {value}") from exc
        return value

    @field_validator("database_url", "telegram_bot_token")
    @classmethod
    def validate_non_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value.strip()

    @field_validator("opencode_timeout_seconds")
    @classmethod
    def validate_timeout(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("OPENCODE_TIMEOUT_SECONDS must be > 0")
        return value

    def timezone_info(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    def validate_opencode_required(self) -> None:
        missing: list[str] = []
        for env_name, value in [
            ("OPENCODE_BIN", self.opencode_bin),
            ("OPENCODE_DEFAULT_MODEL", self.opencode_default_model),
            ("OPENCODE_DEFAULT_AGENT", self.opencode_default_agent),
            ("OPENCODE_WORKSPACE_DIR", self.opencode_workspace_dir),
        ]:
            if not value.strip():
                missing.append(env_name)
        if missing:
            raise RuntimeError(
                "Required OpenCode configuration is missing or invalid: " + ", ".join(missing)
            )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
