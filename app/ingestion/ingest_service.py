"""Ingest service — processes Telegram updates into the database."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.repository import MessageRepository
from app.ingestion.edit_archive_service import EditArchiveService
from app.ingestion.normalizer import normalize_message, normalize_update_type
from app.runtime_state import RuntimeState

logger = logging.getLogger(__name__)


class IngestService:
    """Service for ingesting Telegram updates into the database."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        runtime_state: RuntimeState,
        edit_archive_service: EditArchiveService | None = None,
        repository: MessageRepository | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.runtime_state = runtime_state
        self.edit_archive_service = edit_archive_service or EditArchiveService()
        self.repository = repository or MessageRepository()

    async def ingest_update(self, update: dict[str, Any]) -> None:
        """Main entry point: ingest a raw Telegram Update dict.

        - Determines update type (message, edited_message, unknown).
        - If unknown, returns safely (ignores channel posts, etc.).
        - Normalizes the message and persists to DB.
        - Handles idempotency (duplicate delivery does not error).
        """
        update_type = normalize_update_type(update)

        if update_type == "unknown":
            logger.debug("Ignoring unsupported update type: %s", list(update.keys()))
            return

        normalized = normalize_message(update)
        if not normalized:
            logger.warning("Could not normalize update: %s", update.get("update_id"))
            return

        chat_id = normalized.get("chat_id")
        message_id = normalized.get("message_id")
        created_at = normalized.get("telegram_created_at")

        if chat_id is None or message_id is None:
            logger.warning("Skipping update with missing chat_id or message_id")
            return

        try:
            async with self.session_factory() as db:
                if update_type == "edited_message":
                    # Archive previous version before overwriting
                    await self.edit_archive_service.archive_current_version(
                        db, chat_id, message_id, source_event_type="edited"
                    )

                await self.repository.upsert_message(db, normalized)
                await db.commit()

            # Update runtime state
            if isinstance(created_at, datetime) and isinstance(chat_id, int):
                self.runtime_state.mark_message(chat_id=chat_id, timestamp=created_at)

            logger.info(
                "Ingested %s: chat_id=%s message_id=%s",
                update_type,
                chat_id,
                message_id,
            )

        except Exception:
            logger.exception(
                "Error ingesting %s: chat_id=%s message_id=%s",
                update_type,
                chat_id,
                message_id,
            )
            raise

    # TODO(pass-2-followup): Handle delete events when bot has admin rights
