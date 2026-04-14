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
        with patch("app.telegram.topic_title_resolver.httpx.AsyncClient"):
            result = await resolver.resolve(bot, -100, 42)
        assert result == "Backend Bugs"

    @pytest.mark.asyncio
    async def test_resolve_from_db_fallback(self) -> None:
        mock_session_factory = MagicMock()
        mock_db = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = "DB Topic Name"
        mock_db.execute = AsyncMock(return_value=mock_result)
        mock_db.__aenter__ = AsyncMock(return_value=mock_db)
        mock_db.__aexit__ = AsyncMock(return_value=False)
        mock_session_factory.return_value = mock_db

        resolver = TopicTitleResolver(session_factory=mock_session_factory)
        bot = MagicMock()

        result = await resolver.resolve(bot, -100, 7)
        assert result == "DB Topic Name"

    @pytest.mark.asyncio
    async def test_resolve_from_api_when_db_returns_none(self) -> None:
        mock_session_factory = MagicMock()
        mock_db = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db.execute = AsyncMock(return_value=mock_result)
        mock_db.__aenter__ = AsyncMock(return_value=mock_db)
        mock_db.__aexit__ = AsyncMock(return_value=False)
        mock_session_factory.return_value = mock_db

        resolver = TopicTitleResolver(session_factory=mock_session_factory)
        bot = MagicMock()
        bot.token = "test-token"

        mock_resp = MagicMock()
        mock_resp.json.return_value = {"ok": True, "result": {"name": "API Topic"}}
        mock_client_instance = AsyncMock()
        mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
        mock_client_instance.__aexit__ = AsyncMock(return_value=False)
        mock_client_instance.post = AsyncMock(return_value=mock_resp)

        with patch(
            "app.telegram.topic_title_resolver.httpx.AsyncClient", return_value=mock_client_instance
        ):
            result = await resolver.resolve(bot, -100, 7)

        assert result == "API Topic"

    @pytest.mark.asyncio
    async def test_resolve_returns_none_when_all_fail(self) -> None:
        resolver = TopicTitleResolver()
        bot = MagicMock()
        bot.token = "test-token"

        mock_client_instance = AsyncMock()
        mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
        mock_client_instance.__aexit__ = AsyncMock(return_value=False)
        mock_client_instance.post = AsyncMock(side_effect=Exception("fail"))

        with patch(
            "app.telegram.topic_title_resolver.httpx.AsyncClient", return_value=mock_client_instance
        ):
            result = await resolver.resolve(bot, -100, 99)

        assert result is None

    @pytest.mark.asyncio
    async def test_db_error_returns_none(self) -> None:
        mock_session_factory = MagicMock()
        mock_db = AsyncMock()
        mock_db.execute = AsyncMock(side_effect=Exception("DB error"))
        mock_db.__aenter__ = AsyncMock(return_value=mock_db)
        mock_db.__aexit__ = AsyncMock(return_value=False)
        mock_session_factory.return_value = mock_db

        resolver = TopicTitleResolver(session_factory=mock_session_factory)
        bot = MagicMock()

        result = await resolver.resolve(bot, -100, 5)
        assert result is None

    @pytest.mark.asyncio
    async def test_caches_db_result(self) -> None:
        mock_session_factory = MagicMock()
        mock_db = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = "Cached Topic"
        mock_db.execute = AsyncMock(return_value=mock_result)
        mock_db.__aenter__ = AsyncMock(return_value=mock_db)
        mock_db.__aexit__ = AsyncMock(return_value=False)
        mock_session_factory.return_value = mock_db

        resolver = TopicTitleResolver(session_factory=mock_session_factory)
        bot = MagicMock()

        result1 = await resolver.resolve(bot, -100, 7)
        result2 = await resolver.resolve(bot, -100, 7)
        assert result1 == "Cached Topic"
        assert result2 == "Cached Topic"
        mock_db.execute.assert_awaited_once()
