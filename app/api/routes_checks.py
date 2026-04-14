"""Check endpoints for the Telegram Topic Summary Bot."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import APIRouter, Request

from app.config import Settings
from app.runtime_state import RuntimeState

router = APIRouter()


def get_runtime_state(request: Request) -> RuntimeState:
    """Get runtime state from app state."""
    return request.app.state.runtime_state  # type: ignore[no-any-return]


def get_settings(request: Request) -> Settings:
    """Get settings from app state."""
    return request.app.state.settings  # type: ignore[no-any-return]


async def _telegram_get(
    api_base: str, token: str, method: str, params: dict[str, Any] | None = None
) -> Any:
    """Make an async Telegram Bot API call and return the result."""
    url = f"{api_base}/bot{token}/{method}"
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        payload = resp.json()
        if not payload.get("ok"):
            desc = payload.get("description", "Unknown Telegram API error")
            raise RuntimeError(desc)
        return payload["result"]


@router.get("/checks/telegram")
async def telegram_check(request: Request) -> dict[str, Any]:
    """Check Telegram bot identity, webhook status, and optional test chat.

    Returns detailed bot information from the Telegram Bot API.
    Does not leak the bot token in the response.
    """
    settings = get_settings(request)

    try:
        bot = await _telegram_get(settings.telegram_api_base, settings.telegram_bot_token, "getMe")
        webhook = await _telegram_get(
            settings.telegram_api_base, settings.telegram_bot_token, "getWebhookInfo"
        )

        test_chat: Any = None
        if settings.telegram_test_chat_id:
            test_chat = await _telegram_get(
                settings.telegram_api_base,
                settings.telegram_bot_token,
                "getChat",
                params={"chat_id": settings.telegram_test_chat_id},
            )

        return {
            "ok": True,
            "bot": bot,
            "webhook": webhook,
            "test_chat": test_chat,
        }
    except Exception as exc:
        return {
            "ok": False,
            "bot": None,
            "webhook": None,
            "test_chat": None,
            "error": str(exc),
        }


@router.get("/checks/opencode")
async def opencode_check(request: Request) -> dict[str, Any]:
    """Check OpenCode binary availability and configuration.

    Returns structured info about whether the OpenCode binary is
    available in PATH and whether configuration is valid.
    """
    settings = get_settings(request)

    binary = settings.opencode_bin

    try:
        from app.opencode.preflight import opencode_preflight

        result = await opencode_preflight(settings)
        return {
            "ok": result.ok,
            "configured": True,
            "binary": binary,
            "binary_available": result.binary_available,
            "model": settings.opencode_default_model,
            "config_dir": settings.opencode_config_dir,
            "workspace_dir": settings.opencode_workspace_dir,
            "detail": result.detail,
        }
    except Exception as exc:
        import shutil

        return {
            "ok": False,
            "configured": True,
            "binary": binary,
            "binary_available": shutil.which(binary) is not None,
            "model": settings.opencode_default_model,
            "config_dir": settings.opencode_config_dir,
            "workspace_dir": settings.opencode_workspace_dir,
            "detail": str(exc),
        }
