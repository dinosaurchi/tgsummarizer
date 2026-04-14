"""Edit archive service — archives previous message versions before edits."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import TelegramMessageVersion
from app.db.repository import MessageRepository

logger = logging.getLogger(__name__)


class EditArchiveService:
    """Service for archiving message versions before they are overwritten."""

    def __init__(self, repository: MessageRepository | None = None) -> None:
        self.repository = repository or MessageRepository()

    async def archive_current_version(
        self,
        db: AsyncSession,
        chat_id: int,
        message_id: int,
        source_event_type: str = "edited",
    ) -> TelegramMessageVersion | None:
        """Archive the current active version of a message.

        Reads the current TelegramMessage row, creates a TelegramMessageVersion
        entry with an incremented version_no, and returns the archived version.

        Returns None if no active message exists for the given chat_id/message_id.
        """
        msg = await self.repository.get_message(db, chat_id, message_id)
        if msg is None:
            logger.warning(
                "Cannot archive: no active message for chat_id=%s message_id=%s",
                chat_id,
                message_id,
            )
            return None

        version_data: dict[str, Any] = {
            "message_thread_id": msg.message_thread_id,
            "text_content": msg.text_content,
            "raw_json": msg.raw_json,
        }

        archived = await self.repository.archive_version(
            db, chat_id, message_id, source_event_type, version_data
        )
        logger.info(
            "Archived version %d for chat_id=%s message_id=%s (event=%s)",
            archived.version_no,
            chat_id,
            message_id,
            source_event_type,
        )
        return archived
