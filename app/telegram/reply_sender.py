"""Reply sender — sends message+file replies back to Telegram."""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

logger = logging.getLogger(__name__)
_THUMBS_UP_EMOJI = "\U0001f44d"
_TYPING_ACTION = "typing"
_TYPING_REFRESH_SECONDS = 4.0


def format_timestamp(dt: datetime) -> str:
    """Format a datetime as a human-readable timestamp.

    E.g. "2026-04-14 08:00 +07:00"
    """
    return dt.strftime("%Y-%m-%d %H:%M %z")


class ReplySender:
    """Sends replies (text, files) back to Telegram chats."""

    def __init__(self, bot) -> None:
        self.bot = bot

    async def acknowledge_message(self, chat_id: int, message_id: int) -> None:
        """Acknowledge receipt of a user's message with a thumbs-up reaction."""
        try:
            await self.bot.set_message_reaction(
                chat_id=chat_id,
                message_id=message_id,
                reaction=_THUMBS_UP_EMOJI,
            )
        except Exception:
            logger.exception(
                "Failed to set acknowledgement reaction: chat_id=%s message_id=%s",
                chat_id,
                message_id,
            )

    async def start_typing_indicator(
        self,
        chat_id: int,
        message_thread_id: int | None = None,
    ) -> _TypingIndicator:
        """Start a background typing indicator until the caller stops it."""
        indicator = _TypingIndicator(
            send_action=lambda: self.bot.send_chat_action(
                chat_id=chat_id,
                action=_TYPING_ACTION,
                message_thread_id=message_thread_id,
            ),
            chat_id=chat_id,
            message_thread_id=message_thread_id,
        )
        await indicator.start()
        return indicator

    async def send_text_reply(self, chat_id: int, reply_to_message_id: int, text: str) -> int:
        """Send a text reply. Returns the sent message ID."""
        msg = await self.bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_to_message_id=reply_to_message_id,
        )
        return msg.message_id

    async def send_export_reply(
        self,
        chat_id: int,
        reply_to_message_id: int,
        artifact_path: str,
        topic_slug: str,
        message_count: int,
        range_start: datetime,
        range_end: datetime,
    ) -> int:
        """Send export result: short text + markdown file attachment.

        Returns the sent file message ID.
        """
        text = (
            f"\U0001f4cb Your export is ready for {topic_slug}.\n"
            f"It includes {message_count} messages from {format_timestamp(range_start)} "
            f"to {format_timestamp(range_end)}."
        )
        await self.bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_to_message_id=reply_to_message_id,
        )
        with open(artifact_path, "rb") as f:
            doc = await self.bot.send_document(
                chat_id=chat_id,
                document=f,
                reply_to_message_id=reply_to_message_id,
            )
        return doc.message_id

    async def send_summary_reply(
        self,
        chat_id: int,
        reply_to_message_id: int,
        artifact_path: str,
        topic_slug: str,
        message_count: int,
        range_start: datetime,
        range_end: datetime,
        chunk_count: int,
    ) -> int:
        """Send summary result as a single document reply with caption.

        Returns the sent message ID.
        """
        text = (
            f"\U0001f4dd Your summary is ready for {topic_slug}.\n"
            f"It covers {message_count} messages from {format_timestamp(range_start)} "
            f"to {format_timestamp(range_end)}.\n"
            f"Processed in {chunk_count} chunk(s)."
        )
        with open(artifact_path, "rb") as f:
            doc = await self.bot.send_document(
                chat_id=chat_id,
                document=f,
                caption=text,
                reply_to_message_id=reply_to_message_id,
            )
        return doc.message_id

    async def send_attachment_summary_reply(
        self,
        chat_id: int,
        reply_to_message_id: int,
        artifact_path: str,
        filename: str | None,
        mime_type: str | None,
    ) -> int:
        """Send attachment summary result as a document reply with caption.

        Returns the sent message ID.
        """
        caption = "\U0001f4dd Attachment summary"
        if filename:
            caption += f": {filename}"
        if mime_type:
            caption += f" ({mime_type})"

        with open(artifact_path, "rb") as f:
            doc = await self.bot.send_document(
                chat_id=chat_id,
                document=f,
                caption=caption,
                reply_to_message_id=reply_to_message_id,
            )
        return doc.message_id

    async def send_text_message_summary_reply(
        self,
        chat_id: int,
        reply_to_message_id: int,
        artifact_path: str,
    ) -> int:
        """Send text message summary result as document."""
        text = "\U0001f4dd Here's the summary of the message.\n(Powered by OpenCode)"
        with open(artifact_path, "rb") as f:
            doc = await self.bot.send_document(
                chat_id=chat_id,
                document=f,
                caption=text,
                reply_to_message_id=reply_to_message_id,
            )
        return doc.message_id

    async def send_attachment_unsupported_reply(
        self,
        chat_id: int,
        reply_to_message_id: int,
        filename: str | None,
    ) -> int:
        """Send an 'unsupported attachment type' reply."""
        text = (
            "\u274c Sorry, I can't summarize this type of attachment.\n\n"
            "Supported types:\n"
            "  \u2022 Images (photos, screenshots)\n"
            "  \u2022 Text files (.txt, .md, .csv, .json, .log)\n"
            "  \u2022 PDF documents\n\n"
            "If you believe this is an error, please try with a supported file type."
            + (f"\n\nFilename: `{filename}`" if filename else "")
        )
        msg = await self.bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_to_message_id=reply_to_message_id,
        )
        return msg.message_id

    async def send_error_reply(
        self, chat_id: int, reply_to_message_id: int, error_message: str
    ) -> int:
        """Send an error message reply. Returns the sent message ID."""
        text = f"\u274c Sorry, I couldn't complete that request.\n{error_message}"
        msg = await self.bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_to_message_id=reply_to_message_id,
        )
        return msg.message_id

    async def send_already_running_reply(self, chat_id: int, reply_to_message_id: int) -> int:
        """Send a 'summary already running' reply. Returns the sent message ID."""
        text = (
            "\u23f3 I'm already working on a summary for this topic. "
            "Please give me a moment to finish it."
        )
        msg = await self.bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_to_message_id=reply_to_message_id,
        )
        return msg.message_id

    async def send_missing_time_range_reply(
        self, chat_id: int, reply_to_message_id: int, bot_username: str
    ) -> int:
        """Send a reply asking for a time range. Returns the sent message ID."""
        text = (
            "\u23f0 Please include a time range.\n\n"
            f"Usage: @{bot_username} summarize today|<N>h|<N>d|<N>m\n\n"
            "Examples:\n"
            f"  @{bot_username} summarize 1h\n"
            f"  @{bot_username} summarize today\n"
            f"  @{bot_username} summarize 3 days"
        )
        msg = await self.bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_to_message_id=reply_to_message_id,
        )
        return msg.message_id

    async def send_invalid_command_reply(
        self, chat_id: int, reply_to_message_id: int, bot_username: str
    ) -> int:
        """Send an invalid command help reply. Returns the sent message ID."""
        text = (
            "\u26a0\ufe0f I couldn't understand that command.\n\n"
            f"Try: @{bot_username} summarize|export today|<N>h|<N>d|<N>m\n\n"
            "Examples:\n"
            f"  @{bot_username} summarize today\n"
            f"  @{bot_username} export 2h\n"
            f"  @{bot_username} summarize 3 days"
        )
        msg = await self.bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_to_message_id=reply_to_message_id,
        )
        return msg.message_id


class _TypingIndicator:
    """Background Telegram typing indicator."""

    def __init__(
        self,
        send_action: Callable[[], Awaitable[object]],
        chat_id: int,
        message_thread_id: int | None,
        refresh_seconds: float = _TYPING_REFRESH_SECONDS,
    ) -> None:
        self._send_action = send_action
        self._chat_id = chat_id
        self._message_thread_id = message_thread_id
        self._refresh_seconds = refresh_seconds
        self._task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        """Send the first typing action and keep refreshing in the background."""
        await self._send_once()
        self._task = asyncio.create_task(self._run(), name="telegram-typing-indicator")

    async def stop(self) -> None:
        """Stop refreshing the typing indicator."""
        if self._task is None:
            return
        self._task.cancel()
        with suppress(asyncio.CancelledError):
            await self._task
        self._task = None

    async def _run(self) -> None:
        while True:
            await asyncio.sleep(self._refresh_seconds)
            await self._send_once()

    async def _send_once(self) -> None:
        try:
            await self._send_action()
        except Exception:
            logger.exception(
                "Failed to send typing indicator: chat_id=%s thread_id=%s",
                self._chat_id,
                self._message_thread_id,
            )
