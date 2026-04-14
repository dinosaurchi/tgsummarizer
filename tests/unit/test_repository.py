"""Tests for the MessageRepository (mocked DB session)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.db.models import ArtifactRun, TelegramMessage
from app.db.repository import MessageRepository


def _make_mock_result(scalar_result=None, scalars_result=None):
    """Build a mock SQLAlchemy Result object."""
    result = MagicMock()

    result.scalar_one_or_none.return_value = scalar_result
    result.scalar_one.return_value = scalar_result

    if scalars_result is not None:
        result.scalars.return_value.all.return_value = scalars_result
    else:
        result.scalars.return_value.all.return_value = []

    return result


def _make_mock_db():
    """Build a mock async session."""
    db = AsyncMock()
    db.execute = AsyncMock(return_value=_make_mock_result())
    db.flush = AsyncMock()
    db.refresh = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock()
    return db


class TestUpsertMessage:
    @pytest.mark.asyncio
    async def test_insert_new_message(self) -> None:
        db = _make_mock_db()
        # No existing message
        db.execute.return_value = _make_mock_result(scalar_result=None)

        repo = MessageRepository()
        data: dict[str, Any] = {
            "chat_id": -1001,
            "message_id": 42,
            "from_display_name": "Alice",
            "telegram_created_at": datetime(2026, 4, 14, 12, 0, tzinfo=UTC),
        }
        await repo.upsert_message(db, data)

        db.add.assert_called_once()
        assert isinstance(db.add.call_args[0][0], TelegramMessage)
        db.flush.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_update_existing_message(self) -> None:
        existing = TelegramMessage(
            id=1,
            chat_id=-1001,
            message_id=42,
            from_display_name="Alice",
            telegram_created_at=datetime(2026, 4, 14, 12, 0, tzinfo=UTC),
            text_content="Old text",
        )
        db = _make_mock_db()
        db.execute.return_value = _make_mock_result(scalar_result=existing)

        repo = MessageRepository()
        data: dict[str, Any] = {
            "chat_id": -1001,
            "message_id": 42,
            "from_display_name": "Alice Updated",
            "telegram_created_at": datetime(2026, 4, 14, 12, 0, tzinfo=UTC),
            "text_content": "New text",
        }
        msg = await repo.upsert_message(db, data)

        assert msg.from_display_name == "Alice Updated"
        assert msg.text_content == "New text"
        db.add.assert_not_called()


class TestGetMessage:
    @pytest.mark.asyncio
    async def test_get_existing(self) -> None:
        existing = TelegramMessage(
            id=1,
            chat_id=-1001,
            message_id=42,
            from_display_name="Alice",
            telegram_created_at=datetime(2026, 4, 14, 12, 0, tzinfo=UTC),
        )
        db = _make_mock_db()
        db.execute.return_value = _make_mock_result(scalar_result=existing)

        repo = MessageRepository()
        result = await repo.get_message(db, -1001, 42)
        assert result is existing

    @pytest.mark.asyncio
    async def test_get_not_found(self) -> None:
        db = _make_mock_db()
        db.execute.return_value = _make_mock_result(scalar_result=None)

        repo = MessageRepository()
        result = await repo.get_message(db, -1001, 999)
        assert result is None


class TestArchiveVersion:
    @pytest.mark.asyncio
    async def test_first_version(self) -> None:
        db = _make_mock_db()
        # get_latest_version_no returns None
        first_call_result = _make_mock_result(scalar_result=None)
        second_call_result = _make_mock_result(scalar_result=None)
        db.execute.side_effect = [first_call_result, second_call_result]

        repo = MessageRepository()
        version = await repo.archive_version(
            db, -1001, 42, "edited", {"text_content": "v1", "raw_json": None}
        )

        assert version.version_no == 1
        assert version.source_event_type == "edited"
        db.add.assert_called_once()

    @pytest.mark.asyncio
    async def test_incrementing_version(self) -> None:
        db = _make_mock_db()
        # get_latest_version_no returns 2
        first_call_result = _make_mock_result(scalar_result=2)
        second_call_result = _make_mock_result(scalar_result=None)
        db.execute.side_effect = [first_call_result, second_call_result]

        repo = MessageRepository()
        version = await repo.archive_version(db, -1001, 42, "edited", {"text_content": "v3"})

        assert version.version_no == 3


class TestGetMessagesInRange:
    @pytest.mark.asyncio
    async def test_returns_messages(self) -> None:
        msg = TelegramMessage(
            id=1,
            chat_id=-1001,
            message_id=42,
            from_display_name="Alice",
            telegram_created_at=datetime(2026, 4, 14, 12, 0, tzinfo=UTC),
        )
        db = _make_mock_db()
        db.execute.return_value = _make_mock_result(scalars_result=[msg])

        repo = MessageRepository()
        result = await repo.get_messages_in_range(
            db, -1001, None, datetime(2026, 4, 1, tzinfo=UTC), None, 0, 10
        )
        assert len(result) == 1
        assert result[0].message_id == 42


class TestCountMessagesInRange:
    @pytest.mark.asyncio
    async def test_count(self) -> None:
        db = _make_mock_db()
        db.execute.return_value = _make_mock_result(scalar_result=5)

        repo = MessageRepository()
        result = await repo.count_messages_in_range(
            db, -1001, None, datetime(2026, 4, 1, tzinfo=UTC), None
        )
        assert result == 5


class TestCreateArtifactRun:
    @pytest.mark.asyncio
    async def test_create(self) -> None:
        db = _make_mock_db()
        db.execute.return_value = _make_mock_result(scalar_result=None)

        repo = MessageRepository()
        run = await repo.create_artifact_run(db, {"run_type": "summary", "chat_id": -1001})
        assert isinstance(run, ArtifactRun)
        assert run.run_type == "summary"
        db.add.assert_called_once()


class TestUpdateArtifactRun:
    @pytest.mark.asyncio
    async def test_update_existing(self) -> None:
        existing = ArtifactRun(
            id=1,
            run_type="summary",
            status="queued",
            chat_id=-1001,
        )
        db = _make_mock_db()
        db.execute.return_value = _make_mock_result(scalar_result=existing)

        repo = MessageRepository()
        result = await repo.update_artifact_run(db, 1, status="completed")
        assert result is not None
        assert result.status == "completed"

    @pytest.mark.asyncio
    async def test_update_not_found(self) -> None:
        db = _make_mock_db()
        db.execute.return_value = _make_mock_result(scalar_result=None)

        repo = MessageRepository()
        result = await repo.update_artifact_run(db, 999, status="completed")
        assert result is None


class TestAggregateMethods:
    @pytest.mark.asyncio
    async def test_get_total_message_count(self) -> None:
        db = _make_mock_db()
        db.execute.return_value = _make_mock_result(scalar_result=42)

        repo = MessageRepository()
        assert await repo.get_total_message_count(db) == 42

    @pytest.mark.asyncio
    async def test_get_total_version_count(self) -> None:
        db = _make_mock_db()
        db.execute.return_value = _make_mock_result(scalar_result=10)

        repo = MessageRepository()
        assert await repo.get_total_version_count(db) == 10

    @pytest.mark.asyncio
    async def test_get_completed_run_counts(self) -> None:
        db = _make_mock_db()
        mock_result = MagicMock()
        mock_result.all.return_value = [("summary", 3), ("export", 2)]
        db.execute.return_value = mock_result

        repo = MessageRepository()
        counts = await repo.get_completed_run_counts(db)
        assert counts == {"summary": 3, "export": 2}
