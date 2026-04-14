"""Reply sender — sends message+file replies back to Telegram."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass


class ReplySender:
    """Sends replies (text, files) back to Telegram chats."""

    def __init__(self, bot) -> None:
        self.bot = bot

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
            f"\U0001f4cb Export complete \u2014 {topic_slug}\n"
            f"{message_count} messages from {range_start} to {range_end}"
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
        """Send summary result: short text + markdown file attachment.

        Returns the sent file message ID.
        """
        text = (
            f"\U0001f4dd Summary complete \u2014 {topic_slug}\n"
            f"{message_count} messages from {range_start} to {range_end}\n"
            f"{chunk_count} chunk(s) processed"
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

    async def send_error_reply(
        self, chat_id: int, reply_to_message_id: int, error_message: str
    ) -> int:
        """Send an error message reply. Returns the sent message ID."""
        text = f"\u274c Error: {error_message}"
        msg = await self.bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_to_message_id=reply_to_message_id,
        )
        return msg.message_id
