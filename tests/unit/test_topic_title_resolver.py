"""Tests for the topic title resolver."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.telegram.topic_title_resolver import TopicTitleResolver


class TestTopicTitleResolver:
    @pytest.mark.asyncio
    async def test_put_and_resolve_from_cache(self) -> None:
        resolver = TopicTitleResolver()
        resolver.put(chat_id=-100, thread_id=42, title="Backend Bugs")

        bot = MagicMock()
        with patch("app.telegram.topic_title_resolver.httpx.AsyncClient") as mock_client:
            result = await resolver.resolve(bot, -100, 42)
        assert result == "Backend Bugs"
        mock_client.assert_not_called()

    @pytest.mark.asyncio
    async def test_resolve_falls_back_to_api(self) -> None:
        resolver = TopicTitleResolver()
        bot = MagicMock()
        bot.token = "test-token"

        mock_resp = MagicMock()
        mock_resp.json.return_value = {"ok": True, "result": {"name": "General Discussion"}}

        mock_client_instance = AsyncMock()
        mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
        mock_client_instance.__aexit__ = AsyncMock(return_value=False)
        mock_client_instance.post = AsyncMock(return_value=mock_resp)

        with patch(
            "app.telegram.topic_title_resolver.httpx.AsyncClient", return_value=mock_client_instance
        ):
            result = await resolver.resolve(bot, -100, 7)

        assert result == "General Discussion"

    @pytest.mark.asyncio
    async def test_resolve_caches_api_result(self) -> None:
        resolver = TopicTitleResolver()
        bot = MagicMock()
        bot.token = "test-token"

        mock_resp = MagicMock()
        mock_resp.json.return_value = {"ok": True, "result": {"name": "Topic 1"}}

        mock_client_instance = AsyncMock()
        mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
        mock_client_instance.__aexit__ = AsyncMock(return_value=False)
        mock_client_instance.post = AsyncMock(return_value=mock_resp)

        with patch(
            "app.telegram.topic_title_resolver.httpx.AsyncClient", return_value=mock_client_instance
        ):
            result1 = await resolver.resolve(bot, -100, 2)
            assert result1 == "Topic 1"

            result2 = await resolver.resolve(bot, -100, 2)
            assert result2 == "Topic 1"

        mock_client_instance.post.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_resolve_returns_none_on_api_error(self) -> None:
        resolver = TopicTitleResolver()
        bot = MagicMock()
        bot.token = "test-token"

        mock_client_instance = AsyncMock()
        mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
        mock_client_instance.__aexit__ = AsyncMock(return_value=False)
        mock_client_instance.post = AsyncMock(side_effect=Exception("API error"))

        with patch(
            "app.telegram.topic_title_resolver.httpx.AsyncClient", return_value=mock_client_instance
        ):
            result = await resolver.resolve(bot, -100, 99)

        assert result is None

    @pytest.mark.asyncio
    async def test_resolve_returns_none_when_api_not_ok(self) -> None:
        resolver = TopicTitleResolver()
        bot = MagicMock()
        bot.token = "test-token"

        mock_resp = MagicMock()
        mock_resp.json.return_value = {"ok": False, "error_code": 404}

        mock_client_instance = AsyncMock()
        mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
        mock_client_instance.__aexit__ = AsyncMock(return_value=False)
        mock_client_instance.post = AsyncMock(return_value=mock_resp)

        with patch(
            "app.telegram.topic_title_resolver.httpx.AsyncClient", return_value=mock_client_instance
        ):
            result = await resolver.resolve(bot, -100, 5)

        assert result is None

    @pytest.mark.asyncio
    async def test_resolve_returns_none_when_no_name(self) -> None:
        resolver = TopicTitleResolver()
        bot = MagicMock()
        bot.token = "test-token"

        mock_resp = MagicMock()
        mock_resp.json.return_value = {"ok": True, "result": {"name": None}}

        mock_client_instance = AsyncMock()
        mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
        mock_client_instance.__aexit__ = AsyncMock(return_value=False)
        mock_client_instance.post = AsyncMock(return_value=mock_resp)

        with patch(
            "app.telegram.topic_title_resolver.httpx.AsyncClient", return_value=mock_client_instance
        ):
            result = await resolver.resolve(bot, -100, 5)

        assert result is None
