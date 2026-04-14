"""Tests for the summary orchestrator."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.db.models import ArtifactRun, TelegramMessage
from app.opencode.errors import OpenCodeUnavailableError
from app.runtime_state import RuntimeState
from app.summary.orchestration import SummaryOrchestrator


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
    text_content: str = "Hello",
    ts: datetime | None = None,
) -> TelegramMessage:
    return TelegramMessage(
        id=1,
        chat_id=-1001,
        message_id=message_id,
        from_display_name=from_display_name,
        from_username="alice",
        text_content=text_content,
        has_media=False,
        media_kind=None,
        media_filename=None,
        telegram_created_at=ts or datetime(2026, 4, 14, 12, 0, tzinfo=UTC),
    )


def _make_orchestrator(
    mock_repo,
    mock_opencode_runner,
    mock_result_parser,
    tmp_path,
    runtime_state=None,
) -> SummaryOrchestrator:
    """Create a SummaryOrchestrator with mocked dependencies."""
    from app.export.transcript_renderer import TranscriptRenderer
    from app.opencode.prompt_builder import PromptBuilder
    from app.summary.artifact_writer import ArtifactWriter
    from app.summary.chunk_planner import ChunkPlanner

    factory = _make_mock_session_factory()

    return SummaryOrchestrator(
        db_session_factory=factory,
        repository=mock_repo,
        opencode_runner=mock_opencode_runner,
        result_parser=mock_result_parser,
        prompt_builder=PromptBuilder(),
        chunk_planner=ChunkPlanner(default_batch_size=200),
        transcript_renderer=TranscriptRenderer(),
        artifact_writer=ArtifactWriter(str(tmp_path)),
        runtime_state=runtime_state or RuntimeState(),
    )


class TestSummaryOrchestrator:
    @pytest.mark.asyncio
    async def test_single_chunk_summary(self, tmp_path) -> None:
        """Test single-chunk summary (no merge needed)."""
        run = ArtifactRun(id=1, run_type="summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.count_messages_in_range = AsyncMock(return_value=10)
        mock_repo.get_messages_in_range = AsyncMock(
            return_value=[_make_message(text_content="Test message")]
        )
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        mock_runner = AsyncMock()
        mock_runner.run = AsyncMock(return_value='{"text": "Summary content"}')

        mock_parser = MagicMock()
        mock_parser.parse = MagicMock(return_value="Summary content")

        state = RuntimeState()
        orch = _make_orchestrator(mock_repo, mock_runner, mock_parser, tmp_path, state)

        result = await orch.run_summary(
            chat_id=-1001,
            thread_id=None,
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
            timezone_name="UTC",
            topic_slug="general",
            requested_by_user_id=999,
            trigger_message_id=42,
        )

        assert result["status"] == "completed"
        assert result["message_count"] == 10
        assert result["chunk_count"] == 1
        assert result["artifact_path"].endswith(".md")
        assert state.latest_summary_success_timestamp is not None
        mock_runner.run.assert_awaited_once()  # Only one call, no merge

    @pytest.mark.asyncio
    async def test_multi_chunk_summary_with_merge(self, tmp_path) -> None:
        """Test multi-chunk summary triggers merge."""
        run = ArtifactRun(id=1, run_type="summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.count_messages_in_range = AsyncMock(return_value=250)
        mock_repo.get_messages_in_range = AsyncMock(
            return_value=[_make_message(text_content="Test")]
        )
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        call_count = [0]

        async def mock_run(prompt):
            call_count[0] += 1
            if call_count[0] <= 2:
                return '{"text": "Chunk summary"}'
            return '{"text": "Merged summary"}'

        mock_runner = AsyncMock()
        mock_runner.run = AsyncMock(side_effect=mock_run)

        mock_parser = MagicMock()
        mock_parser.parse = MagicMock(return_value="Parsed summary")

        state = RuntimeState()
        orch = _make_orchestrator(mock_repo, mock_runner, mock_parser, tmp_path, state)

        result = await orch.run_summary(
            chat_id=-1001,
            thread_id=None,
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
            timezone_name="UTC",
            topic_slug="general",
            requested_by_user_id=None,
            trigger_message_id=1,
        )

        assert result["chunk_count"] == 2
        # 2 chunk calls + 1 merge call = 3
        assert mock_runner.run.await_count == 3

    @pytest.mark.asyncio
    async def test_zero_messages_raises_error(self, tmp_path) -> None:
        """Test zero messages raises ValueError."""
        run = ArtifactRun(id=1, run_type="summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.count_messages_in_range = AsyncMock(return_value=0)
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        mock_runner = AsyncMock()
        mock_parser = MagicMock()

        state = RuntimeState()
        orch = _make_orchestrator(mock_repo, mock_runner, mock_parser, tmp_path, state)

        with pytest.raises(ValueError, match="No messages found"):
            await orch.run_summary(
                chat_id=-1001,
                thread_id=None,
                range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
                range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
                timezone_name="UTC",
                topic_slug="general",
                requested_by_user_id=None,
                trigger_message_id=1,
            )

        # Verify run was marked as failed
        mock_repo.update_artifact_run.assert_called()
        update_kwargs = mock_repo.update_artifact_run.call_args[1]
        assert update_kwargs["status"] == "failed"

    @pytest.mark.asyncio
    async def test_opencode_unavailable_raises_error(self, tmp_path) -> None:
        """Test OpenCode unavailable raises error, no fallback."""
        run = ArtifactRun(id=1, run_type="summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.count_messages_in_range = AsyncMock(return_value=10)
        mock_repo.get_messages_in_range = AsyncMock(return_value=[_make_message()])
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        mock_runner = AsyncMock()
        mock_runner.run = AsyncMock(side_effect=OpenCodeUnavailableError("OpenCode not available"))

        mock_parser = MagicMock()

        state = RuntimeState()
        orch = _make_orchestrator(mock_repo, mock_runner, mock_parser, tmp_path, state)

        with pytest.raises(OpenCodeUnavailableError):
            await orch.run_summary(
                chat_id=-1001,
                thread_id=None,
                range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
                range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
                timezone_name="UTC",
                topic_slug="general",
                requested_by_user_id=None,
                trigger_message_id=1,
            )

        # Verify run was marked as failed
        mock_repo.update_artifact_run.assert_called()
        update_kwargs = mock_repo.update_artifact_run.call_args[1]
        assert update_kwargs["status"] == "failed"
        assert "OpenCode" in update_kwargs["error_message"]
        # Verify runtime state was updated
        assert state.last_opencode_error is not None

    @pytest.mark.asyncio
    async def test_artifact_run_status_transitions(self, tmp_path) -> None:
        """Test artifact_run goes from running to completed."""
        run = ArtifactRun(id=1, run_type="summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.count_messages_in_range = AsyncMock(return_value=5)
        mock_repo.get_messages_in_range = AsyncMock(return_value=[_make_message()])
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        mock_runner = AsyncMock()
        mock_runner.run = AsyncMock(return_value='{"text": "Summary"}')

        mock_parser = MagicMock()
        mock_parser.parse = MagicMock(return_value="Summary")

        state = RuntimeState()
        orch = _make_orchestrator(mock_repo, mock_runner, mock_parser, tmp_path, state)

        await orch.run_summary(
            chat_id=-1001,
            thread_id=None,
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
            timezone_name="UTC",
            topic_slug="general",
            requested_by_user_id=None,
            trigger_message_id=1,
        )

        # Check create was called with status=running
        create_kwargs = mock_repo.create_artifact_run.call_args[0][1]
        assert create_kwargs["status"] == "running"
        assert create_kwargs["run_type"] == "summary"

        # Check update was called with status=completed
        update_kwargs = mock_repo.update_artifact_run.call_args[1]
        assert update_kwargs["status"] == "completed"

    @pytest.mark.asyncio
    async def test_summary_file_written(self, tmp_path) -> None:
        """Test summary file is actually written to disk."""
        run = ArtifactRun(id=1, run_type="summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.count_messages_in_range = AsyncMock(return_value=3)
        mock_repo.get_messages_in_range = AsyncMock(return_value=[_make_message()])
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        mock_runner = AsyncMock()
        mock_runner.run = AsyncMock(return_value='{"text": "Final summary content"}')

        mock_parser = MagicMock()
        mock_parser.parse = MagicMock(return_value="Final summary content")

        state = RuntimeState()
        orch = _make_orchestrator(mock_repo, mock_runner, mock_parser, tmp_path, state)

        result = await orch.run_summary(
            chat_id=-1001,
            thread_id=None,
            range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
            range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
            timezone_name="UTC",
            topic_slug="general",
            requested_by_user_id=None,
            trigger_message_id=1,
        )

        import os

        assert os.path.exists(result["artifact_path"])
        with open(result["artifact_path"]) as f:
            content = f.read()
        assert "Final summary content" in content
