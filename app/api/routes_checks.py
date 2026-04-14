"""Check endpoints for the Telegram Topic Summary Bot."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from app.config import Settings
from app.runtime_state import RuntimeState
from app.telegram.credential_check import check_telegram_credentials

router = APIRouter()


def get_runtime_state(request: Request) -> RuntimeState:
    """Get runtime state from app state."""
    return request.app.state.runtime_state  # type: ignore[no-any-return]


def get_settings(request: Request) -> Settings:
    """Get settings from app state."""
    return request.app.state.settings  # type: ignore[no-any-return]


@router.get("/checks/telegram")
def telegram_check(request: Request) -> dict[str, Any]:
    """Check Telegram credentials.

    Verifies the bot token and returns bot identity information.
    """
    settings = get_settings(request)
    runtime_state = get_runtime_state(request)

    telegram_ok = False
    telegram_error = None
    result: dict[str, Any] = {}

    try:
        result = check_telegram_credentials(settings)
        telegram_ok = True
        runtime_state.last_telegram_error = None
    except Exception as exc:
        telegram_error = str(exc)
        runtime_state.last_telegram_error = telegram_error

    return {
        "ok": telegram_ok,
        "error": telegram_error,
        "result": result if telegram_ok else None,
    }


@router.get("/checks/opencode")
def opencode_check() -> dict[str, Any]:
    """Check OpenCode availability.

    Returns placeholder for now - OpenCode integration will be
    implemented in later passes.
    """
    return {
        "ok": False,
        "implemented": False,
        "message": "OpenCode preflight will be implemented in later passes.",
    }
