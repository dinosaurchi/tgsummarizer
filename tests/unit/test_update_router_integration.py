"""Integration tests for the update router's command handling flow."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.db.models import ArtifactRun, TelegramMessage
from app.runtime_state import RunLock, RuntimeState
from app.telegram.topic_title_resolver import TopicTitleResolver
from app.telegram.update_router import UpdateRouter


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


def _make_mock_ingest_service():
    """Create a mock IngestService."""
    service = AsyncMock()
    service.ingest_update = AsyncMock()
    return service


def _make_mock_export_service(tmp_path, run_id=1):
    """Create a mock ExportService."""
    artifact_path = tmp_path / "export-general-20260414-120000.md"
    artifact_path.write_text("export content", encoding="utf-8")

    run = ArtifactRun(id=run_id, run_type="export", status="completed", chat_id=-1001)

    mock_repo = AsyncMock()
    mock_repo.create_artifact_run = AsyncMock(return_value=run)
    mock_repo.get_messages_in_range = AsyncMock(return_value=[_make_message()])
    mock_repo.update_artifact_run = AsyncMock(return_value=run)
    mock_repo.update_artifact_run_by_path = AsyncMock(return_value=run)

    service = MagicMock()
    service.run_export = AsyncMock(return_value=(str(artifact_path), 1))
    service.store_reply_message_id = AsyncMock()
    return service


def _make_mock_summary_orchestrator(tmp_path, run_id=1):
    """Create a mock SummaryOrchestrator."""
    artifact_path = tmp_path / "summary-general-20260414-120000.md"
    artifact_path.write_text("summary content", encoding="utf-8")

    mock_orch = MagicMock()
    mock_orch.run_summary = AsyncMock(
        return_value={
            "artifact_path": str(artifact_path),
            "message_count": 10,
            "chunk_count": 1,
            "status": "completed",
        }
    )
    mock_orch.store_reply_message_id = AsyncMock()
    return mock_orch


def _make_mock_reply_sender():
    """Create a mock ReplySender."""
    sender = MagicMock()
    typing_indicator = MagicMock()
    typing_indicator.stop = AsyncMock()
    sender.acknowledge_message = AsyncMock()
    sender.start_typing_indicator = AsyncMock(return_value=typing_indicator)
    sender.send_text_reply = AsyncMock(return_value=100)
    sender.send_export_reply = AsyncMock(return_value=101)
    sender.send_summary_reply = AsyncMock(return_value=102)
    sender.send_error_reply = AsyncMock(return_value=103)
    sender.send_already_running_reply = AsyncMock(return_value=104)
    sender.send_invalid_command_reply = AsyncMock(return_value=105)
    return sender


def _make_mock_update(message_text: str, chat_id: int = -1001, message_id: int = 42):
    """Create a mock Telegram Update."""
    update = MagicMock()
    update.update_id = 1
    update.to_dict.return_value = {
        "update_id": 1,
        "message": {
            "message_id": message_id,
            "chat": {"id": chat_id, "title": "Test Group"},
            "from": {"id": 999, "username": "alice", "first_name": "Alice"},
            "date": 1744636800,
            "text": message_text,
            "message_thread_id": None,
        },
    }
    return update


def _make_router(
    ingest_service=None,
    runtime_state=None,
    export_service=None,
    summary_orchestrator=None,
    run_lock=None,
):
    """Create an UpdateRouter with mocked dependencies."""
    router = UpdateRouter(
        ingest_service=ingest_service or _make_mock_ingest_service(),
        runtime_state=runtime_state or RuntimeState(),
        export_service=export_service,
        summary_orchestrator=summary_orchestrator,
        run_lock=run_lock,
    )
    router.set_bot_username("testbot", _make_mock_reply_sender())
    return router


class TestExportFlow:
    @pytest.mark.asyncio
    async def test_full_export_flow(self, tmp_path) -> None:
        """Test full export flow: parse → export → reply."""
        export_service = _make_mock_export_service(tmp_path)
        router = _make_router(export_service=export_service)

        update = _make_mock_update("@testbot export today")
        await router.handle_update(update, MagicMock())

        # Ingest should be called
        export_service = router.export_service
        export_service.run_export.assert_awaited_once()
        export_service.store_reply_message_id.assert_awaited_once()

        # Export reply should be sent
        router.reply_sender.send_export_reply.assert_awaited_once()
        router.reply_sender.acknowledge_message.assert_awaited_once_with(
            chat_id=-1001,
            message_id=42,
        )
        router.reply_sender.start_typing_indicator.assert_awaited_once_with(
            chat_id=-1001,
            message_thread_id=None,
        )
        indicator = router.reply_sender.start_typing_indicator.return_value
        indicator.stop.assert_awaited_once()

        # Runtime state should be updated
        assert router.runtime_state.latest_export_success_timestamp is not None

    @pytest.mark.asyncio
    async def test_export_error_sends_error_reply(self, tmp_path) -> None:
        """Test export error sends error reply."""
        mock_export = MagicMock()
        mock_export.run_export = AsyncMock(side_effect=RuntimeError("DB connection failed"))
        mock_export.store_reply_message_id = AsyncMock()

        router = _make_router(export_service=mock_export)
        update = _make_mock_update("@testbot export 2h")
        await router.handle_update(update, MagicMock())

        router.reply_sender.acknowledge_message.assert_awaited_once_with(
            chat_id=-1001,
            message_id=42,
        )
        router.reply_sender.send_error_reply.assert_awaited_once()
        call_args = router.reply_sender.send_error_reply.call_args
        assert "DB connection failed" in call_args.kwargs["error_message"]


class TestSummarizeFlow:
    @pytest.mark.asyncio
    async def test_full_summarize_flow(self, tmp_path) -> None:
        """Test full summarize flow: parse → lock → summarize → reply → unlock."""
        run_lock = RunLock()
        mock_orch = _make_mock_summary_orchestrator(tmp_path)
        router = _make_router(
            summary_orchestrator=mock_orch,
            run_lock=run_lock,
        )

        update = _make_mock_update("@testbot summarize today")
        await router.handle_update(update, MagicMock())

        # Summarize should be called
        mock_orch.run_summary.assert_awaited_once()
        mock_orch.store_reply_message_id.assert_awaited_once()

        # Summary reply should be sent
        router.reply_sender.send_summary_reply.assert_awaited_once()
        router.reply_sender.acknowledge_message.assert_awaited_once_with(
            chat_id=-1001,
            message_id=42,
        )
        router.reply_sender.start_typing_indicator.assert_awaited_once_with(
            chat_id=-1001,
            message_thread_id=None,
        )
        indicator = router.reply_sender.start_typing_indicator.return_value
        indicator.stop.assert_awaited_once()

        # Runtime state should be updated
        assert router.runtime_state.latest_summary_request_timestamp is not None
        assert router.runtime_state.latest_summary_success_timestamp is not None

        # Lock should be released
        assert not run_lock._active

    @pytest.mark.asyncio
    async def test_summarize_error_sends_error_reply(self, tmp_path) -> None:
        """Test summarize error sends error reply and releases lock."""
        run_lock = RunLock()
        mock_orch = MagicMock()
        mock_orch.run_summary = AsyncMock(side_effect=ValueError("No messages found"))
        mock_orch.store_reply_message_id = AsyncMock()

        router = _make_router(
            summary_orchestrator=mock_orch,
            run_lock=run_lock,
        )

        update = _make_mock_update("@testbot summarize today")
        await router.handle_update(update, MagicMock())

        router.reply_sender.acknowledge_message.assert_awaited_once_with(
            chat_id=-1001,
            message_id=42,
        )
        router.reply_sender.send_error_reply.assert_awaited_once()
        call_args = router.reply_sender.send_error_reply.call_args
        assert "No messages found" in call_args.kwargs["error_message"]

        # Lock should be released even on error
        assert not run_lock._active

        indicator = router.reply_sender.start_typing_indicator.return_value
        indicator.stop.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_concurrency_guard_rejects_second_summarize(self, tmp_path) -> None:
        """Test that a second summarize request is rejected while one is running."""
        run_lock = RunLock()

        # Make the first summarize hang until we signal it
        ready_event = asyncio.Event()
        continue_event = asyncio.Event()

        async def slow_summarize(**kwargs):
            ready_event.set()
            await continue_event.wait()
            return {
                "artifact_path": str(tmp_path / "summary.md"),
                "message_count": 5,
                "chunk_count": 1,
                "status": "completed",
            }

        mock_orch = MagicMock()
        mock_orch.run_summary = AsyncMock(side_effect=slow_summarize)
        mock_orch.store_reply_message_id = AsyncMock()

        router = _make_router(
            summary_orchestrator=mock_orch,
            run_lock=run_lock,
        )

        update = _make_mock_update("@testbot summarize today")

        # Start first summarize (it will block)
        task1 = asyncio.create_task(router.handle_update(update, MagicMock()))
        await ready_event.wait()

        # Now try a second one — should get rejected
        await router.handle_update(update, MagicMock())

        # The second request should have received an "already running" reply
        router.reply_sender.send_already_running_reply.assert_awaited_once()
        router.reply_sender.acknowledge_message.assert_any_await(
            chat_id=-1001,
            message_id=42,
        )
        assert router.reply_sender.acknowledge_message.await_count == 2
        router.reply_sender.start_typing_indicator.assert_awaited_once_with(
            chat_id=-1001,
            message_thread_id=None,
        )

        # Let the first one complete
        continue_event.set()
        await task1


class TestInvalidCommand:
    @pytest.mark.asyncio
    async def test_invalid_command_sends_help(self) -> None:
        """Test that invalid commands send the help text."""
        router = _make_router()
        update = _make_mock_update("@testbot badcommand today")
        await router.handle_update(update, MagicMock())

        router.reply_sender.acknowledge_message.assert_awaited_once_with(
            chat_id=-1001,
            message_id=42,
        )
        router.reply_sender.send_invalid_command_reply.assert_awaited_once()
        call_args = router.reply_sender.send_invalid_command_reply.call_args
        assert call_args.kwargs["bot_username"] == "testbot"

    @pytest.mark.asyncio
    async def test_partial_command_sends_help(self) -> None:
        """Test that partial commands (missing range) send the help text."""
        router = _make_router()
        update = _make_mock_update("@testbot summarize")
        await router.handle_update(update, MagicMock())

        router.reply_sender.send_invalid_command_reply.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_non_command_ignored(self) -> None:
        """Test that non-command messages are ignored."""
        router = _make_router()
        update = _make_mock_update("just a regular message")
        await router.handle_update(update, MagicMock())

        # No reply should be sent for non-commands
        router.reply_sender.send_export_reply.assert_not_awaited()
        router.reply_sender.send_summary_reply.assert_not_awaited()
        router.reply_sender.send_error_reply.assert_not_awaited()
        router.reply_sender.send_invalid_command_reply.assert_not_awaited()


class TestRuntimeStateUpdates:
    @pytest.mark.asyncio
    async def test_export_updates_runtime_state(self, tmp_path) -> None:
        """Test that successful export updates latest_export_success_timestamp."""
        state = RuntimeState()
        export_service = _make_mock_export_service(tmp_path)
        router = _make_router(runtime_state=state, export_service=export_service)

        assert state.latest_export_success_timestamp is None

        update = _make_mock_update("@testbot export today")
        await router.handle_update(update, MagicMock())

        assert state.latest_export_success_timestamp is not None

    @pytest.mark.asyncio
    async def test_summarize_updates_runtime_state(self, tmp_path) -> None:
        """Test that successful summarize updates both request and success timestamps."""
        state = RuntimeState()
        mock_orch = _make_mock_summary_orchestrator(tmp_path)
        router = _make_router(runtime_state=state, summary_orchestrator=mock_orch)

        assert state.latest_summary_request_timestamp is None
        assert state.latest_summary_success_timestamp is None

        update = _make_mock_update("@testbot summarize today")
        await router.handle_update(update, MagicMock())

        assert state.latest_summary_request_timestamp is not None
        assert state.latest_summary_success_timestamp is not None


class TestTopicTitleEnrichment:
    @pytest.mark.asyncio
    async def test_topic_title_resolved_from_api(self, tmp_path) -> None:
        """Test that a thread-N slug gets replaced with the real topic name."""
        mock_orch = _make_mock_summary_orchestrator(tmp_path)
        resolver = TopicTitleResolver()

        reply_sender = _make_mock_reply_sender()
        topic_mock = MagicMock()
        topic_mock.name = "Backend Bugs"
        reply_sender.bot.get_forum_topic_info = AsyncMock(return_value=topic_mock)

        router = _make_router(summary_orchestrator=mock_orch)
        router.reply_sender = reply_sender
        router.topic_title_resolver = resolver

        update = MagicMock()
        update.update_id = 1
        update.to_dict.return_value = {
            "update_id": 1,
            "message": {
                "message_id": 42,
                "chat": {"id": -1001, "title": "Test Group"},
                "from": {"id": 999, "username": "alice", "first_name": "Alice"},
                "date": 1744636800,
                "text": "@testbot summarize today",
                "message_thread_id": 7,
            },
        }

        await router.handle_update(update, MagicMock())

        mock_orch.run_summary.assert_awaited_once()
        call_kwargs = mock_orch.run_summary.call_args[1]
        assert call_kwargs["topic_slug"] == "backend-bugs"

    @pytest.mark.asyncio
    async def test_topic_title_uses_cache(self, tmp_path) -> None:
        """Test that cached topic titles are used without API call."""
        mock_orch = _make_mock_summary_orchestrator(tmp_path)
        resolver = TopicTitleResolver()
        resolver.put(chat_id=-1001, thread_id=7, title="General Discussion")

        reply_sender = _make_mock_reply_sender()
        reply_sender.bot.get_forum_topic_info = AsyncMock()

        router = _make_router(summary_orchestrator=mock_orch)
        router.reply_sender = reply_sender
        router.topic_title_resolver = resolver

        update = MagicMock()
        update.update_id = 1
        update.to_dict.return_value = {
            "update_id": 1,
            "message": {
                "message_id": 42,
                "chat": {"id": -1001, "title": "Test Group"},
                "from": {"id": 999, "username": "alice", "first_name": "Alice"},
                "date": 1744636800,
                "text": "@testbot summarize today",
                "message_thread_id": 7,
            },
        }

        await router.handle_update(update, MagicMock())

        mock_orch.run_summary.assert_awaited_once()
        call_kwargs = mock_orch.run_summary.call_args[1]
        assert call_kwargs["topic_slug"] == "general-discussion"
        reply_sender.bot.get_forum_topic_info.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_no_enrichment_when_already_has_title(self, tmp_path) -> None:
        """Test that topics with real titles are not enriched."""
        mock_orch = _make_mock_summary_orchestrator(tmp_path)
        resolver = TopicTitleResolver()

        reply_sender = _make_mock_reply_sender()
        reply_sender.bot.get_forum_topic_info = AsyncMock()

        router = _make_router(summary_orchestrator=mock_orch)
        router.reply_sender = reply_sender
        router.topic_title_resolver = resolver

        update = MagicMock()
        update.update_id = 1
        update.to_dict.return_value = {
            "update_id": 1,
            "message": {
                "message_id": 42,
                "chat": {"id": -1001, "title": "Test Group"},
                "from": {"id": 999, "username": "alice", "first_name": "Alice"},
                "date": 1744636800,
                "text": "@testbot summarize today",
                "message_thread_id": 7,
                "thread_title": "Existing Topic",
            },
        }

        await router.handle_update(update, MagicMock())

        mock_orch.run_summary.assert_awaited_once()
        call_kwargs = mock_orch.run_summary.call_args[1]
        assert call_kwargs["topic_slug"] == "existing-topic"
        reply_sender.bot.get_forum_topic_info.assert_not_awaited()
