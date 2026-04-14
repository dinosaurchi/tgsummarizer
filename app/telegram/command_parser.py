from __future__ import annotations

import re
from dataclasses import dataclass

from app.time_window import TimeWindowSpec, parse_time_window

_COMMAND_RE = re.compile(
    r"^\s*@(?P<mention>[A-Za-z0-9_]+)\s+(?P<action>summarize|export)\s+(?P<window>.+?)\s*$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ParsedCommand:
    mention: str
    action: str
    window: TimeWindowSpec
    original_text: str


def parse_command(text: str, expected_bot_username: str) -> ParsedCommand:
    match = _COMMAND_RE.match(text)
    if not match:
        raise ValueError("Command must match '@<bot> summarize|export <window>'")
    mention = match.group("mention")
    if mention.lower() != expected_bot_username.lstrip("@").lower():
        raise ValueError(f"Unexpected bot mention: @{mention}")
    action = match.group("action").lower()
    window = parse_time_window(match.group("window"))
    return ParsedCommand(mention=mention, action=action, window=window, original_text=text)
