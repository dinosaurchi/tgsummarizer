"""Tests for the topic title resolver."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.telegram.topic_title_resolver import TopicTitleResolver


class TestTopicTitleResolver:
    def test_put_and_resolve_from_cache(self) -> None:
        resolver = TopicTitleResolver()
        resolver.put(chat_id=-100, thread_id=42, title="Backend Bugs")

        bot = MagicMock()

        async def _test():
            result = await resolver.resolve(bot, -100, 42)
            assert result == "Backend Bugs"

        import asyncio

        asyncio.get_event_loop().run_until_complete(_test())

    @pytest.mark.asyncio
    async def test_resolve_falls_back_to_api(self) -> None:
        resolver = TopicTitleResolver()
        bot = MagicMock()
        topic = MagicMock()
        topic.name = "General Discussion"
        bot.get_forum_topic_info = AsyncMock(return_value=topic)

        result = await resolver.resolve(bot, -100, 7)
        assert result == "General Discussion"
        bot.get_forum_topic_info.assert_awaited_once_with(chat_id=-100, message_thread_id=7)

    @pytest.mark.asyncio
    async def test_resolve_caches_api_result(self) -> None:
        resolver = TopicTitleResolver()
        bot = MagicMock()
        topic = MagicMock()
        topic.name = "Topic 1"
        bot.get_forum_topic_info = AsyncMock(return_value=topic)

        result1 = await resolver.resolve(bot, -100, 2)
        assert result1 == "Topic 1"

        result2 = await resolver.resolve(bot, -100, 2)
        assert result2 == "Topic 1"

        bot.get_forum_topic_info.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_resolve_returns_none_on_api_error(self) -> None:
        resolver = TopicTitleResolver()
        bot = MagicMock()
        bot.get_forum_topic_info = AsyncMock(side_effect=Exception("API error"))

        result = await resolver.resolve(bot, -100, 99)
        assert result is None

    @pytest.mark.asyncio
    async def test_resolve_returns_none_when_no_name(self) -> None:
        resolver = TopicTitleResolver()
        bot = MagicMock()
        topic = MagicMock()
        topic.name = None
        bot.get_forum_topic_info = AsyncMock(return_value=topic)

        result = await resolver.resolve(bot, -100, 5)
        assert result is None
