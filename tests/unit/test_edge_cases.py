"""Edge case tests for the Telegram Topic Summary Bot."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.ingestion.normalizer import normalize_message
from app.summary.chunk_planner import ChunkPlanner
from app.telegram.command_parser import ParseError, parse_command
from app.telegram.scope_resolver import resolve_scope, slugify_topic

# ── Normalizer Edge Cases ───────────────────────────────────────────────


class TestNormalizerEdgeCases:
    def test_message_with_no_text_and_no_media(self) -> None:
        """Message with no text and no media should still normalize."""
        update = {
            "update_id": 1,
            "message": {
                "message_id": 1,
                "chat": {"id": -1001, "title": "Test"},
                "from": {"id": 999, "first_name": "Alice"},
                "date": 1744636800,
                # No text, no caption, no media
            },
        }
        result = normalize_message(update)
        assert result["text_content"] is None
        assert result["has_media"] is False
        assert result["media_kind"] is None
        assert result["from_display_name"] == "Alice"

    def test_message_with_very_long_text(self) -> None:
        """Message with very long text should normalize without truncation."""
        long_text = "Hello " * 5000  # ~30,000 chars
        update = {
            "update_id": 1,
            "message": {
                "message_id": 1,
                "chat": {"id": -1001},
                "from": {"id": 999, "first_name": "Alice"},
                "date": 1744636800,
                "text": long_text,
            },
        }
        result = normalize_message(update)
        assert result["text_content"] == long_text

    def test_message_with_special_characters_in_text(self) -> None:
        """Message with special characters (emoji, unicode) should normalize."""
        text = "Hello! \U0001f44b This is a test: <>&\"' escaped"
        update = {
            "update_id": 1,
            "message": {
                "message_id": 1,
                "chat": {"id": -1001},
                "from": {"id": 999, "first_name": "Alice"},
                "date": 1744636800,
                "text": text,
            },
        }
        result = normalize_message(update)
        assert result["text_content"] == text

    def test_message_with_empty_from_field(self) -> None:
        """Message with None 'from' field."""
        update = {
            "update_id": 1,
            "message": {
                "message_id": 1,
                "chat": {"id": -1001},
                "date": 1744636800,
                "text": "hello",
            },
        }
        result = normalize_message(update)
        assert result["from_display_name"] == "Unknown"
        assert result["from_user_id"] is None
        assert result["from_username"] is None


# ── Command Parser Edge Cases ───────────────────────────────────────────


class TestCommandParserEdgeCases:
    def test_bot_mention_in_middle_of_text(self) -> None:
        """Bot mention in the middle of a sentence — extra text raises ParseError."""
        with pytest.raises(ParseError):
            parse_command("Hey @sumbot export today please wait", "sumbot")

    def test_multiple_bot_mentions_in_one_message(self) -> None:
        """Multiple bot mentions — second mention is treated as extra text."""
        # "@sumbot @sumbot summarize today" → after first mention: "@sumbot summarize today"
        # which has 3 parts after split → raises ParseError (>2 parts after mention)
        with pytest.raises(ParseError):
            parse_command("@sumbot @sumbot summarize today", "sumbot")

    def test_bot_mention_with_trailing_whitespace(self) -> None:
        """Bot mention with trailing whitespace."""
        parsed = parse_command("@sumbot export today   ", "sumbot")
        assert parsed is not None
        assert parsed.verb.value == "export"

    def test_very_large_time_value(self) -> None:
        """Very large time value should still parse."""
        parsed = parse_command("@sumbot summarize 9999 days", "sumbot")
        assert parsed is not None
        assert parsed.time_range.range_type == "days"
        assert parsed.time_range.value == 9999

    def test_command_with_newlines(self) -> None:
        """Command with newlines should still work."""
        parsed = parse_command("@sumbot\nexport\ntoday", "sumbot")
        assert parsed is not None
        assert parsed.verb.value == "export"

    def test_case_insensitive_bot_username(self) -> None:
        """Bot username matching should be case-insensitive."""
        parsed = parse_command("@SUMBOT export today", "sumbot")
        assert parsed is not None
        assert parsed.verb.value == "export"


# ── Scope Resolver Edge Cases ───────────────────────────────────────────


class TestScopeResolverEdgeCases:
    def test_special_characters_in_topic_title(self) -> None:
        """Topic title with special characters should be slugified."""
        title = "Bug: Fix auth issue! (URGENT) #123"
        slug = slugify_topic(title)
        assert slug == "bug-fix-auth-issue-urgent-123"

    def test_empty_chat_title(self) -> None:
        """Empty chat title should still resolve scope."""
        update = {
            "message": {
                "message_id": 1,
                "chat": {"id": -1001},  # no title
                "date": 1744636800,
            }
        }
        scope = resolve_scope(update)
        assert scope.chat_id == -1001
        assert scope.topic_slug == "general"

    def test_topic_with_only_numbers(self) -> None:
        """Topic title with only numbers."""
        slug = slugify_topic("12345")
        assert slug == "12345"

    def test_topic_with_leading_trailing_hyphens(self) -> None:
        """Topic title that produces leading/trailing hyphens."""
        slug = slugify_topic("---hello---")
        assert slug == "hello"


# ── Chunk Planner Edge Cases ────────────────────────────────────────────


class TestChunkPlannerEdgeCases:
    def test_very_large_number_of_chunks(self) -> None:
        """Test with very small batch size creating many chunks."""
        planner = ChunkPlanner(default_batch_size=1)
        plan = planner.plan(500)
        assert len(plan.chunks) == 500
        for i, chunk in enumerate(plan.chunks):
            assert chunk.chunk_index == i
            assert chunk.message_count == 1

    def test_batch_size_of_one(self) -> None:
        """Batch size of 1 creates one chunk per message."""
        planner = ChunkPlanner(default_batch_size=1)
        plan = planner.plan(3)
        assert len(plan.chunks) == 3

    def test_batch_size_larger_than_count(self) -> None:
        """Batch size much larger than message count."""
        planner = ChunkPlanner(default_batch_size=10000)
        plan = planner.plan(5)
        assert len(plan.chunks) == 1
        assert plan.chunks[0].message_count == 5


# ── Timezone Edge Cases ────────────────────────────────────────────────


class TestTimezoneEdgeCases:
    def test_near_midnight_today_range(self) -> None:
        """Test that 'today' range works correctly near midnight."""
        from app.telegram.command_parser import TimeRange
        from app.telegram.range_resolver import resolve_time_range

        # Use UTC midnight boundary
        result = resolve_time_range(TimeRange(range_type="today", value=0), timezone_name="UTC")
        assert result.range_start.hour == 0
        assert result.range_start.minute == 0
        assert result.range_start.second == 0

    def test_different_timezones_today(self) -> None:
        """Test 'today' in different timezones."""
        from app.telegram.command_parser import TimeRange
        from app.telegram.range_resolver import resolve_time_range

        # Same moment, different timezone interpretations
        result_vn = resolve_time_range(
            TimeRange(range_type="today", value=0), timezone_name="Asia/Ho_Chi_Minh"
        )
        result_ny = resolve_time_range(
            TimeRange(range_type="today", value=0), timezone_name="America/New_York"
        )
        assert result_vn.timezone_name == "Asia/Ho_Chi_Minh"
        assert result_ny.timezone_name == "America/New_York"

    def test_utc_timezone(self) -> None:
        """Test UTC timezone resolves correctly."""
        from app.telegram.command_parser import TimeRange
        from app.telegram.range_resolver import resolve_time_range

        result = resolve_time_range(TimeRange(range_type="hours", value=1), timezone_name="UTC")
        diff = result.range_end - result.range_start
        from datetime import timedelta

        assert abs(diff - timedelta(hours=1)) < timedelta(seconds=1)


# ── Transcript Renderer Edge Cases ──────────────────────────────────────


class TestTranscriptRendererEdgeCases:
    def test_message_with_no_text_no_media_skipped(self) -> None:
        """Messages with no text and no media should be skipped in rendering."""
        from app.export.transcript_renderer import TranscriptRenderer

        renderer = TranscriptRenderer()
        messages = [
            {
                "telegram_created_at": datetime(2026, 4, 14, 8, 0, 0, tzinfo=UTC),
                "from_display_name": "Alice",
                "from_username": "alice",
                "text_content": None,
                "has_media": False,
                "media_kind": None,
                "media_filename": None,
            },
        ]
        output = renderer.render(
            messages=messages,
            chat_id=-1001,
            topic="test",
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
        )
        # Header should be there but no message line for the empty message
        assert "# Telegram Transcript Export" in output
        assert "Alice" not in output

    def test_message_with_very_long_username(self) -> None:
        """Message with very long display name."""
        from app.export.transcript_renderer import TranscriptRenderer

        renderer = TranscriptRenderer()
        long_name = "A" * 500
        messages = [
            {
                "telegram_created_at": datetime(2026, 4, 14, 8, 0, 0, tzinfo=UTC),
                "from_display_name": long_name,
                "from_username": None,
                "text_content": "Hello",
                "has_media": False,
                "media_kind": None,
                "media_filename": None,
            },
        ]
        output = renderer.render(
            messages=messages,
            chat_id=-1001,
            topic="test",
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
        )
        assert long_name in output


# ── File Namer Edge Cases ───────────────────────────────────────────────


class TestFileNamerEdgeCases:
    def test_slug_with_unicode(self) -> None:
        """Unicode in topic name should be stripped."""
        from app.export.file_namer import slugify_topic

        assert slugify_topic("café résumé") == "caf-r-sum"

    def test_empty_topic_uses_group(self) -> None:
        """Empty topic name defaults to 'group'."""
        from app.export.file_namer import slugify_topic

        assert slugify_topic("") == "group"

    def test_whitespace_only_topic(self) -> None:
        """Whitespace-only topic name defaults to 'group'."""
        from app.export.file_namer import slugify_topic

        assert slugify_topic("   ") == "group"


# ── Runtime State Edge Cases ───────────────────────────────────────────


class TestRuntimeStateEdgeCases:
    def test_mark_summary_failure_clears_on_success(self) -> None:
        """Marking summary success should clear the error."""
        from app.runtime_state import RuntimeState

        state = RuntimeState()
        state.mark_summary_failure("some error")
        assert state.last_opencode_error == "some error"

        state.mark_summary_success()
        assert state.last_opencode_error is None
        assert state.latest_summary_success_timestamp is not None

    def test_multiple_poll_marks(self) -> None:
        """Multiple mark_poll calls should update timestamp."""
        from app.runtime_state import RuntimeState

        state = RuntimeState()
        import time

        state.mark_poll(update_id=1)
        first = state.last_poll_timestamp
        assert first is not None
        time.sleep(0.01)
        state.mark_poll(update_id=2)
        assert state.last_update_id == 2
        assert state.last_poll_timestamp is not None
        assert state.last_poll_timestamp > first
