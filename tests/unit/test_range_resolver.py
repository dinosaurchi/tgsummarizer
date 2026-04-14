"""Tests for the time range resolver."""

from datetime import timedelta

from app.telegram.command_parser import TimeRange
from app.telegram.range_resolver import resolve_time_range


class TestResolveToday:
    def test_today_midnight(self) -> None:
        result = resolve_time_range(TimeRange(range_type="today", value=0))
        # range_start should be midnight
        assert result.range_start.hour == 0
        assert result.range_start.minute == 0
        assert result.range_start.second == 0
        assert result.range_start.microsecond == 0
        assert result.timezone_name == "Asia/Ho_Chi_Minh"

    def test_today_timezone(self) -> None:
        result = resolve_time_range(TimeRange(range_type="today", value=0), timezone_name="UTC")
        assert result.timezone_name == "UTC"


class TestResolveHours:
    def test_2_hours_ago(self) -> None:
        result = resolve_time_range(TimeRange(range_type="hours", value=2))
        diff = result.range_end - result.range_start
        assert abs(diff - timedelta(hours=2)) < timedelta(seconds=1)

    def test_1_hour(self) -> None:
        result = resolve_time_range(TimeRange(range_type="hours", value=1))
        diff = result.range_end - result.range_start
        assert abs(diff - timedelta(hours=1)) < timedelta(seconds=1)


class TestResolveDays:
    def test_3_days_ago(self) -> None:
        result = resolve_time_range(TimeRange(range_type="days", value=3))
        diff = result.range_end - result.range_start
        assert abs(diff - timedelta(days=3)) < timedelta(seconds=1)

    def test_1_day(self) -> None:
        result = resolve_time_range(TimeRange(range_type="days", value=1))
        diff = result.range_end - result.range_start
        assert abs(diff - timedelta(days=1)) < timedelta(seconds=1)


class TestResolveMinutes:
    def test_45_minutes_ago(self) -> None:
        result = resolve_time_range(TimeRange(range_type="minutes", value=45))
        diff = result.range_end - result.range_start
        assert abs(diff - timedelta(minutes=45)) < timedelta(seconds=1)

    def test_5_minutes(self) -> None:
        result = resolve_time_range(TimeRange(range_type="minutes", value=5))
        diff = result.range_end - result.range_start
        assert abs(diff - timedelta(minutes=5)) < timedelta(seconds=1)


class TestTimezoneHandling:
    def test_different_timezone(self) -> None:
        result = resolve_time_range(
            TimeRange(range_type="today", value=0), timezone_name="America/New_York"
        )
        assert result.timezone_name == "America/New_York"
        # Verify it's timezone-aware
        assert result.range_start.tzinfo is not None
        assert result.range_end.tzinfo is not None

    def test_default_timezone(self) -> None:
        result = resolve_time_range(TimeRange(range_type="hours", value=1))
        assert result.timezone_name == "Asia/Ho_Chi_Minh"
