"""Topic title resolver — resolves forum topic names via cache or Telegram API."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from telegram import Bot

logger = logging.getLogger(__name__)


class TopicTitleResolver:
    """Resolves forum topic titles using an in-memory cache with Telegram API fallback."""

    def __init__(self) -> None:
        self._cache: dict[tuple[int, int], str] = {}

    def put(self, chat_id: int, thread_id: int, title: str) -> None:
        self._cache[(chat_id, thread_id)] = title

    async def resolve(self, bot: Bot, chat_id: int, thread_id: int) -> str | None:
        cached = self._cache.get((chat_id, thread_id))
        if cached:
            return cached

        try:
            result = await bot.do_api_request(
                "getForumTopicInfo",
                api_kwargs={"chat_id": chat_id, "message_thread_id": thread_id},
            )
            name = result.get("name") if isinstance(result, dict) else getattr(result, "name", None)
            if name:
                self._cache[(chat_id, thread_id)] = name
                return name
        except Exception:
            logger.debug(
                "Failed to resolve topic title for chat_id=%s thread_id=%s",
                chat_id,
                thread_id,
                exc_info=True,
            )

        return None
