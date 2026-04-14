"""OpenCode output parser — extracts text from JSON/plain-text output."""

from __future__ import annotations

import json
from typing import Any

from app.opencode.errors import OpenCodeOutputParseError


class OpenCodeResultParser:
    """Parse OpenCode JSON output into usable text."""

    def parse(self, raw_output: str) -> str:
        """Parse OpenCode JSON output and extract the text content.

        The exact JSON structure depends on OpenCode's --format json output.
        Handle multiple possible formats gracefully.
        Raises OpenCodeOutputParseError if output cannot be parsed.
        """
        stripped = raw_output.strip()
        if not stripped:
            raise OpenCodeOutputParseError(
                "OpenCode output is not valid JSON and not plain text",
                raw_output=raw_output,
            )

        try:
            data = json.loads(stripped)
        except json.JSONDecodeError:
            event_text = self._parse_json_event_stream(stripped)
            if event_text is not None:
                return event_text
            # Maybe the output is plain text (not JSON wrapped)
            return stripped

        extracted = self._extract_text(data)
        if extracted is not None:
            return extracted

        # Last resort: return the whole thing as string
        return json.dumps(data, ensure_ascii=False)

    def _parse_json_event_stream(self, raw_output: str) -> str | None:
        """Parse newline-delimited JSON events and join all text parts."""
        events: list[dict[str, Any]] = []
        for line in raw_output.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError:
                return None
            if isinstance(parsed, dict):
                events.append(parsed)

        if not events:
            return None

        text_parts: list[str] = []
        for event in events:
            event_type = event.get("type")
            part = event.get("part")
            if event_type == "text" and isinstance(part, dict):
                text = part.get("text")
                if isinstance(text, str) and text.strip():
                    text_parts.append(text.strip())

        if text_parts:
            return "\n".join(text_parts)
        return json.dumps(events, ensure_ascii=False)

    def _extract_text(self, data: Any) -> str | None:
        """Extract text from supported JSON object/list structures."""
        if isinstance(data, dict):
            # Try to extract text from common JSON structures
            part = data.get("part")
            if data.get("type") == "text" and isinstance(part, dict):
                text = part.get("text")
                if isinstance(text, str):
                    return text.strip()

            content = data.get("content")
            if isinstance(content, list):
                text_parts = [
                    item.get("text", "").strip()
                    for item in content
                    if isinstance(item, dict)
                    and item.get("type") in {"output_text", "text"}
                    and isinstance(item.get("text"), str)
                    and item.get("text").strip()
                ]
                if text_parts:
                    return "\n".join(text_parts)

        for key in ["text", "content", "output", "message", "result", "response"]:
            if key in data and isinstance(data[key], str):
                return data[key].strip()

        # If it's a list, try first item
        if isinstance(data, list) and data:
            first = data[0]
            extracted = self._extract_text(first)
            if extracted:
                return extracted
            if isinstance(first, str):
                return first.strip()

        return None
