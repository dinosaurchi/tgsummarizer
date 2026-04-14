"""Runtime state endpoint for the Telegram Topic Summary Bot."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.runtime_state import RuntimeState

router = APIRouter()


def get_runtime_state(request: Request) -> RuntimeState:
    """Get runtime state from app state."""
    return request.app.state.runtime_state  # type: ignore[no-any-return]


@router.get("/state")
def state(request: Request) -> dict[str, object]:
    """Get current runtime state.

    Returns information about the bot's current state including
    timestamps of various operations. This will be enhanced in Pass 4.
    """
    runtime_state = get_runtime_state(request)
    return {
        "ok": True,
        "runtime": runtime_state.to_dict(),
    }
