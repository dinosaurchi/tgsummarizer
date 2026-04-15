"""End-to-end summarize flow tests (mocked OpenCode).

Tests the full pipeline:
  command parse → scope resolve → range resolve → count → chunk plan
  → export chunks → summarize → merge → save → reply
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.db.models import ArtifactRun, TelegramMessage
from app.runtime_state import RuntimeState
from app.summary.orchestration import SummaryOrchestrator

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
    batch_size: int = 200,
) -> SummaryOrchestrator:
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
        chunk_planner=ChunkPlanner(default_batch_size=batch_size),
        transcript_renderer=TranscriptRenderer(),
        artifact_writer=ArtifactWriter(str(tmp_path)),
        runtime_state=runtime_state or RuntimeState(),
    )


# ── Tests ────────────────────────────────────────────────────────────────


class TestSummarizeE2ESingleChunk:
    """End-to-end summarize with single chunk (no merge)."""

    @pytest.mark.asyncio
    async def test_single_chunk_path(self, tmp_path) -> None:
        """Test single-chunk summary: no merge call needed."""
        run = ArtifactRun(id=1, run_type="summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.count_messages_in_range = AsyncMock(return_value=50)
        mock_repo.get_messages_in_range = AsyncMock(
            return_value=[_make_message(text_content="Test message")]
        )
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        mock_runner = AsyncMock()
        mock_runner.run = AsyncMock(return_value='{"text": "Chunk summary"}')

        mock_parser = MagicMock()
        mock_parser.parse = MagicMock(return_value="Chunk summary")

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
        assert result["message_count"] == 50
        assert result["chunk_count"] == 1
        assert result["artifact_path"].endswith(".md")

        # Only one OpenCode call (no merge)
        assert mock_runner.run.await_count == 1

        # Verify the file was written
        import os

        assert os.path.exists(result["artifact_path"])
        with open(result["artifact_path"]) as f:
            assert "Chunk summary" in f.read()

        # Runtime state updated
        assert state.latest_summary_success_timestamp is not None


class TestSummarizeE2EMultiChunk:
    """End-to-end summarize with multi-chunk merge."""

    @pytest.mark.asyncio
    async def test_multi_chunk_merge_path(self, tmp_path) -> None:
        """Test multi-chunk summary triggers merge."""
        run = ArtifactRun(id=1, run_type="summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.count_messages_in_range = AsyncMock(return_value=300)
        mock_repo.get_messages_in_range = AsyncMock(
            return_value=[_make_message(text_content="Test")]
        )
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        call_count = [0]

        async def mock_run(prompt):
            call_count[0] += 1
            if call_count[0] <= 2:
                return '{"text": "Chunk summary"}'
            return '{"text": "Merged final summary"}'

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
        assert result["status"] == "completed"

    @pytest.mark.asyncio
    async def test_many_chunks_with_small_batch(self, tmp_path) -> None:
        """Test with very small batch size to create many chunks."""
        run = ArtifactRun(id=1, run_type="summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.count_messages_in_range = AsyncMock(return_value=10)
        mock_repo.get_messages_in_range = AsyncMock(
            return_value=[_make_message(text_content="Test")]
        )
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        call_count = [0]

        async def mock_run(prompt):
            call_count[0] += 1
            if call_count[0] <= 5:
                return '{"text": "Chunk"}'
            return '{"text": "Merged"}'

        mock_runner = AsyncMock()
        mock_runner.run = AsyncMock(side_effect=mock_run)

        mock_parser = MagicMock()
        mock_parser.parse = MagicMock(return_value="Parsed")

        state = RuntimeState()
        orch = _make_orchestrator(
            mock_repo, mock_runner, mock_parser, tmp_path, state, batch_size=2
        )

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

        assert result["chunk_count"] == 5
        # 5 chunk calls + 1 merge call = 6
        assert mock_runner.run.await_count == 6


class TestSummarizeE2ELifecycle:
    """Test artifact_run and summary_chunks lifecycle."""

    @pytest.mark.asyncio
    async def test_artifact_run_running_to_completed(self, tmp_path) -> None:
        """Verify artifact_run transitions running → completed."""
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

        # Verify create
        create_kwargs = mock_repo.create_artifact_run.call_args[0][1]
        assert create_kwargs["status"] == "running"
        assert create_kwargs["run_type"] == "summary"
        assert create_kwargs["chat_id"] == -1001

        # Verify update to completed
        update_kwargs = mock_repo.update_artifact_run.call_args[1]
        assert update_kwargs["status"] == "completed"
        assert "artifact_path" in update_kwargs
        assert "completed_at" in update_kwargs

    @pytest.mark.asyncio
    async def test_artifact_run_failed_on_error(self, tmp_path) -> None:
        """Verify artifact_run marked failed on OpenCode error."""
        from app.opencode.errors import OpenCodeUnavailableError

        run = ArtifactRun(id=1, run_type="summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.count_messages_in_range = AsyncMock(return_value=5)
        mock_repo.get_messages_in_range = AsyncMock(return_value=[_make_message()])
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        mock_runner = AsyncMock()
        mock_runner.run = AsyncMock(side_effect=OpenCodeUnavailableError("binary not found"))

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

        update_kwargs = mock_repo.update_artifact_run.call_args[1]
        assert update_kwargs["status"] == "failed"
        assert "binary not found" in update_kwargs["error_message"]
        assert state.last_opencode_error == "binary not found"

    @pytest.mark.asyncio
    async def test_zero_messages_fails_immediately(self, tmp_path) -> None:
        """Zero messages should fail before any OpenCode calls."""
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

        # No OpenCode calls should have been made
        mock_runner.run.assert_not_awaited()

        # Run should be marked as failed
        update_kwargs = mock_repo.update_artifact_run.call_args[1]
        assert update_kwargs["status"] == "failed"

    @pytest.mark.asyncio
    async def test_runtime_state_updated_on_success(self, tmp_path) -> None:
        """Verify runtime state timestamps are updated on success."""
        run = ArtifactRun(id=1, run_type="summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.count_messages_in_range = AsyncMock(return_value=3)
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

        assert state.latest_summary_success_timestamp is not None
        assert state.last_opencode_error is None

    @pytest.mark.asyncio
    async def test_store_reply_message_id(self, tmp_path) -> None:
        """Verify store_reply_message_id works."""
        run = ArtifactRun(id=1, run_type="summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.count_messages_in_range = AsyncMock(return_value=3)
        mock_repo.get_messages_in_range = AsyncMock(return_value=[_make_message()])
        mock_repo.update_artifact_run = AsyncMock(return_value=run)
        mock_repo.update_artifact_run_by_path = AsyncMock(return_value=run)

        mock_runner = AsyncMock()
        mock_runner.run = AsyncMock(return_value='{"text": "Summary"}')

        mock_parser = MagicMock()
        mock_parser.parse = MagicMock(return_value="Summary")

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

        await orch.store_reply_message_id(
            artifact_path=result["artifact_path"],
            reply_message_id=555,
        )

        mock_repo.update_artifact_run_by_path.assert_called_once()
        call_kwargs = mock_repo.update_artifact_run_by_path.call_args[1]
        assert call_kwargs["reply_message_id"] == 555


class TestAttachmentSummary:
    """Tests for run_attachment_summary method."""

    @pytest.mark.asyncio
    async def test_attachment_summary_creates_artifact_run_with_correct_type(
        self, tmp_path
    ) -> None:
        """Verify artifact_run is created with run_type='attachment_summary'."""
        run = ArtifactRun(id=1, run_type="attachment_summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        mock_runner = AsyncMock()
        mock_runner.run = AsyncMock(return_value='{"text": "Attachment summary"}')

        mock_parser = MagicMock()
        mock_parser.parse = MagicMock(return_value="Attachment summary")

        orch = _make_orchestrator(mock_repo, mock_runner, mock_parser, tmp_path)

        await orch.run_attachment_summary(
            extracted_text="This is some attachment text.",
            filename="document.pdf",
            mime_type="application/pdf",
            chat_id=-1001,
            thread_id=None,
            topic_slug="general",
            requested_by_user_id=999,
            trigger_message_id=42,
        )

        create_kwargs = mock_repo.create_artifact_run.call_args[0][1]
        assert create_kwargs["run_type"] == "attachment_summary"

    @pytest.mark.asyncio
    async def test_attachment_summary_calls_opencode_once(self, tmp_path) -> None:
        """No chunking/merging needed - OpenCode should be called exactly once."""
        run = ArtifactRun(id=1, run_type="attachment_summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        mock_runner = AsyncMock()
        mock_runner.run = AsyncMock(return_value='{"text": "Summary"}')

        mock_parser = MagicMock()
        mock_parser.parse = MagicMock(return_value="Summary")

        orch = _make_orchestrator(mock_repo, mock_runner, mock_parser, tmp_path)

        await orch.run_attachment_summary(
            extracted_text="Attachment text here.",
            filename=None,
            mime_type=None,
            chat_id=-1001,
            thread_id=None,
            topic_slug="general",
            requested_by_user_id=None,
            trigger_message_id=1,
        )

        assert mock_runner.run.await_count == 1

    @pytest.mark.asyncio
    async def test_attachment_summary_writes_correct_artifact(self, tmp_path) -> None:
        """File name starts with summary-attachment-."""
        run = ArtifactRun(id=1, run_type="attachment_summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        mock_runner = AsyncMock()
        mock_runner.run = AsyncMock(return_value='{"text": "Attachment summary content"}')

        mock_parser = MagicMock()
        mock_parser.parse = MagicMock(return_value="Attachment summary content")

        orch = _make_orchestrator(mock_repo, mock_runner, mock_parser, tmp_path)

        result = await orch.run_attachment_summary(
            extracted_text="Some attachment content.",
            filename="file.txt",
            mime_type="text/plain",
            chat_id=-1001,
            thread_id=None,
            topic_slug="general",
            requested_by_user_id=None,
            trigger_message_id=1,
        )

        import os

        assert os.path.basename(result["artifact_path"]).startswith("summary-attachment-")
        assert os.path.exists(result["artifact_path"])

    @pytest.mark.asyncio
    async def test_attachment_summary_marks_completed_on_success(self, tmp_path) -> None:
        """artifact_run.status == 'completed' after successful summary."""
        run = ArtifactRun(id=1, run_type="attachment_summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        mock_runner = AsyncMock()
        mock_runner.run = AsyncMock(return_value='{"text": "Summary"}')

        mock_parser = MagicMock()
        mock_parser.parse = MagicMock(return_value="Summary")

        orch = _make_orchestrator(mock_repo, mock_runner, mock_parser, tmp_path)

        await orch.run_attachment_summary(
            extracted_text="Attachment text.",
            filename=None,
            mime_type=None,
            chat_id=-1001,
            thread_id=None,
            topic_slug="general",
            requested_by_user_id=None,
            trigger_message_id=1,
        )

        update_kwargs = mock_repo.update_artifact_run.call_args[1]
        assert update_kwargs["status"] == "completed"
        assert "artifact_path" in update_kwargs

    @pytest.mark.asyncio
    async def test_attachment_summary_marks_failed_on_opencode_error(self, tmp_path) -> None:
        """artifact_run.status == 'failed' when OpenCode raises an error."""
        from app.opencode.errors import OpenCodeUnavailableError

        run = ArtifactRun(id=1, run_type="attachment_summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        mock_runner = AsyncMock()
        mock_runner.run = AsyncMock(side_effect=OpenCodeUnavailableError("binary not found"))

        mock_parser = MagicMock()

        orch = _make_orchestrator(mock_repo, mock_runner, mock_parser, tmp_path)

        with pytest.raises(OpenCodeUnavailableError):
            await orch.run_attachment_summary(
                extracted_text="Attachment text.",
                filename=None,
                mime_type=None,
                chat_id=-1001,
                thread_id=None,
                topic_slug="general",
                requested_by_user_id=None,
                trigger_message_id=1,
            )

        update_kwargs = mock_repo.update_artifact_run.call_args[1]
        assert update_kwargs["status"] == "failed"
        assert "binary not found" in update_kwargs["error_message"]

    @pytest.mark.asyncio
    async def test_attachment_summary_empty_text_fails_gracefully(self, tmp_path) -> None:
        """Empty extracted text → ValueError before OpenCode call."""
        run = ArtifactRun(id=1, run_type="attachment_summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        mock_runner = AsyncMock()
        mock_parser = MagicMock()

        orch = _make_orchestrator(mock_repo, mock_runner, mock_parser, tmp_path)

        with pytest.raises(ValueError, match="empty"):
            await orch.run_attachment_summary(
                extracted_text="",
                filename=None,
                mime_type=None,
                chat_id=-1001,
                thread_id=None,
                topic_slug="general",
                requested_by_user_id=None,
                trigger_message_id=1,
            )

        mock_runner.run.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_attachment_summary_rejects_too_long_text(self, tmp_path) -> None:
        """If extracted text > 500,000 chars, raise ValueError with helpful message."""
        run = ArtifactRun(id=1, run_type="attachment_summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        mock_runner = AsyncMock()
        mock_parser = MagicMock()

        orch = _make_orchestrator(mock_repo, mock_runner, mock_parser, tmp_path)

        long_text = "x" * 500_001

        with pytest.raises(ValueError, match="500,000"):
            await orch.run_attachment_summary(
                extracted_text=long_text,
                filename=None,
                mime_type=None,
                chat_id=-1001,
                thread_id=None,
                topic_slug="general",
                requested_by_user_id=None,
                trigger_message_id=1,
            )

        mock_runner.run.assert_not_awaited()


class TestTextMessageSummary:
    """Tests for run_text_message_summary method."""

    @pytest.mark.asyncio
    async def test_text_message_summary_creates_artifact_run_with_correct_type(
        self, tmp_path
    ) -> None:
        """Verify artifact_run is created with run_type='text_message_summary'."""
        run = ArtifactRun(id=1, run_type="text_message_summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        mock_runner = AsyncMock()
        mock_runner.run = AsyncMock(return_value='{"text": "Message summary"}')

        mock_parser = MagicMock()
        mock_parser.parse = MagicMock(return_value="Message summary")

        orch = _make_orchestrator(mock_repo, mock_runner, mock_parser, tmp_path)

        await orch.run_text_message_summary(
            message_text="This is a message to summarize.",
            sender_name="Bob",
            chat_id=-1001,
            thread_id=None,
            topic_slug="general",
            requested_by_user_id=999,
            trigger_message_id=42,
        )

        create_kwargs = mock_repo.create_artifact_run.call_args[0][1]
        assert create_kwargs["run_type"] == "text_message_summary"

    @pytest.mark.asyncio
    async def test_text_message_summary_calls_opencode_once(self, tmp_path) -> None:
        """No chunking/merging needed - OpenCode should be called exactly once."""
        run = ArtifactRun(id=1, run_type="text_message_summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        mock_runner = AsyncMock()
        mock_runner.run = AsyncMock(return_value='{"text": "Summary"}')

        mock_parser = MagicMock()
        mock_parser.parse = MagicMock(return_value="Summary")

        orch = _make_orchestrator(mock_repo, mock_runner, mock_parser, tmp_path)

        await orch.run_text_message_summary(
            message_text="Message text here.",
            sender_name=None,
            chat_id=-1001,
            thread_id=None,
            topic_slug="general",
            requested_by_user_id=None,
            trigger_message_id=1,
        )

        assert mock_runner.run.await_count == 1

    @pytest.mark.asyncio
    async def test_text_message_summary_writes_correct_artifact(self, tmp_path) -> None:
        """File name starts with summary-textmsg-."""
        run = ArtifactRun(id=1, run_type="text_message_summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        mock_runner = AsyncMock()
        mock_runner.run = AsyncMock(return_value='{"text": "Message summary content"}')

        mock_parser = MagicMock()
        mock_parser.parse = MagicMock(return_value="Message summary content")

        orch = _make_orchestrator(mock_repo, mock_runner, mock_parser, tmp_path)

        result = await orch.run_text_message_summary(
            message_text="Some message content.",
            sender_name="Alice",
            chat_id=-1001,
            thread_id=None,
            topic_slug="general",
            requested_by_user_id=None,
            trigger_message_id=1,
        )

        import os

        assert os.path.basename(result["artifact_path"]).startswith("summary-textmsg-")
        assert os.path.exists(result["artifact_path"])

    @pytest.mark.asyncio
    async def test_text_message_summary_marks_completed_on_success(self, tmp_path) -> None:
        """artifact_run.status == 'completed' after successful summary."""
        run = ArtifactRun(id=1, run_type="text_message_summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        mock_runner = AsyncMock()
        mock_runner.run = AsyncMock(return_value='{"text": "Summary"}')

        mock_parser = MagicMock()
        mock_parser.parse = MagicMock(return_value="Summary")

        orch = _make_orchestrator(mock_repo, mock_runner, mock_parser, tmp_path)

        await orch.run_text_message_summary(
            message_text="Message text.",
            sender_name=None,
            chat_id=-1001,
            thread_id=None,
            topic_slug="general",
            requested_by_user_id=None,
            trigger_message_id=1,
        )

        update_kwargs = mock_repo.update_artifact_run.call_args[1]
        assert update_kwargs["status"] == "completed"
        assert "artifact_path" in update_kwargs

    @pytest.mark.asyncio
    async def test_text_message_summary_empty_text_fails_gracefully(self, tmp_path) -> None:
        """Empty message text → ValueError before OpenCode call."""
        run = ArtifactRun(id=1, run_type="text_message_summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        mock_runner = AsyncMock()
        mock_parser = MagicMock()

        orch = _make_orchestrator(mock_repo, mock_runner, mock_parser, tmp_path)

        with pytest.raises(ValueError, match="empty"):
            await orch.run_text_message_summary(
                message_text="",
                sender_name=None,
                chat_id=-1001,
                thread_id=None,
                topic_slug="general",
                requested_by_user_id=None,
                trigger_message_id=1,
            )

        mock_runner.run.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_text_message_summary_too_long_text_fails_gracefully(self, tmp_path) -> None:
        """If message text > 500,000 chars, raise ValueError with helpful message."""
        run = ArtifactRun(id=1, run_type="text_message_summary", status="running", chat_id=-1001)
        mock_repo = AsyncMock()
        mock_repo.create_artifact_run = AsyncMock(return_value=run)
        mock_repo.update_artifact_run = AsyncMock(return_value=run)

        mock_runner = AsyncMock()
        mock_parser = MagicMock()

        orch = _make_orchestrator(mock_repo, mock_runner, mock_parser, tmp_path)

        long_text = "x" * 500_001

        with pytest.raises(ValueError, match="500,000"):
            await orch.run_text_message_summary(
                message_text=long_text,
                sender_name=None,
                chat_id=-1001,
                thread_id=None,
                topic_slug="general",
                requested_by_user_id=None,
                trigger_message_id=1,
            )

        mock_runner.run.assert_not_awaited()
