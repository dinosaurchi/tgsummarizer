"""Runtime state endpoint for the Telegram Topic Summary Bot."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Request

from app.runtime_state import RuntimeState

router = APIRouter()


def get_runtime_state(request: Request) -> RuntimeState:
    """Get runtime state from app state."""
    return request.app.state.runtime_state  # type: ignore[no-any-return]


def _fmt(dt: datetime | None) -> str | None:
    """Format a datetime to ISO string, returning None if dt is None."""
    if dt is None:
        return None
    return dt.isoformat()


async def _get_totals() -> dict[str, int]:
    """Query DB-backed totals for stored messages, versions, and completed runs."""
    try:
        from app.db.repository import MessageRepository
        from app.db.session import async_session_factory

        async with async_session_factory() as session:
            repo = MessageRepository()
            total_messages = await repo.get_total_message_count(session)
            total_versions = await repo.get_total_version_count(session)
            run_counts = await repo.get_completed_run_counts(session)

        return {
            "stored_messages": total_messages,
            "archived_versions": total_versions,
            "completed_summary_runs": run_counts.get("summary", 0),
            "completed_export_runs": run_counts.get("export", 0),
        }
    except Exception:
        return {
            "stored_messages": 0,
            "archived_versions": 0,
            "completed_summary_runs": 0,
            "completed_export_runs": 0,
        }


@router.get("/state")
async def state(request: Request) -> dict[str, Any]:
    """Get full operational state and debug snapshot.

    Returns in-memory runtime values and DB-backed totals.
    """
    runtime_state = get_runtime_state(request)

    now = datetime.now(UTC)
    uptime = (now - runtime_state.start_time).total_seconds()

    totals = await _get_totals()

    return {
        "uptime_seconds": int(uptime),
        "last_poll_timestamp": _fmt(runtime_state.last_poll_timestamp),
        "last_update_id": runtime_state.last_update_id,
        "latest_ingested_message_timestamp": _fmt(runtime_state.latest_message_timestamp),
        "latest_summary_request_timestamp": _fmt(runtime_state.latest_summary_request_timestamp),
        "latest_summary_success_timestamp": _fmt(runtime_state.latest_summary_success_timestamp),
        "latest_export_success_timestamp": _fmt(runtime_state.latest_export_success_timestamp),
        "totals": totals,
    }
