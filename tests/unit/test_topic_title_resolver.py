"""Tests for the topic title resolver."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.telegram.topic_title_resolver import TopicTitleResolver


class TestTopicTitleResolver:
    @pytest.mark.asyncio
    async def test_put_and_resolve_from_cache(self) -> None:
        resolver = TopicTitleResolver()
        resolver.put(chat_id=-100, thread_id=42, title="Backend Bugs")

        bot = MagicMock()
        result = await resolver.resolve(bot, -100, 42)
        assert result == "Backend Bugs"
        bot.do_api_request.assert_not_called()

    @pytest.mark.asyncio
    async def test_resolve_falls_back_to_api_dict_result(self) -> None:
        resolver = TopicTitleResolver()
        bot = MagicMock()
        bot.do_api_request = AsyncMock(return_value={"name": "General Discussion", "icon_color": 0})

        result = await resolver.resolve(bot, -100, 7)
        assert result == "General Discussion"
        bot.do_api_request.assert_awaited_once_with(
            "getForumTopicInfo",
            api_kwargs={"chat_id": -100, "message_thread_id": 7},
        )

    @pytest.mark.asyncio
    async def test_resolve_falls_back_to_api_object_result(self) -> None:
        resolver = TopicTitleResolver()
        bot = MagicMock()
        topic_obj = MagicMock()
        topic_obj.name = "Topic 1"
        del topic_obj.get
        bot.do_api_request = AsyncMock(return_value=topic_obj)

        result = await resolver.resolve(bot, -100, 2)
        assert result == "Topic 1"

    @pytest.mark.asyncio
    async def test_resolve_caches_api_result(self) -> None:
        resolver = TopicTitleResolver()
        bot = MagicMock()
        bot.do_api_request = AsyncMock(return_value={"name": "Topic 1"})

        result1 = await resolver.resolve(bot, -100, 2)
        assert result1 == "Topic 1"

        result2 = await resolver.resolve(bot, -100, 2)
        assert result2 == "Topic 1"

        bot.do_api_request.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_resolve_returns_none_on_api_error(self) -> None:
        resolver = TopicTitleResolver()
        bot = MagicMock()
        bot.do_api_request = AsyncMock(side_effect=Exception("API error"))

        result = await resolver.resolve(bot, -100, 99)
        assert result is None

    @pytest.mark.asyncio
    async def test_resolve_returns_none_when_no_name(self) -> None:
        resolver = TopicTitleResolver()
        bot = MagicMock()
        bot.do_api_request = AsyncMock(return_value={"name": None})

        result = await resolver.resolve(bot, -100, 5)
        assert result is None
