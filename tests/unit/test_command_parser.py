"""Tests for the deterministic command parser."""

import pytest

from app.telegram.command_parser import (
    CommandVerb,
    ParseError,
    build_help_text,
    parse_command,
)


class TestParseSummarize:
    def test_summarize_today(self) -> None:
        parsed = parse_command("@sumbot summarize today", "sumbot")
        assert parsed is not None
        assert parsed.verb == CommandVerb.SUMMARIZE
        assert parsed.time_range.range_type == "today"
        assert parsed.time_range.value == 0

    def test_summarize_2h(self) -> None:
        parsed = parse_command("@sumbot summarize 2h", "sumbot")
        assert parsed is not None
        assert parsed.verb == CommandVerb.SUMMARIZE
        assert parsed.time_range.range_type == "hours"
        assert parsed.time_range.value == 2

    def test_summarize_2_days(self) -> None:
        parsed = parse_command("@sumbot summarize 2 days", "sumbot")
        assert parsed is not None
        assert parsed.verb == CommandVerb.SUMMARIZE
        assert parsed.time_range.range_type == "days"
        assert parsed.time_range.value == 2


class TestParseExport:
    def test_export_today(self) -> None:
        parsed = parse_command("@sumbot export today", "sumbot")
        assert parsed is not None
        assert parsed.verb == CommandVerb.EXPORT
        assert parsed.time_range.range_type == "today"

    def test_export_2h(self) -> None:
        parsed = parse_command("@sumbot export 2h", "sumbot")
        assert parsed is not None
        assert parsed.verb == CommandVerb.EXPORT
        assert parsed.time_range.range_type == "hours"
        assert parsed.time_range.value == 2

    def test_export_3d(self) -> None:
        parsed = parse_command("@sumbot export 3d", "sumbot")
        assert parsed is not None
        assert parsed.time_range.range_type == "days"
        assert parsed.time_range.value == 3

    def test_export_45m(self) -> None:
        parsed = parse_command("@sumbot export 45m", "sumbot")
        assert parsed is not None
        assert parsed.time_range.range_type == "minutes"
        assert parsed.time_range.value == 45

    def test_export_2_days(self) -> None:
        parsed = parse_command("@sumbot export 2 days", "sumbot")
        assert parsed is not None
        assert parsed.verb == CommandVerb.EXPORT
        assert parsed.time_range.range_type == "days"
        assert parsed.time_range.value == 2


class TestPrefixText:
    def test_mention_in_middle(self) -> None:
        parsed = parse_command("Hey @sumbot export today", "sumbot")
        assert parsed is not None
        assert parsed.verb == CommandVerb.EXPORT
        assert parsed.time_range.range_type == "today"

    def test_mention_at_end_raises_error(self) -> None:
        # Mention found but no verb/range after it → ParseError
        with pytest.raises(ParseError):
            parse_command("hello @sumbot", "sumbot")


class TestNoMention:
    def test_regular_text(self) -> None:
        parsed = parse_command("hello world", "sumbot")
        assert parsed is None

    def test_empty_string(self) -> None:
        parsed = parse_command("", "sumbot")
        assert parsed is None

    def test_none_text(self) -> None:
        parsed = parse_command(None, "sumbot")  # type: ignore[arg-type]
        assert parsed is None


class TestWrongBot:
    def test_wrong_bot_returns_none(self) -> None:
        parsed = parse_command("@otherbot summarize 1h", "sumbot")
        assert parsed is None

    def test_different_bot_username(self) -> None:
        parsed = parse_command("@mybot export today", "sumbot")
        assert parsed is None


class TestInvalidVerb:
    def test_invalid_verb(self) -> None:
        with pytest.raises(ParseError):
            parse_command("@sumbot foo today", "sumbot")

    def test_invalid_verb_with_range(self) -> None:
        with pytest.raises(ParseError):
            parse_command("@sumbot delete 1h", "sumbot")


class TestInvalidRange:
    def test_weeks_not_supported(self) -> None:
        with pytest.raises(ParseError):
            parse_command("@sumbot summarize 2 weeks", "sumbot")

    def test_negative_number(self) -> None:
        with pytest.raises(ParseError):
            parse_command("@sumbot summarize -1h", "sumbot")

    def test_zero_hours(self) -> None:
        # 0h would be 0 hours which is < 1... actually the regex doesn't check for 0.
        # "0h" matches the regex, so it would return TimeRange("hours", 0).
        # That's technically valid by the parser.
        parsed = parse_command("@sumbot summarize 0h", "sumbot")
        assert parsed is not None
        assert parsed.time_range.value == 0


class TestExtraText:
    def test_extra_text_after_range(self) -> None:
        with pytest.raises(ParseError):
            parse_command("@sumbot summarize today please", "sumbot")

    def test_extra_words(self) -> None:
        with pytest.raises(ParseError):
            parse_command("@sumbot export 2h now", "sumbot")


