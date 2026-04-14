"""Readiness check endpoint for the Telegram Topic Summary Bot."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import APIRouter, Request, Response
from sqlalchemy import text

from app.config import Settings
from app.runtime_state import RuntimeState

router = APIRouter()


def get_runtime_state(request: Request) -> RuntimeState:
    """Get runtime state from app state."""
    return request.app.state.runtime_state  # type: ignore[no-any-return]


def get_settings(request: Request) -> Settings:
    """Get settings from app state."""
    return request.app.state.settings  # type: ignore[no-any-return]


async def _check_database() -> dict[str, Any]:
    """Check database connectivity by executing SELECT 1."""
    try:
        from app.db.session import engine

        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return {"ok": True, "detail": "connected"}
    except Exception as exc:
        return {"ok": False, "detail": str(exc)}


async def _check_telegram(api_base: str, token: str) -> dict[str, Any]:
    """Check Telegram bot token validity via getMe."""
    try:
        url = f"{api_base}/bot{token}/getMe"
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            data = resp.json()
            if data.get("ok"):
                bot_info = data["result"]
                username = bot_info.get("username", "unknown")
                return {"ok": True, "detail": f"token valid, bot: @{username}"}
            return {"ok": False, "detail": data.get("description", "unknown error")}
    except Exception as exc:
        return {"ok": False, "detail": str(exc)}


def _check_polling(polling_active: bool) -> dict[str, Any]:
    """Check if Telegram long polling is active."""
    if polling_active:
        return {"ok": True, "detail": "polling active"}
    return {"ok": False, "detail": "polling not active"}


async def _check_opencode(settings: Settings) -> dict[str, Any]:
    """Check OpenCode availability via preflight."""
    try:
        from app.opencode.preflight import opencode_preflight

        result = await opencode_preflight(settings)
        return {"ok": result.ok, "detail": result.detail}
    except Exception as exc:
        return {"ok": False, "detail": str(exc)}


@router.get("/readyz")
async def readiness_check(request: Request, response: Response) -> dict[str, Any]:
    """Check all dependencies are reachable and healthy.

    Returns JSON with status of each dependency.
    Returns 503 only if essential services (database, telegram) are down.
    OpenCode and polling are reported but their failure does not affect
    overall readiness, since export must continue to work even if
    OpenCode is unavailable.
    """
    settings = get_settings(request)
    runtime_state = get_runtime_state(request)

    checks: dict[str, dict[str, Any]] = {
        "database": await _check_database(),
        "telegram": await _check_telegram(settings.telegram_api_base, settings.telegram_bot_token),
        "polling": _check_polling(runtime_state.polling_active),
        "opencode": await _check_opencode(settings),
    }

    # Only database and telegram are essential; opencode and polling are
    # informational — their failure must NOT make the service unhealthy.
    essential_ok = checks["database"]["ok"] and checks["telegram"]["ok"]
    if not essential_ok:
        response.status_code = 503

    return {"ok": essential_ok, "checks": checks}
