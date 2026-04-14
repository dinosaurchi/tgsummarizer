"""Tests for the OpenCode result parser."""

from __future__ import annotations

import json

import pytest

from app.opencode.errors import OpenCodeOutputParseError
from app.opencode.result_parser import OpenCodeResultParser


class TestOpenCodeResultParser:
    def setup_method(self) -> None:
        self.parser = OpenCodeResultParser()

    def test_parse_json_text_key(self) -> None:
        """Test parsing JSON with 'text' key."""
        data = json.dumps({"text": "Hello world"})
        result = self.parser.parse(data)
        assert result == "Hello world"

    def test_parse_json_content_key(self) -> None:
        """Test parsing JSON with 'content' key."""
        data = json.dumps({"content": "Some content"})
        result = self.parser.parse(data)
        assert result == "Some content"

    def test_parse_json_output_key(self) -> None:
        """Test parsing JSON with 'output' key."""
        data = json.dumps({"output": "Some output"})
        result = self.parser.parse(data)
        assert result == "Some output"

    def test_parse_json_message_key(self) -> None:
        """Test parsing JSON with 'message' key."""
        data = json.dumps({"message": "A message"})
        result = self.parser.parse(data)
        assert result == "A message"

    def test_parse_json_result_key(self) -> None:
        """Test parsing JSON with 'result' key."""
        data = json.dumps({"result": "The result"})
        result = self.parser.parse(data)
        assert result == "The result"

    def test_parse_json_response_key(self) -> None:
        """Test parsing JSON with 'response' key."""
        data = json.dumps({"response": "The response"})
        result = self.parser.parse(data)
        assert result == "The response"

    def test_parse_json_list_string_items(self) -> None:
        """Test parsing JSON list with string items."""
        data = json.dumps(["first item", "second item"])
        result = self.parser.parse(data)
        assert result == "first item"

    def test_parse_json_list_dict_items(self) -> None:
        """Test parsing JSON list with dict items having 'text' key."""
        data = json.dumps([{"text": "chunk one"}, {"text": "chunk two"}])
        result = self.parser.parse(data)
        assert result == "chunk one"

    def test_parse_plain_text(self) -> None:
        """Test parsing non-JSON plain text."""
        result = self.parser.parse("This is plain text output")
        assert result == "This is plain text output"

    def test_parse_json_event_stream(self) -> None:
        """Test parsing newline-delimited OpenCode JSON text events."""
        raw = "\n".join(
            [
                json.dumps({"type": "step_start", "part": {"type": "step-start"}}),
                json.dumps(
                    {
                        "type": "text",
                        "part": {
                            "type": "text",
                            "text": "## Summary\nHello from OpenCode",
                        },
                    }
                ),
                json.dumps({"type": "step_finish", "part": {"type": "step-finish"}}),
            ]
        )
        result = self.parser.parse(raw)
        assert result == "## Summary\nHello from OpenCode"

    def test_parse_multiple_json_text_events(self) -> None:
        """Test parsing multiple JSON text events joins them in order."""
        raw = "\n".join(
            [
                json.dumps({"type": "text", "part": {"type": "text", "text": "first"}}),
                json.dumps({"type": "text", "part": {"type": "text", "text": "second"}}),
            ]
        )
        result = self.parser.parse(raw)
        assert result == "first\nsecond"

    def test_parse_single_json_event_object(self) -> None:
        """Test parsing a single OpenCode text event object."""
        data = json.dumps({"type": "text", "part": {"type": "text", "text": "hello"}})
        result = self.parser.parse(data)
        assert result == "hello"

    def test_parse_plain_text_with_whitespace(self) -> None:
        """Test parsing plain text with surrounding whitespace."""
        result = self.parser.parse("  \n  Some text  \n  ")
        assert result == "Some text"

    def test_parse_empty_output_raises(self) -> None:
        """Test parsing empty output raises OpenCodeOutputParseError."""
        with pytest.raises(OpenCodeOutputParseError, match="not valid JSON"):
            self.parser.parse("")

    def test_parse_whitespace_only_raises(self) -> None:
        """Test parsing whitespace-only output raises OpenCodeOutputParseError."""
        with pytest.raises(OpenCodeOutputParseError):
            self.parser.parse("   \n\t  ")

    def test_parse_malformed_json_with_content(self) -> None:
        """Test malformed JSON with non-empty content returns plain text."""
        result = self.parser.parse("{not valid json but has content}")
        assert result == "{not valid json but has content}"

    def test_parse_json_unknown_keys(self) -> None:
        """Test JSON with unknown keys returns stringified JSON."""
        data = json.dumps({"foo": "bar", "baz": 42})
        result = self.parser.parse(data)
        assert "foo" in result
        assert "bar" in result

    def test_parse_json_strips_whitespace(self) -> None:
        """Test that parsed values are stripped."""
        data = json.dumps({"text": "  hello  "})
        result = self.parser.parse(data)
        assert result == "hello"

    def test_parse_error_has_raw_output(self) -> None:
        """Test that parse error stores raw output."""
        with pytest.raises(OpenCodeOutputParseError) as exc_info:
            self.parser.parse("")
        assert exc_info.value.raw_output == ""
