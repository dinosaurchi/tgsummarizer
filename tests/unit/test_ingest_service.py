"""Tests for the IngestService."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.db.models import TelegramMessage, TelegramMessageVersion
from app.ingestion.ingest_service import IngestService
from app.runtime_state import RuntimeState


def _make_message_update(
    message_id: int = 42,
    text: str = "Hello",
    chat_id: int = -1001,
    date: int = 1744636800,
) -> dict[str, Any]:
    return {
        "update_id": 1,
        "message": {
            "message_id": message_id,
            "chat": {"id": chat_id, "title": "Test"},
            "from": {"id": 999, "username": "alice", "first_name": "Alice", "last_name": "Smith"},
            "date": date,
            "text": text,
        },
    }


def _make_edited_update(
    message_id: int = 42,
    text: str = "Updated",
    chat_id: int = -1001,
    date: int = 1744636800,
    edit_date: int = 1744636860,
) -> dict[str, Any]:
    return {
        "update_id": 2,
        "edited_message": {
            "message_id": message_id,
            "chat": {"id": chat_id, "title": "Test"},
            "from": {"id": 999, "username": "alice", "first_name": "Alice", "last_name": "Smith"},
            "date": date,
            "edit_date": edit_date,
            "text": text,
        },
    }


def _make_mock_session_factory(mock_db=None):
    """Create a mock async session factory that yields the given mock db."""
    if mock_db is None:
        mock_db = AsyncMock()
        mock_db.commit = AsyncMock()

    factory = MagicMock()

    async def _context_manager():
        yield mock_db

    factory.return_value.__aenter__ = AsyncMock(return_value=mock_db)
    factory.return_value.__aexit__ = AsyncMock(return_value=False)
    return factory


class TestIngestNewMessage:
    @pytest.mark.asyncio
    async def test_insert_new_message(self) -> None:
        mock_db = AsyncMock()
        mock_db.commit = AsyncMock()
        mock_repo = AsyncMock()
        mock_repo.upsert_message = AsyncMock(
            return_value=TelegramMessage(
                id=1,
                chat_id=-1001,
                message_id=42,
                from_display_name="Alice Smith",
                telegram_created_at=datetime(2026, 4, 14, 12, 0, tzinfo=UTC),
            )
        )

        runtime_state = RuntimeState()
        session_factory = _make_mock_session_factory(mock_db)

        ingest = IngestService(
            session_factory=session_factory,
            runtime_state=runtime_state,
            repository=mock_repo,
        )

        update = _make_message_update()
        await ingest.ingest_update(update)

        mock_repo.upsert_message.assert_awaited_once()
        mock_db.commit.assert_awaited_once()
        assert runtime_state.latest_chat_id == -1001
        assert runtime_state.latest_message_timestamp is not None

    @pytest.mark.asyncio
    async def test_idempotent_duplicate(self) -> None:
        """Duplicate delivery of same message should not error."""
        mock_db = AsyncMock()
        mock_db.commit = AsyncMock()
        mock_repo = AsyncMock()
        mock_repo.upsert_message = AsyncMock(
            return_value=TelegramMessage(
                id=1,
                chat_id=-1001,
                message_id=42,
                from_display_name="Alice Smith",
                telegram_created_at=datetime(2026, 4, 14, 12, 0, tzinfo=UTC),
            )
        )

        runtime_state = RuntimeState()
        session_factory = _make_mock_session_factory(mock_db)

        ingest = IngestService(
            session_factory=session_factory,
            runtime_state=runtime_state,
            repository=mock_repo,
        )

        update = _make_message_update()
        await ingest.ingest_update(update)
        await ingest.ingest_update(update)  # duplicate

        assert mock_repo.upsert_message.await_count == 2


class TestIngestEditedMessage:
    @pytest.mark.asyncio
    async def test_edited_message_archives_then_updates(self) -> None:
        mock_db = AsyncMock()
        mock_db.commit = AsyncMock()
        mock_repo = AsyncMock()
        mock_repo.upsert_message = AsyncMock(
            return_value=TelegramMessage(
                id=1,
                chat_id=-1001,
                message_id=42,
                from_display_name="Alice Smith",
                telegram_created_at=datetime(2026, 4, 14, 12, 0, tzinfo=UTC),
            )
        )

        mock_archive = AsyncMock()
        mock_archive.archive_current_version = AsyncMock(
            return_value=TelegramMessageVersion(
                id=1,
                chat_id=-1001,
                message_id=42,
                version_no=1,
                source_event_type="edited",
            )
        )

        runtime_state = RuntimeState()
        session_factory = _make_mock_session_factory(mock_db)

        ingest = IngestService(
            session_factory=session_factory,
            runtime_state=runtime_state,
            edit_archive_service=mock_archive,
            repository=mock_repo,
        )

        update = _make_edited_update()
        await ingest.ingest_update(update)

        mock_archive.archive_current_version.assert_awaited_once_with(
            mock_db, -1001, 42, source_event_type="edited"
        )
        mock_repo.upsert_message.assert_awaited_once()
        mock_db.commit.assert_awaited_once()


class TestIngestUnsupported:
    @pytest.mark.asyncio
    async def test_channel_post_ignored(self) -> None:
        mock_db = AsyncMock()
        mock_repo = AsyncMock()

        runtime_state = RuntimeState()
        session_factory = _make_mock_session_factory(mock_db)

        ingest = IngestService(
            session_factory=session_factory,
            runtime_state=runtime_state,
            repository=mock_repo,
        )

        update = {"update_id": 3, "channel_post": {"text": "broadcast"}}
        await ingest.ingest_update(update)

        mock_repo.upsert_message.assert_not_awaited()
        mock_db.commit.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_callback_query_ignored(self) -> None:
        mock_db = AsyncMock()
        mock_repo = AsyncMock()

        runtime_state = RuntimeState()
        session_factory = _make_mock_session_factory(mock_db)

        ingest = IngestService(
            session_factory=session_factory,
            runtime_state=runtime_state,
            repository=mock_repo,
        )

        update = {"update_id": 4, "callback_query": {"data": "click"}}
        await ingest.ingest_update(update)

        mock_repo.upsert_message.assert_not_awaited()


class TestIngestEdgeCases:
    @pytest.mark.asyncio
    async def test_missing_chat_id_skipped(self) -> None:
        """Update with missing chat_id should be skipped."""
        mock_db = AsyncMock()
        mock_repo = AsyncMock()

        runtime_state = RuntimeState()
        session_factory = _make_mock_session_factory(mock_db)

        ingest = IngestService(
            session_factory=session_factory,
            runtime_state=runtime_state,
            repository=mock_repo,
        )

        update = {
            "update_id": 5,
            "message": {
                "message_id": 1,
                "date": 1744636800,
                "text": "orphan",
            },
        }
        await ingest.ingest_update(update)

        mock_repo.upsert_message.assert_not_awaited()
