"""OpenCode output parser — extracts text from JSON/plain-text output."""

from __future__ import annotations

import json

from app.opencode.errors import OpenCodeOutputParseError


class OpenCodeResultParser:
    """Parse OpenCode JSON output into usable text."""

    def parse(self, raw_output: str) -> str:
        """Parse OpenCode JSON output and extract the text content.

        The exact JSON structure depends on OpenCode's --format json output.
        Handle multiple possible formats gracefully.
        Raises OpenCodeOutputParseError if output cannot be parsed.
        """
        try:
            data = json.loads(raw_output)
        except json.JSONDecodeError:
            # Maybe the output is plain text (not JSON wrapped)
            if raw_output.strip():
                return raw_output.strip()
            raise OpenCodeOutputParseError(
                "OpenCode output is not valid JSON and not plain text",
                raw_output=raw_output,
            ) from None

        # Try to extract text from common JSON structures
        for key in ["text", "content", "output", "message", "result", "response"]:
            if key in data and isinstance(data[key], str):
                return data[key].strip()

        # If it's a list, try first item
        if isinstance(data, list) and data:
            first = data[0]
            if isinstance(first, str):
                return first.strip()
            for key in ["text", "content", "output", "message"]:
                if key in first and isinstance(first[key], str):
                    return first[key].strip()

        # Last resort: return the whole thing as string
        return json.dumps(data, ensure_ascii=False)