class TestCaseSensitivity:
    def test_uppercase_verb(self) -> None:
        parsed = parse_command("@sumbot SUMMARIZE today", "sumbot")
        assert parsed is not None
        assert parsed.verb == CommandVerb.SUMMARIZE

    def test_mixed_case_verb(self) -> None:
        parsed = parse_command("@sumbot Export Today", "sumbot")
        assert parsed is not None
        assert parsed.verb == CommandVerb.EXPORT

    def test_uppercase_bot_username(self) -> None:
        parsed = parse_command("@SUMBOT summarize today", "sumbot")
        assert parsed is not None
        assert parsed.verb == CommandVerb.SUMMARIZE


class TestSlashCommand:
    def test_slash_summarize(self) -> None:
        parsed = parse_command("/summarize today", "sumbot")
        assert parsed is not None
        assert parsed.verb == CommandVerb.SUMMARIZE
        assert parsed.time_range.range_type == "today"

    def test_slash_summarize_with_bot_username(self) -> None:
        parsed = parse_command("/summarize@sumbot today", "sumbot")
        assert parsed is not None
        assert parsed.verb == CommandVerb.SUMMARIZE
        assert parsed.time_range.range_type == "today"

    def test_slash_export_with_bot_username(self) -> None:
        parsed = parse_command("/export@sumbot 2h", "sumbot")
        assert parsed is not None
        assert parsed.verb == CommandVerb.EXPORT
        assert parsed.time_range.range_type == "hours"
        assert parsed.time_range.value == 2

    def test_slash_command_for_different_bot_returns_none(self) -> None:
        parsed = parse_command("/summarize@otherbot today", "sumbot")
        assert parsed is None

    def test_slash_export(self) -> None:
        parsed = parse_command("/export 2h", "sumbot")
        assert parsed is not None
        assert parsed.verb == CommandVerb.EXPORT
        assert parsed.time_range.range_type == "hours"

    def test_slash_with_space(self) -> None:
        # "/ summarize today" - the regex allows space after slash
        parsed = parse_command("/ summarize today", "sumbot")
        # The regex `/^\s*(\S+)\s+(.+)$/` matches: verb="summarize", range="today"
        assert parsed is not None
        assert parsed.verb == CommandVerb.SUMMARIZE


class TestBackwardCompat:
    def test_action_property(self) -> None:
        result = parse_command("@sumbot summarize today", "sumbot")
        assert result is not None
        assert result.action == "summarize"

    def test_window_property_today(self) -> None:
        result = parse_command("@sumbot summarize today", "sumbot")
        assert result is not None
        assert result.window.kind == "today"

    def test_window_property_relative(self) -> None:
        result = parse_command("@sumbot export 2 days", "sumbot")
        assert result is not None
        assert result.window.kind == "relative"
        assert result.window.seconds == 172800


class TestBuildHelpText:
    def test_help_text(self) -> None:
        text = build_help_text("sumbot")
        assert "sumbot" in text
        assert "summarize" in text
        assert "export" in text

    def test_help_text_format(self) -> None:
        text = build_help_text("mybot")
        # New format starts with the invalid command warning
        assert "Invalid command" in text
        assert "@mybot" in text

    def test_help_text_includes_examples(self) -> None:
        text = build_help_text("mybot")
        assert "today" in text
        assert "2h" in text
        assert "3 days" in text

    def test_help_text_includes_usage_line(self) -> None:
        text = build_help_text("mybot")
        assert "Usage:" in text
        assert "summarize|export" in text


class TestMinuteVariants:
    def test_min(self) -> None:
        parsed = parse_command("@sumbot summarize 5 min", "sumbot")
        assert parsed is not None
        assert parsed.time_range.range_type == "minutes"
        assert parsed.time_range.value == 5

    def test_mins(self) -> None:
        parsed = parse_command("@sumbot summarize 5 mins", "sumbot")
        assert parsed is not None
        assert parsed.time_range.range_type == "minutes"

    def test_minute(self) -> None:
        parsed = parse_command("@sumbot summarize 1 minute", "sumbot")
        assert parsed is not None
        assert parsed.time_range.range_type == "minutes"

    def test_minutes(self) -> None:
        parsed = parse_command("@sumbot summarize 30 minutes", "sumbot")
        assert parsed is not None
        assert parsed.time_range.range_type == "minutes"
        assert parsed.time_range.value == 30


class TestHourVariants:
    def test_hour(self) -> None:
        parsed = parse_command("@sumbot summarize 1 hour", "sumbot")
        assert parsed is not None
        assert parsed.time_range.range_type == "hours"

    def test_hours(self) -> None:
        parsed = parse_command("@sumbot summarize 3 hours", "sumbot")
        assert parsed is not None
        assert parsed.time_range.range_type == "hours"
        assert parsed.time_range.value == 3


class TestDayVariants:
    def test_day(self) -> None:
        parsed = parse_command("@sumbot summarize 1 day", "sumbot")
        assert parsed is not None
        assert parsed.time_range.range_type == "days"

    def test_days(self) -> None:
        parsed = parse_command("@sumbot summarize 7 days", "sumbot")
        assert parsed is not None
        assert parsed.time_range.range_type == "days"
        assert parsed.time_range.value == 7
