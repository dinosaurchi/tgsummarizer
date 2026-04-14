"""Topic title resolver — resolves forum topic names via cache, DB, or Telegram API."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import TelegramMessage

if TYPE_CHECKING:
    from telegram import Bot

logger = logging.getLogger(__name__)


class TopicTitleResolver:
    """Resolves forum topic titles using an in-memory cache, DB fallback, then Telegram API."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession] | None = None) -> None:
        self._cache: dict[tuple[int, int], str] = {}
        self._session_factory = session_factory

    def put(self, chat_id: int, thread_id: int, title: str) -> None:
        self._cache[(chat_id, thread_id)] = title

    async def resolve(self, bot: Bot, chat_id: int, thread_id: int) -> str | None:
        cached = self._cache.get((chat_id, thread_id))
        if cached:
            return cached

        title = await self._resolve_from_db(chat_id, thread_id)
        if title:
            self._cache[(chat_id, thread_id)] = title
            return title

        title = await self._resolve_from_api(bot, chat_id, thread_id)
        if title:
            self._cache[(chat_id, thread_id)] = title
            return title

        return None

    async def _resolve_from_db(self, chat_id: int, thread_id: int) -> str | None:
        if self._session_factory is None:
            return None
        try:
            async with self._session_factory() as db:
                result = await db.execute(
                    select(TelegramMessage.thread_title)
                    .where(
                        TelegramMessage.chat_id == chat_id,
                        TelegramMessage.message_thread_id == thread_id,
                        TelegramMessage.thread_title.isnot(None),
                    )
                    .limit(1)
                )
                row = result.scalar_one_or_none()
                return row if row else None
        except Exception:
            logger.debug(
                "Failed to resolve topic title from DB for chat_id=%s thread_id=%s",
                chat_id,
                thread_id,
                exc_info=True,
            )
            return None

    async def _resolve_from_api(self, bot: Bot, chat_id: int, thread_id: int) -> str | None:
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
                        return name
        except Exception:
            logger.debug(
                "Failed to resolve topic title from API for chat_id=%s thread_id=%s",
                chat_id,
                thread_id,
                exc_info=True,
            )
        return None
