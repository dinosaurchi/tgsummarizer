import pytest

from app.telegram.command_parser import parse_command


def test_parse_summarize_today() -> None:
    parsed = parse_command("@sumbot summarize today", "sumbot")
    assert parsed.action == "summarize"
    assert parsed.window.kind == "today"


def test_parse_export_relative_window() -> None:
    parsed = parse_command("@sumbot export 2 days", "sumbot")
    assert parsed.action == "export"
    assert parsed.window.seconds == 172800


def test_parse_command_rejects_wrong_bot() -> None:
    with pytest.raises(ValueError, match="Unexpected bot mention"):
        parse_command("@otherbot summarize 1h", "sumbot")
