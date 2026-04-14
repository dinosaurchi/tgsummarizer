"""Update router — dispatches incoming Telegram updates to appropriate services."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from app.ingestion.ingest_service import IngestService
from app.ingestion.normalizer import normalize_update_type
from app.runtime_state import RuntimeState

if TYPE_CHECKING:
    from telegram import Update
    from telegram.ext import ContextTypes

logger = logging.getLogger(__name__)


class UpdateRouter:
    """Routes incoming Telegram updates to the appropriate service.

    Currently dispatches to IngestService for message/edited_message ingestion.
    Commands are NOT handled here (that's Pass 3).
    Unsupported update types are ignored safely.
    """

    def __init__(self, ingest_service: IngestService, runtime_state: RuntimeState) -> None:
        self.ingest_service = ingest_service
        self.runtime_state = runtime_state

    async def handle_update(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle a single incoming Telegram Update.

        Updates runtime_state and dispatches to the ingest service.
        """
        update_id = update.update_id
        self.runtime_state.mark_poll(update_id=update_id)

        update_dict = update.to_dict()
        update_type = normalize_update_type(update_dict)

        if update_type == "unknown":
            logger.debug(
                "UpdateRouter: ignoring unsupported update_id=%s keys=%s",
                update_id,
                list(update_dict.keys()),
            )
            return

        try:
            await self.ingest_service.ingest_update(update_dict)
        except Exception:
            logger.exception(
                "UpdateRouter: error processing update_id=%s type=%s",
                update_id,
                update_type,
            )
