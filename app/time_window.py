from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class TimeWindowSpec:
    raw: str
    kind: str
    seconds: int | None = None


_UNIT_SECONDS = {
    "m": 60,
    "min": 60,
    "mins": 60,
    "minute": 60,
    "minutes": 60,
    "h": 3600,
    "hr": 3600,
    "hrs": 3600,
    "hour": 3600,
    "hours": 3600,
    "d": 86400,
    "day": 86400,
    "days": 86400,
}


def parse_time_window(raw: str) -> TimeWindowSpec:
    text = raw.strip().lower()
    if text == "today":
        return TimeWindowSpec(raw=raw, kind="today", seconds=None)
    parts = text.split()
    if len(parts) == 1:
        number = ""
        unit = ""
        for char in parts[0]:
            if char.isdigit() and not unit:
                number += char
            else:
                unit += char
        if not number or not unit:
            raise ValueError(f"Unsupported time window: {raw}")
        value = int(number)
        if value <= 0:
            raise ValueError("Time window must be > 0")
        if unit not in _UNIT_SECONDS:
            raise ValueError(f"Unsupported time unit: {unit}")
        return TimeWindowSpec(raw=raw, kind="relative", seconds=value * _UNIT_SECONDS[unit])
    if len(parts) == 2 and parts[0].isdigit():
        value = int(parts[0])
        unit = parts[1]
        if value <= 0:
            raise ValueError("Time window must be > 0")
        if unit not in _UNIT_SECONDS:
            raise ValueError(f"Unsupported time unit: {unit}")
        return TimeWindowSpec(raw=raw, kind="relative", seconds=value * _UNIT_SECONDS[unit])
    raise ValueError(f"Unsupported time window: {raw}")


def resolve_window_start(*, now: datetime, timezone: ZoneInfo, spec: TimeWindowSpec) -> datetime:
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    if spec.kind == "today":
        local_now = now.astimezone(timezone)
        start_local = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
        return start_local.astimezone(now.tzinfo)
    assert spec.seconds is not None
    return now - timedelta(seconds=spec.seconds)
