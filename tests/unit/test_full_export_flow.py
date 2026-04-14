"""End-to-end export flow tests.

Tests the full pipeline:
  command parse → scope resolve → range resolve → query → render → save → reply
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.db.models import ArtifactRun, TelegramMessage
from app.export.export_service import ExportService
from app.ingestion.normalizer import normalize_message
from app.telegram.command_parser import parse_command
from app.telegram.range_resolver import resolve_time_range
from app.telegram.scope_resolver import resolve_scope

# ── Helpers ──────────────────────────────────────────────────────────────


def _make_mock_db():
    db = AsyncMock()
    db.execute = AsyncMock()
    db.flush = AsyncMock()
    db.refresh = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock()
    return db


def _make_mock_session_factory(mock_db=None):
    if mock_db is None:
        mock_db = _make_mock_db()
    factory = MagicMock()

    async def _ctx():
        yield mock_db

    factory.return_value.__aenter__ = AsyncMock(return_value=mock_db)
    factory.return_value.__aexit__ = AsyncMock(return_value=False)
    return factory


def _make_update_dict(
    text: str = "@bot export today",
    chat_id: int = -1001,
    thread_id: int | None = None,
    message_id: int = 42,
    thread_title: str | None = None,
):
    msg: dict = {
        "message_id": message_id,
        "chat": {"id": chat_id, "title": "Test Group"},
        "from": {"id": 999, "username": "alice", "first_name": "Alice"},
        "date": 1744636800,
        "text": text,
    }
    if thread_id is not None:
        msg["message_thread_id"] = thread_id
    if thread_title:
        msg["reply_to_message"] = {
            "forum_topic_created": {"name": thread_title},
            "message_id": 0,
        }
    return {"update_id": 1, "message": msg}


def _make_message(
    message_id: int = 1,
    from_display_name: str = "Alice",
    from_username: str = "alice",
    text_content: str = "Hello",
    ts: datetime | None = None,
) -> TelegramMessage:
    return TelegramMessage(
        id=1,
        chat_id=-1001,
        message_id=message_id,
        from_display_name=from_display_name,
        from_username=from_username,
        text_content=text_content,
        has_media=False,
        media_kind=None,
        media_filename=None,
        telegram_created_at=ts or datetime(2026, 4, 14, 12, 0, tzinfo=UTC),
    )


# ── Tests ────────────────────────────────────────────────────────────────


class TestExportE2EFlow:
    """End-to-end export test: command parse → scope resolve → range resolve → export."""

    @pytest.mark.asyncio
    async def test_full_export_with_multiple_messages(self, tmp_path) -> None:
        """Full export flow with multiple messages in range."""
        # Step 1: Command parse
        parsed = parse_command("@mybot export today", "mybot")
        assert parsed is not None
        assert parsed.verb.value == "export"

        # Step 2: Scope resolve (pass thread_title explicitly, as normalizer would)
        update = _make_update_dict(
            text="@mybot export today",
            thread_id=42,
            thread_title="Backend Bugs",
        )
        scope = resolve_scope(update, thread_title="Backend Bugs")
        assert scope.chat_id == -1001
        assert scope.thread_id == 42
        assert scope.topic_slug == "backend-bugs"

        # Step 3: Range resolve
        resolved_range = resolve_time_range(parsed.time_range, "UTC")
        assert resolved_range.range_start.hour == 0
        assert resolved_range.range_end is not None

        # Step 4-6: Export service
        messages = [_make_message(message_id=i, text_content=f"Message {i}") for i in range(1, 6)]

        mock_db = _make_mock_db()
        run = ArtifactRun(id=1, run_type="export", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.get_messages_in_range = AsyncMock(return_value=messages)
        mock_repo.update_artifact_run = AsyncMock(return_value=run)
        mock_repo.update_artifact_run_by_path = AsyncMock(return_value=run)

        factory = _make_mock_session_factory(mock_db)
        service = ExportService(
            db_session_factory=factory,
            artifacts_dir=str(tmp_path),
            repository=mock_repo,
        )

        path, count = await service.run_export(
            chat_id=scope.chat_id,
            thread_id=scope.thread_id,
            range_start=resolved_range.range_start,
            range_end=resolved_range.range_end,
            timezone_name=resolved_range.timezone_name,
            topic_slug=scope.topic_slug,
            requested_by_user_id=999,
            trigger_message_id=42,
        )

        assert count == 5
        assert path.endswith(".md")

        # Verify file content
        import os

        assert os.path.exists(path)
        with open(path) as f:
            content = f.read()
        assert "# Telegram Transcript Export" in content
        assert "Message 1" in content
        assert "Message 5" in content

    @pytest.mark.asyncio
    async def test_export_with_empty_range(self, tmp_path) -> None:
        """Export with 0 messages in range should produce empty transcript."""
        mock_db = _make_mock_db()
        run = ArtifactRun(id=1, run_type="export", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.get_messages_in_range = AsyncMock(return_value=[])
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        factory = _make_mock_session_factory(mock_db)
        service = ExportService(
            db_session_factory=factory,
            artifacts_dir=str(tmp_path),
            repository=mock_repo,
        )

        path, count = await service.run_export(
            chat_id=-1001,
            thread_id=None,
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
            timezone_name="UTC",
            topic_slug="general",
            requested_by_user_id=None,
            trigger_message_id=1,
        )

        assert count == 0
        with open(path) as f:
            assert "- Message count: 0" in f.read()

    @pytest.mark.asyncio
    async def test_artifact_run_lifecycle(self, tmp_path) -> None:
        """Verify artifact_run goes running → completed."""
        mock_db = _make_mock_db()
        run = ArtifactRun(id=1, run_type="export", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.get_messages_in_range = AsyncMock(return_value=[_make_message()])
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        factory = _make_mock_session_factory(mock_db)
        service = ExportService(
            db_session_factory=factory,
            artifacts_dir=str(tmp_path),
            repository=mock_repo,
        )

        await service.run_export(
            chat_id=-1001,
            thread_id=None,
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
            timezone_name="UTC",
            topic_slug="general",
            requested_by_user_id=None,
            trigger_message_id=1,
        )

        # Verify create was called with status=running
        create_kwargs = mock_repo.create_artifact_run.call_args[0][1]
        assert create_kwargs["status"] == "running"
        assert create_kwargs["run_type"] == "export"

        # Verify update was called with status=completed
        update_kwargs = mock_repo.update_artifact_run.call_args[1]
        assert update_kwargs["status"] == "completed"
        assert "artifact_path" in update_kwargs
        assert "completed_at" in update_kwargs

    @pytest.mark.asyncio
    async def test_export_with_thread_scope(self, tmp_path) -> None:
        """Export scoped to a specific thread/topic."""
        mock_db = _make_mock_db()
        run = ArtifactRun(id=1, run_type="export", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.get_messages_in_range = AsyncMock(return_value=[_make_message()])
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        factory = _make_mock_session_factory(mock_db)
        service = ExportService(
            db_session_factory=factory,
            artifacts_dir=str(tmp_path),
            repository=mock_repo,
        )

        _path, _count = await service.run_export(
            chat_id=-1001,
            thread_id=42,
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
            timezone_name="UTC",
            topic_slug="backend-bugs",
            requested_by_user_id=None,
            trigger_message_id=1,
        )

        # Verify thread_id was passed to query
        call_kwargs = mock_repo.get_messages_in_range.call_args[1]
        assert call_kwargs["thread_id"] == 42

    @pytest.mark.asyncio
    async def test_export_error_marks_run_failed(self, tmp_path) -> None:
        """Verify export error marks artifact_run as failed."""
        mock_db = _make_mock_db()
        run = ArtifactRun(id=1, run_type="export", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.get_messages_in_range = AsyncMock(side_effect=RuntimeError("DB crash"))
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        factory = _make_mock_session_factory(mock_db)
        service = ExportService(
            db_session_factory=factory,
            artifacts_dir=str(tmp_path),
            repository=mock_repo,
        )

        with pytest.raises(RuntimeError, match="DB crash"):
            await service.run_export(
                chat_id=-1001,
                thread_id=None,
                range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
                range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
                timezone_name="UTC",
                topic_slug="general",
                requested_by_user_id=None,
                trigger_message_id=1,
            )

        # Verify the run was updated to failed
        mock_repo.update_artifact_run.assert_called()
        update_kwargs = mock_repo.update_artifact_run.call_args[1]
        assert update_kwargs["status"] == "failed"
        assert "DB crash" in update_kwargs["error_message"]

    @pytest.mark.asyncio
    async def test_export_normalizer_integration(self, tmp_path) -> None:
        """Test that normalizer output feeds correctly into export."""
        # Simulate a raw Telegram update going through the normalizer
        update = _make_update_dict(text="Hello world", thread_id=42)
        normalized = normalize_message(update)
        assert normalized["chat_id"] == -1001
        assert normalized["text_content"] == "Hello world"

        # Now export with this normalized data
        mock_db = _make_mock_db()
        run = ArtifactRun(id=1, run_type="export", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.get_messages_in_range = AsyncMock(
            return_value=[_make_message(text_content=normalized["text_content"])]
        )
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        factory = _make_mock_session_factory(mock_db)
        service = ExportService(
            db_session_factory=factory,
            artifacts_dir=str(tmp_path),
            repository=mock_repo,
        )

        path, count = await service.run_export(
            chat_id=-1001,
            thread_id=42,
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
            timezone_name="UTC",
            topic_slug="general",
            requested_by_user_id=None,
            trigger_message_id=1,
        )

        with open(path) as f:
            content = f.read()
        assert "Hello world" in content
        assert count == 1
