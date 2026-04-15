"""Tests for the reply sender."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.telegram.reply_sender import ReplySender, format_timestamp


def _make_mock_bot():
    """Create a mock Telegram bot."""
    bot = MagicMock()
    bot.send_message = AsyncMock()
    bot.send_document = AsyncMock()
    bot.send_chat_action = AsyncMock()
    bot.set_message_reaction = AsyncMock(return_value=True)
    return bot


class TestFormatTimestamp:
    def test_formats_utc_datetime(self) -> None:
        dt = datetime(2026, 4, 14, 8, 0, tzinfo=UTC)
        result = format_timestamp(dt)
        assert result == "2026-04-14 08:00 +0000"

    def test_formats_with_timezone(self) -> None:
        from zoneinfo import ZoneInfo

        dt = datetime(2026, 4, 14, 15, 30, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
        result = format_timestamp(dt)
        assert "2026-04-14 15:30" in result
        assert "+0700" in result

    def test_formats_midnight(self) -> None:
        dt = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)
        result = format_timestamp(dt)
        assert "2026-01-01 00:00" in result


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
    async def test_acknowledge_message(self) -> None:
        await self.sender.acknowledge_message(chat_id=-1001, message_id=42)
        self.bot.set_message_reaction.assert_awaited_once_with(
            chat_id=-1001,
            message_id=42,
            reaction="👍",
        )

    @pytest.mark.asyncio
    async def test_start_typing_indicator_sends_initial_action(self) -> None:
        indicator = await self.sender.start_typing_indicator(
            chat_id=-1001,
            message_thread_id=77,
        )
        await indicator.stop()

        self.bot.send_chat_action.assert_awaited_with(
            chat_id=-1001,
            action="typing",
            message_thread_id=77,
        )

    @pytest.mark.asyncio
    async def test_send_export_reply(self, tmp_path) -> None:
        """Test sending an export reply with file attachment."""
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
        assert "Your export is ready" in text
        # Verify formatted timestamps are present (not ISO format)
        assert "2026-04-14" in text

    @pytest.mark.asyncio
    async def test_send_summary_reply(self, tmp_path) -> None:
        """Test sending a summary reply with file attachment."""
        artifact_path = tmp_path / "test-summary.md"
        artifact_path.write_text("summary content", encoding="utf-8")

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
        assert self.bot.send_message.await_count == 0
        assert self.bot.send_document.await_count == 1

        # Verify caption content
        call_args = self.bot.send_document.call_args
        text = call_args.kwargs["caption"]
        assert "backend-bugs" in text
        assert "250" in text
        assert "2 chunk" in text
        assert "Your summary is ready" in text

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
        assert "couldn't complete" in text
        assert "OpenCode not available" in text

    @pytest.mark.asyncio
    async def test_send_already_running_reply(self) -> None:
        """Test sending an already-running reply."""
        self.bot.send_message.return_value = MagicMock(message_id=400)

        msg_id = await self.sender.send_already_running_reply(
            chat_id=-1001,
            reply_to_message_id=42,
        )
        assert msg_id == 400

        call_args = self.bot.send_message.call_args
        text = call_args.kwargs["text"]
        assert "already working" in text.lower()
        assert "moment" in text.lower()

    @pytest.mark.asyncio
    async def test_send_invalid_command_reply(self) -> None:
        """Test sending an invalid command help reply."""
        self.bot.send_message.return_value = MagicMock(message_id=500)

        msg_id = await self.sender.send_invalid_command_reply(
            chat_id=-1001,
            reply_to_message_id=42,
            bot_username="sumbot",
        )
        assert msg_id == 500

        call_args = self.bot.send_message.call_args
        text = call_args.kwargs["text"]
        assert "couldn't understand" in text
        assert "@sumbot" in text
        assert "summarize" in text
        assert "export" in text
        assert "today" in text
        assert "2h" in text
        assert "3 days" in text

    @pytest.mark.asyncio
    async def test_export_reply_uses_formatted_timestamps(self, tmp_path) -> None:
        """Test that export reply uses formatted timestamps, not full ISO."""
        artifact_path = tmp_path / "test-export.md"
        artifact_path.write_text("test", encoding="utf-8")

        self.bot.send_message.return_value = MagicMock(message_id=100)
        self.bot.send_document.return_value = MagicMock(message_id=101)

        range_start = datetime(2026, 4, 14, 8, 0, tzinfo=UTC)
        range_end = datetime(2026, 4, 14, 10, 30, tzinfo=UTC)

        await self.sender.send_export_reply(
            chat_id=-1001,
            reply_to_message_id=42,
            artifact_path=str(artifact_path),
            topic_slug="test",
            message_count=10,
            range_start=range_start,
            range_end=range_end,
        )

        call_args = self.bot.send_message.call_args
        text = call_args.kwargs["text"]
        # Should have human-readable format, not ISO "T" separator
        assert "2026-04-14 08:00" in text
        assert "2026-04-14 10:30" in text
        assert "Your export is ready" in text
        # Should NOT have ISO format with "T"
        assert "T" not in text

    @pytest.mark.asyncio
    async def test_send_attachment_summary_reply_sends_document(self, tmp_path) -> None:
        """Test that send_attachment_summary_reply calls bot.send_document with correct args."""
        artifact_path = tmp_path / "test-attachment.md"
        artifact_path.write_text("attachment content", encoding="utf-8")

        self.bot.send_document.return_value = MagicMock(message_id=600)

        msg_id = await self.sender.send_attachment_summary_reply(
            chat_id=-1001,
            reply_to_message_id=42,
            artifact_path=str(artifact_path),
            filename="report.txt",
            mime_type="text/plain",
        )
        assert msg_id == 600
        assert self.bot.send_document.await_count == 1

        call_args = self.bot.send_document.call_args
        assert call_args.kwargs["chat_id"] == -1001
        assert call_args.kwargs["reply_to_message_id"] == 42
        assert "caption" in call_args.kwargs

    @pytest.mark.asyncio
    async def test_send_attachment_summary_reply_includes_filename_in_caption(
        self, tmp_path
    ) -> None:
        """Test that the caption includes the filename when provided."""
        artifact_path = tmp_path / "test-attachment.md"
        artifact_path.write_text("attachment content", encoding="utf-8")

        self.bot.send_document.return_value = MagicMock(message_id=601)

        await self.sender.send_attachment_summary_reply(
            chat_id=-1001,
            reply_to_message_id=42,
            artifact_path=str(artifact_path),
            filename="my_report.txt",
            mime_type="text/plain",
        )

        call_args = self.bot.send_document.call_args
        caption = call_args.kwargs["caption"]
        assert "my_report.txt" in caption

    @pytest.mark.asyncio
    async def test_send_attachment_unsupported_reply_formats_correctly(self) -> None:
        """Test that the unsupported attachment reply lists all supported types."""
        self.bot.send_message.return_value = MagicMock(message_id=700)

        msg_id = await self.sender.send_attachment_unsupported_reply(
            chat_id=-1001,
            reply_to_message_id=42,
            filename="video.mp4",
        )
        assert msg_id == 700

        call_args = self.bot.send_message.call_args
        text = call_args.kwargs["text"]
        assert "can't summarize" in text
        assert "Images" in text or "photos" in text or "screenshots" in text
        assert "Text files" in text
        assert ".txt" in text or ".md" in text
        assert "PDF" in text
