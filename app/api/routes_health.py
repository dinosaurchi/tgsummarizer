"""Health check endpoint for the Telegram Topic Summary Bot."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app import __version__
from app.runtime_state import RuntimeState

router = APIRouter()


def get_runtime_state(request: Request) -> RuntimeState:
    """Get runtime state from app state."""
    return request.app.state.runtime_state  # type: ignore[no-any-return]


@router.get("/healthz")
def healthz(request: Request) -> dict[str, object]:
    """Health check endpoint.

    Returns basic service information and status.
    """
    runtime_state = get_runtime_state(request)
    return {
        "service": "telegram-topic-summary-bot",
        "version": __version__,
        "start_time": runtime_state.start_time.isoformat(),
        "ok": True,
    }
