from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from app.time_window import parse_time_window, resolve_window_start


def test_parse_time_window_relative() -> None:
    spec = parse_time_window("2h")
    assert spec.kind == "relative"
    assert spec.seconds == 7200


def test_parse_time_window_today() -> None:
    spec = parse_time_window("today")
    now = datetime(2026, 4, 14, 10, 30, tzinfo=timezone.utc)
    start = resolve_window_start(now=now, timezone=ZoneInfo("Asia/Ho_Chi_Minh"), spec=spec)
    assert start.isoformat() == "2026-04-13T17:00:00+00:00"


def test_parse_time_window_invalid() -> None:
    with pytest.raises(ValueError):
        parse_time_window("yesterday")
