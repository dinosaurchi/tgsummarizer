"""Tests for the reply sender."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.telegram.reply_sender import ReplySender


def _make_mock_bot():
    """Create a mock Telegram bot."""
    bot = MagicMock()
    bot.send_message = AsyncMock()
    bot.send_document = AsyncMock()
    return bot


class TestReplySender:
    def setup_method(self) -> None:
        self.bot = _make_mock_bot()
        self.sender = ReplySender(self.bot)

    @pytest.mark.asyncio
    async def test_send_text_reply(self) -> None:
        self.bot.send_message.return_value = MagicMock(message_id=100)
        msg_id = await self.sender.send_text_reply(
            chat_id=-1001,
            reply_to_message_id=42,
            text="Hello",
        )
        assert msg_id == 100
        self.bot.send_message.assert_awaited_once_with(
            chat_id=-1001,
            text="Hello",
            reply_to_message_id=42,
        )

    @pytest.mark.asyncio
    async def test_send_export_reply(self, tmp_path) -> None:
        # Create a dummy file
        artifact_path = tmp_path / "test-export.md"
        artifact_path.write_text("test content", encoding="utf-8")

        self.bot.send_message.return_value = MagicMock(message_id=100)
        self.bot.send_document.return_value = MagicMock(message_id=101)

        range_start = datetime(2026, 4, 14, 0, 0, tzinfo=UTC)
        range_end = datetime(2026, 4, 14, 23, 59, tzinfo=UTC)

        msg_id = await self.sender.send_export_reply(
            chat_id=-1001,
            reply_to_message_id=42,
            artifact_path=str(artifact_path),
            topic_slug="backend-bugs",
            message_count=184,
            range_start=range_start,
            range_end=range_end,
        )
        assert msg_id == 101
        # Should have sent both a text message and a document
        assert self.bot.send_message.await_count == 1
        assert self.bot.send_document.await_count == 1

        # Verify the text contains the expected info
        call_args = self.bot.send_message.call_args
        text = call_args.kwargs["text"]
        assert "backend-bugs" in text
        assert "184" in text

    @pytest.mark.asyncio
    async def test_send_summary_reply(self, tmp_path) -> None:
        """Test sending a summary reply with file attachment."""
        artifact_path = tmp_path / "test-summary.md"
        artifact_path.write_text("summary content", encoding="utf-8")

        self.bot.send_message.return_value = MagicMock(message_id=200)
        self.bot.send_document.return_value = MagicMock(message_id=201)

        range_start = datetime(2026, 4, 14, 0, 0, tzinfo=UTC)
        range_end = datetime(2026, 4, 14, 23, 59, tzinfo=UTC)

        msg_id = await self.sender.send_summary_reply(
            chat_id=-1001,
            reply_to_message_id=42,
            artifact_path=str(artifact_path),
            topic_slug="backend-bugs",
            message_count=250,
            range_start=range_start,
            range_end=range_end,
            chunk_count=2,
        )
        assert msg_id == 201
        assert self.bot.send_message.await_count == 1
        assert self.bot.send_document.await_count == 1

        # Verify text content
        call_args = self.bot.send_message.call_args
        text = call_args.kwargs["text"]
        assert "backend-bugs" in text
        assert "250" in text
        assert "2 chunk" in text

    @pytest.mark.asyncio
    async def test_send_error_reply(self) -> None:
        """Test sending an error reply."""
        self.bot.send_message.return_value = MagicMock(message_id=300)

        msg_id = await self.sender.send_error_reply(
            chat_id=-1001,
            reply_to_message_id=42,
            error_message="OpenCode not available",
        )
        assert msg_id == 300

        call_args = self.bot.send_message.call_args
        text = call_args.kwargs["text"]
        assert "Error" in text
        assert "OpenCode not available" in text
