"""Time range resolver — converts parsed time ranges to absolute datetime boundaries."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.telegram.command_parser import TimeRange


@dataclass
class ResolvedTimeRange:
    range_start: datetime  # timezone-aware
    range_end: datetime  # timezone-aware (now)
    timezone_name: str


def resolve_time_range(
    time_range: TimeRange | None, timezone_name: str = "Asia/Ho_Chi_Minh"
) -> ResolvedTimeRange | None:
    """Convert a parsed time range to absolute datetime boundaries."""
    now = datetime.now(ZoneInfo(timezone_name))

    if time_range is None:
        # Default: last 24 hours
        return ResolvedTimeRange(
            range_start=now - timedelta(hours=24),
            range_end=now,
            timezone_name=timezone_name,
        )

    if time_range.range_type == "today":
        range_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif time_range.range_type == "hours":
        range_start = now - timedelta(hours=time_range.value)
    elif time_range.range_type == "days":
        range_start = now - timedelta(days=time_range.value)
    elif time_range.range_type == "minutes":
        range_start = now - timedelta(minutes=time_range.value)
    else:
        raise ValueError(f"Unknown range type: {time_range.range_type}")

    return ResolvedTimeRange(range_start=range_start, range_end=now, timezone_name=timezone_name)
