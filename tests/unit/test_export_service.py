"""Tests for the export service."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.db.models import ArtifactRun, TelegramMessage
from app.export.export_service import ExportService


def _make_mock_db():
    """Build a mock async session."""
    db = AsyncMock()
    db.execute = AsyncMock()
    db.flush = AsyncMock()
    db.refresh = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock()
    return db


def _make_mock_session_factory(mock_db=None):
    """Create a mock async session factory."""
    if mock_db is None:
        mock_db = _make_mock_db()

    factory = MagicMock()

    async def _context_manager():
        yield mock_db

    factory.return_value.__aenter__ = AsyncMock(return_value=mock_db)
    factory.return_value.__aexit__ = AsyncMock(return_value=False)
    return factory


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


class TestExportService:
    @pytest.mark.asyncio
    async def test_export_creates_artifact_run(self, tmp_path) -> None:
        mock_db = _make_mock_db()
        # First call: create_artifact_run → returns run with id=1
        # Second call: get_messages_in_range → returns messages
        # Third call: update_artifact_run → returns updated run

        run = ArtifactRun(
            id=1,
            run_type="export",
            status="running",
            chat_id=-1001,
        )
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

        _path, count = await service.run_export(
            chat_id=-1001,
            thread_id=None,
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
            timezone_name="UTC",
            topic_slug="general",
            requested_by_user_id=999,
            trigger_message_id=42,
        )

        mock_repo.create_artifact_run.assert_awaited_once()
        create_kwargs = mock_repo.create_artifact_run.call_args[0][1]
        assert create_kwargs["run_type"] == "export"
        assert create_kwargs["status"] == "running"
        assert create_kwargs["chat_id"] == -1001
        assert count == 1

    @pytest.mark.asyncio
    async def test_export_renders_markdown(self, tmp_path) -> None:
        mock_db = _make_mock_db()
        run = ArtifactRun(id=1, run_type="export", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.get_messages_in_range = AsyncMock(
            return_value=[_make_message(text_content="Test message")]
        )
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        factory = _make_mock_session_factory(mock_db)
        service = ExportService(
            db_session_factory=factory,
            artifacts_dir=str(tmp_path),
            repository=mock_repo,
        )

        path, _count = await service.run_export(
            chat_id=-1001,
            thread_id=None,
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
            timezone_name="UTC",
            topic_slug="general",
            requested_by_user_id=None,
            trigger_message_id=1,
        )

        # Verify file was written
        import os

        assert os.path.exists(path)
        with open(path) as f:
            content = f.read()
        assert "Test message" in content
        assert "# Telegram Transcript Export" in content

    @pytest.mark.asyncio
    async def test_export_saves_to_correct_path(self, tmp_path) -> None:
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

        path, _count = await service.run_export(
            chat_id=-1001,
            thread_id=None,
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
            timezone_name="UTC",
            topic_slug="general",
            requested_by_user_id=None,
            trigger_message_id=1,
        )

        assert "general" in path
        assert path.endswith(".md")

    @pytest.mark.asyncio
    async def test_export_empty_results(self, tmp_path) -> None:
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

        _path, count = await service.run_export(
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

    @pytest.mark.asyncio
    async def test_export_error_handling(self, tmp_path) -> None:
        mock_db = _make_mock_db()
        run = ArtifactRun(id=1, run_type="export", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.get_messages_in_range = AsyncMock(side_effect=RuntimeError("DB error"))
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        factory = _make_mock_session_factory(mock_db)
        service = ExportService(
            db_session_factory=factory,
            artifacts_dir=str(tmp_path),
            repository=mock_repo,
        )

        with pytest.raises(RuntimeError, match="DB error"):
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
        assert "DB error" in update_kwargs["error_message"]
