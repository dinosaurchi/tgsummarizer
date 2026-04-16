"""Tests for the transcript renderer."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

from app.export.transcript_renderer import TranscriptLine, TranscriptRenderer, render_markdown


class TestLegacyRenderMarkdown:
    def test_render_markdown(self) -> None:
        output = render_markdown(
            title="Export",
            lines=[
                TranscriptLine(
                    timestamp=datetime(2026, 4, 14, 12, 0, tzinfo=UTC),
                    display_name="Alice",
                    text_content="Hello",
                )
            ],
        )
        assert "# Export" in output
        assert "**Alice**: Hello" in output

    def test_render_empty_lines(self) -> None:
        output = render_markdown(title="Empty", lines=[])
        assert "# Empty" in output


class TestTranscriptRenderer:
    def setup_method(self) -> None:
        self.renderer = TranscriptRenderer()

    def test_render_text_only_messages(self) -> None:
        messages = [
            {
                "telegram_created_at": datetime(2026, 4, 14, 8, 1, 4, tzinfo=UTC),
                "from_display_name": "Alice",
                "from_username": "alice",
                "text_content": "We should redeploy after fixing auth.",
                "has_media": False,
                "media_kind": None,
                "media_filename": None,
            },
        ]
        output = self.renderer.render(
            messages=messages,
            chat_id=-100123,
            topic="backend-bugs",
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 10, 35, tzinfo=UTC),
        )
        assert "# Telegram Transcript Export" in output
        assert "- Chat ID: -100123" in output
        assert "- Topic: backend-bugs" in output
        assert "- Message count: 1" in output
        assert "Alice (@alice)" in output
        assert "We should redeploy after fixing auth." in output

    def test_render_messages_with_media(self) -> None:
        messages = [
            {
                "telegram_created_at": datetime(2026, 4, 14, 8, 5, 33, tzinfo=UTC),
                "from_display_name": "Carol",
                "from_username": "carol",
                "text_content": None,
                "has_media": True,
                "media_kind": "document",
                "media_filename": "error-log.txt",
            },
        ]
        output = self.renderer.render(
            messages=messages,
            chat_id=-100123,
            topic="backend-bugs",
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 10, 35, tzinfo=UTC),
        )
        assert "[document: error-log.txt]" in output
        assert "Carol (@carol)" in output

    def test_render_text_and_media(self) -> None:
        messages = [
            {
                "telegram_created_at": datetime(2026, 4, 14, 8, 3, 0, tzinfo=UTC),
                "from_display_name": "Bob",
                "from_username": "bob",
                "text_content": "Check this file:",
                "has_media": True,
                "media_kind": "document",
                "media_filename": "report.pdf",
            },
        ]
        output = self.renderer.render(
            messages=messages,
            chat_id=-100123,
            topic=None,
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 10, 35, tzinfo=UTC),
        )
        assert "Check this file:" in output
        assert "[document: report.pdf]" in output

    def test_empty_message_list(self) -> None:
        output = self.renderer.render(
            messages=[],
            chat_id=-100123,
            topic="general",
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 10, 35, tzinfo=UTC),
        )
        assert "- Message count: 0" in output
        assert "# Telegram Transcript Export" in output

    def test_header_format(self) -> None:
        messages = []
        output = self.renderer.render(
            messages=messages,
            chat_id=-100123,
            topic="test-topic",
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
        )
        assert "- Chat ID: -100123" in output
        assert "- Topic: test-topic" in output
        assert "- Range: 2026-04-14T00:00:00+00:00 → 2026-04-14T23:59:00+00:00" in output

    def test_timestamp_format(self) -> None:
        messages = [
            {
                "telegram_created_at": datetime(2026, 4, 14, 8, 1, 4, tzinfo=UTC),
                "from_display_name": "Alice",
                "from_username": "alice",
                "text_content": "Hello",
                "has_media": False,
                "media_kind": None,
                "media_filename": None,
            },
        ]
        output = self.renderer.render(
            messages=messages,
            chat_id=-100123,
            topic=None,
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
        )
        assert "[2026-04-14 08:01:04 +0000]" in output

    def test_no_username(self) -> None:
        messages = [
            {
                "telegram_created_at": datetime(2026, 4, 14, 8, 0, 0, tzinfo=UTC),
                "from_display_name": "Unknown User",
                "from_username": None,
                "text_content": "Hello",
                "has_media": False,
                "media_kind": None,
                "media_filename": None,
            },
        ]
        output = self.renderer.render(
            messages=messages,
            chat_id=-100123,
            topic=None,
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
        )
        assert "Unknown User:" in output
        assert "(@alice)" not in output

    def test_multiple_messages(self) -> None:
        messages = [
            {
                "telegram_created_at": datetime(2026, 4, 14, 8, 1, 4, tzinfo=UTC),
                "from_display_name": "Alice",
                "from_username": "alice",
                "text_content": "First",
                "has_media": False,
                "media_kind": None,
                "media_filename": None,
            },
            {
                "telegram_created_at": datetime(2026, 4, 14, 8, 2, 11, tzinfo=UTC),
                "from_display_name": "Bob",
                "from_username": "bob",
                "text_content": "Second",
                "has_media": False,
                "media_kind": None,
                "media_filename": None,
            },
        ]
        output = self.renderer.render(
            messages=messages,
            chat_id=-100123,
            topic=None,
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
        )
        assert "- Message count: 2" in output
        assert "First" in output
        assert "Second" in output


class TestFetchUrlContents:
    """Unit tests for URL content fetching — httpx calls are mocked."""

    def setup_method(self) -> None:
        self.renderer = TranscriptRenderer()

    @pytest.mark.asyncio
    async def test_fetches_html_content_for_regular_url(self) -> None:
        """_fetch_html_content result is returned keyed by URL."""
        with patch.object(
            self.renderer,
            "_fetch_html_content",
            new=AsyncMock(return_value="Article about machine learning best practices."),
        ):
            messages = [{"text_content": "Check this: https://blog.example.com/ml"}]
            result = await self.renderer.fetch_url_contents(messages)

        assert "https://blog.example.com/ml" in result
        assert "machine learning best practices" in result["https://blog.example.com/ml"]

    @pytest.mark.asyncio
    async def test_url_content_inlined_in_rendered_transcript(self) -> None:
        """Fetched URL content appears inline in the rendered transcript."""
        url = "https://docs.example.com/guide"
        fetched_text = "Comprehensive guide to building scalable systems."

        with patch.object(
            self.renderer,
            "_fetch_html_content",
            new=AsyncMock(return_value=fetched_text),
        ):
            messages = [{"text_content": f"Read the guide: {url}"}]
            url_contents = await self.renderer.fetch_url_contents(messages)

        full_messages = [
            {
                "telegram_created_at": datetime(2026, 4, 14, 8, 0, 0, tzinfo=UTC),
                "from_display_name": "Alice",
                "from_username": "alice",
                "text_content": f"Read the guide: {url}",
                "has_media": False,
                "media_kind": None,
                "media_filename": None,
            }
        ]
        transcript = self.renderer.render(
            messages=full_messages,
            chat_id=-100123,
            topic="test",
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
            url_contents=url_contents,
        )

        assert f"[URL content from {url}]" in transcript
        assert fetched_text in transcript

    @pytest.mark.asyncio
    async def test_skips_telegram_urls(self) -> None:
        """t.me and telegram.me links are never fetched."""
        messages = [{"text_content": "See https://t.me/somechannel/123"}]
        result = await self.renderer.fetch_url_contents(messages)
        assert result == {}

    @pytest.mark.asyncio
    async def test_no_urls_returns_empty(self) -> None:
        messages = [{"text_content": "No links here, just plain text."}]
        result = await self.renderer.fetch_url_contents(messages)
        assert result == {}

    @pytest.mark.asyncio
    async def test_failed_fetch_is_silently_skipped(self) -> None:
        """URLs that fail to fetch are omitted from the result without raising."""
        with patch.object(
            self.renderer,
            "_fetch_html_content",
            new=AsyncMock(side_effect=Exception("connection error")),
        ):
            messages = [{"text_content": "See https://unreachable.example.com/page"}]
            result = await self.renderer.fetch_url_contents(messages)

        assert result == {}
