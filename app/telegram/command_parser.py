"""Deterministic command parser for Telegram bot commands."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from app.time_window import TimeWindowSpec


class CommandVerb(str, Enum):  # noqa: UP042
    SUMMARIZE = "summarize"
    EXPORT = "export"


@dataclass
class TimeRange:
    range_type: str  # "today", "hours", "days", "minutes"
    value: int  # 0 for today, N for others


@dataclass
class ParsedCommand:
    verb: CommandVerb
    time_range: TimeRange | None
    original_text: str

    # Backward compatibility properties
    @property
    def action(self) -> str:
        """Alias for verb.value (backward compat)."""
        return self.verb.value

    @property
    def window(self) -> TimeWindowSpec:
        """Map TimeRange back to TimeWindowSpec (backward compat)."""
        if self.time_range.range_type == "today":
            return TimeWindowSpec(raw="today", kind="today", seconds=None)
        seconds_map = {
            "minutes": 60,
            "hours": 3600,
            "days": 86400,
        }
        raw_map = {"minutes": "m", "hours": "h", "days": "d"}
        seconds = self.time_range.value * seconds_map[self.time_range.range_type]
        return TimeWindowSpec(
            raw=f"{self.time_range.value}{raw_map[self.time_range.range_type]}",
            kind="relative",
            seconds=seconds,
        )


class ParseError(Exception):
    """Raised when a command has invalid syntax."""

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


_VERB_VALUES = {v.value for v in CommandVerb}

_RANGE_PATTERN = re.compile(
    r"^(today|(\d+)\s*(h|hour|hours|hr|hrs|d|day|days|m|min|mins|minute|minutes))$",
    re.IGNORECASE,
)


def _parse_range(text: str) -> TimeRange:
    """Parse a time range string into a TimeRange."""
    text = text.strip().lower()
    m = _RANGE_PATTERN.match(text)
    if not m:
        raise ParseError(f"Invalid time range: {text}")
    if m.group(1) == "today":
        return TimeRange(range_type="today", value=0)
    value = int(m.group(2))
    unit = m.group(3)
    if unit in ("h", "hour", "hours", "hr", "hrs"):
        return TimeRange(range_type="hours", value=value)
    if unit in ("d", "day", "days"):
        return TimeRange(range_type="days", value=value)
    if unit in ("m", "min", "mins", "minute", "minutes"):
        return TimeRange(range_type="minutes", value=value)
    raise ParseError(f"Invalid time range unit: {unit}")


def _parse_verb(text: str) -> CommandVerb:
    """Parse a verb string into a CommandVerb."""
    text = text.strip().lower()
    if text not in _VERB_VALUES:
        raise ParseError(f"Unknown command: {text}")
    return CommandVerb(text)


def parse_command(text: str, bot_username: str) -> ParsedCommand | None:
    """Parse a bot command from text.

    Returns None if the text doesn't mention the bot and isn't a slash command.
    Raises ParseError on invalid syntax.
    """
    if not text:
        return None

    # Check slash command first so `/verb@bot range` is not misread as
    # a mention-style command with only the trailing range text.
    slash_match = re.match(r"^/\s*([^\s@]+)(?:@([A-Za-z0-9_]+))?\s+(.+)$", text.strip())
    if slash_match:
        verb_str = slash_match.group(1)
        command_bot_username = slash_match.group(2)
        range_str = slash_match.group(3).strip()
        if command_bot_username and command_bot_username.lower() != bot_username.lower():
            return None
        # Reject extra text after the range
        parts = range_str.split()
        if len(parts) > 2:
            raise ParseError(build_help_text(bot_username))
        verb = _parse_verb(verb_str)
        time_range = _parse_range(range_str)
        return ParsedCommand(verb=verb, time_range=time_range, original_text=text)

    # Check for bot mention anywhere in text (case-insensitive)
    mention_pattern = re.compile(rf"@{re.escape(bot_username)}\b", re.IGNORECASE)
    mention_match = mention_pattern.search(text)

    if mention_match:
        # Get the text after the mention
        after_mention = text[mention_match.end() :].strip()
    else:
        return None

    # Parse after mention: verb [range]
    after = after_mention.strip()
    parts = after.split()
    if len(parts) == 0:
        raise ParseError(build_help_text(bot_username))
    if len(parts) > 3:
        raise ParseError(build_help_text(bot_username))

    verb_str = parts[0]
    verb = _parse_verb(verb_str)

    if len(parts) == 1:
        # Bare command with no time range
        return ParsedCommand(verb=verb, time_range=None, original_text=text)

    range_str = " ".join(parts[1:])
    time_range = _parse_range(range_str)

    return ParsedCommand(verb=verb, time_range=time_range, original_text=text)


def build_help_text(bot_username: str) -> str:
    """Return the full usage help message."""
    return (
        "\u26a0\ufe0f Invalid command.\n\n"
        f"Usage: @{bot_username} summarize|export today|<N>h|<N>d|<N>m\n\n"
        "Examples:\n"
        f"  @{bot_username} summarize today\n"
        f"  @{bot_username} export 2h\n"
        f"  @{bot_username} summarize 3 days"
    )
