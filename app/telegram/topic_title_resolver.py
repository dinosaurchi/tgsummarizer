"""Topic title resolver — resolves forum topic names via cache or Telegram API."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import httpx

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
            token = bot.token
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"https://api.telegram.org/bot{token}/getForumTopicInfo",
                    json={"chat_id": chat_id, "message_thread_id": thread_id},
                )
                data = resp.json()
                if data.get("ok") and isinstance(data.get("result"), dict):
                    name = data["result"].get("name")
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
