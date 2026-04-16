"""Unit tests for the UpdateRouter attachment summary functionality."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.runtime_state import RunLock, RuntimeState
from app.telegram.update_router import UpdateRouter

# ---------------------------------------------------------------------------
# Helper factories
# ---------------------------------------------------------------------------


def _make_mock_ingest_service():
    service = AsyncMock()
    service.ingest_update = AsyncMock()
    return service


def _make_mock_reply_sender():
    sender = MagicMock()
    typing_indicator = MagicMock()
    typing_indicator.stop = AsyncMock()
    sender.acknowledge_message = AsyncMock()
    sender.start_typing_indicator = AsyncMock(return_value=typing_indicator)
    sender.send_text_reply = AsyncMock(return_value=100)
    sender.send_export_reply = AsyncMock(return_value=101)
    sender.send_summary_reply = AsyncMock(return_value=102)
    sender.send_attachment_summary_reply = AsyncMock(return_value=103)
    sender.send_text_message_summary_reply = AsyncMock(return_value=108)
    sender.send_attachment_unsupported_reply = AsyncMock(return_value=104)
    sender.send_error_reply = AsyncMock(return_value=105)
    sender.send_already_running_reply = AsyncMock(return_value=106)
    sender.send_invalid_command_reply = AsyncMock(return_value=107)
    return sender


def _make_mock_attachment_processor(tmp_path=None):
    processor = MagicMock()
    processor.process = AsyncMock(return_value="extracted text from attachment")
    return processor


def _make_mock_summary_orchestrator(tmp_path=None):
    orch = MagicMock()
    orch.run_attachment_summary = AsyncMock(
        return_value={
            "artifact_path": str(tmp_path / "attachment_summary.md")
            if tmp_path
            else "/tmp/attachment_summary.md",
            "status": "completed",
        }
    )
    orch.run_summary = AsyncMock(
        return_value={
            "artifact_path": str(tmp_path / "summary.md") if tmp_path else "/tmp/summary.md",
            "message_count": 10,
            "chunk_count": 1,
            "status": "completed",
        }
    )
    orch.run_text_message_summary = AsyncMock(
        return_value={
            "artifact_path": str(tmp_path / "text_summary.md")
            if tmp_path
            else "/tmp/text_summary.md",
            "status": "completed",
        }
    )
    orch.store_reply_message_id = AsyncMock()
    return orch


def _make_mock_run_lock():
    run_lock = MagicMock(spec=RunLock)
    run_lock.acquire = MagicMock(return_value=True)
    run_lock.release = MagicMock()
    return run_lock


def _make_update_dict(
    message_text: str,
    message_id: int = 42,
    chat_id: int = -1001,
    reply_to_message: dict | None = None,
):
    """Build a minimal update dict for testing."""
    msg = {
        "message_id": message_id,
        "chat": {"id": chat_id, "title": "Test Group"},
        "from": {"id": 999, "username": "alice", "first_name": "Alice"},
        "date": 1744636800,
        "text": message_text,
        "message_thread_id": None,
    }
    if reply_to_message is not None:
        msg["reply_to_message"] = reply_to_message
    return {
        "update_id": 1,
        "message": msg,
    }


def _make_photo_reply(file_id: str = "photo_file_id_123"):
    """Build a reply_to_message dict for a photo."""
    return {
        "message_id": 10,
        "chat": {"id": -1001, "title": "Test Group"},
        "from": {"id": 888, "username": "bob", "first_name": "Bob"},
        "date": 1744636700,
        "photo": [
            {"file_id": "small_photo", "width": 100, "height": 100},
            {"file_id": file_id, "width": 800, "height": 600},
        ],
    }


def _make_document_reply(
    file_id: str = "doc_file_id_456",
    filename: str = "report.pdf",
    mime_type: str = "application/pdf",
):
    """Build a reply_to_message dict for a document."""
    return {
        "message_id": 11,
        "chat": {"id": -1001, "title": "Test Group"},
        "from": {"id": 888, "username": "bob", "first_name": "Bob"},
        "date": 1744636700,
        "document": {
            "file_id": file_id,
            "file_name": filename,
            "mime_type": mime_type,
        },
    }


def _make_video_reply(file_id: str = "video_file_id_789"):
    """Build a reply_to_message dict for a video."""
    return {
        "message_id": 12,
        "chat": {"id": -1001, "title": "Test Group"},
        "from": {"id": 888, "username": "bob", "first_name": "Bob"},
        "date": 1744636700,
        "video": {
            "file_id": file_id,
            "file_name": "video.mp4",
            "mime_type": "video/mp4",
        },
    }


def _make_audio_reply(file_id: str = "audio_file_id_101"):
    """Build a reply_to_message dict for an audio file."""
    return {
        "message_id": 13,
        "chat": {"id": -1001, "title": "Test Group"},
        "from": {"id": 888, "username": "bob", "first_name": "Bob"},
        "date": 1744636700,
        "audio": {
            "file_id": file_id,
            "file_name": "audio.ogg",
            "mime_type": "audio/ogg",
        },
    }


def _make_multi_attachment_reply():
    """Build a reply_to_message dict with multiple attachments (photo + video)."""
    return {
        "message_id": 14,
        "chat": {"id": -1001, "title": "Test Group"},
        "from": {"id": 888, "username": "bob", "first_name": "Bob"},
        "date": 1744636700,
        "photo": [
            {"file_id": "photo_file_id", "width": 100, "height": 100},
        ],
        "video": {
            "file_id": "video_file_id",
            "file_name": "video.mp4",
            "mime_type": "video/mp4",
        },
    }


def _make_router(
    ingest_service=None,
    runtime_state=None,
    attachment_processor=None,
    summary_orchestrator=None,
    run_lock=None,
):
    """Create an UpdateRouter with mocked dependencies."""
    router = UpdateRouter(
        ingest_service=ingest_service or _make_mock_ingest_service(),
        runtime_state=runtime_state or RuntimeState(),
        summary_orchestrator=summary_orchestrator,
        run_lock=run_lock,
        attachment_processor=attachment_processor,
    )
    router.set_bot_username("testbot", _make_mock_reply_sender())
    return router


def _make_mock_update(
    message_text: str,
    message_id: int = 42,
    chat_id: int = -1001,
    reply_to_message: dict | None = None,
):
    """Create a mock Telegram Update."""
    update = MagicMock()
    update.update_id = 1
    update.to_dict.return_value = _make_update_dict(
        message_text=message_text,
        message_id=message_id,
        chat_id=chat_id,
        reply_to_message=reply_to_message,
    )
    return update


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestAttachmentSummaryRouting:
    """Tests for routing reply-to-attachment summarize commands."""

    @pytest.mark.asyncio
    async def test_reply_to_photo_summarize_routes_to_attachment_summary(self, tmp_path) -> None:
        """Verify _handle_attachment_summary is called when replying to a photo."""
        attachment_processor = _make_mock_attachment_processor(tmp_path)
        summary_orchestrator = _make_mock_summary_orchestrator(tmp_path)
        run_lock = _make_mock_run_lock()

        router = _make_router(
            attachment_processor=attachment_processor,
            summary_orchestrator=summary_orchestrator,
            run_lock=run_lock,
        )

        photo_reply = _make_photo_reply()
        update = _make_mock_update(
            "@testbot summarize today",
            reply_to_message=photo_reply,
        )

        await router.handle_update(update, MagicMock())

        # attachment_processor.process should have been called
        attachment_processor.process.assert_awaited_once()

        # summary_orchestrator.run_attachment_summary should have been called
        summary_orchestrator.run_attachment_summary.assert_awaited_once()

        # send_attachment_summary_reply should have been called
        router.reply_sender.send_attachment_summary_reply.assert_awaited_once()

        # run_lock.acquire should have been called
        run_lock.acquire.assert_called_once()

        # run_lock.release should have been called (in finally block)
        run_lock.release.assert_called_once()

    @pytest.mark.asyncio
    async def test_reply_to_document_summarize_routes_to_attachment_summary(self, tmp_path) -> None:
        """PDF/text document reply triggers attachment mode."""
        attachment_processor = _make_mock_attachment_processor(tmp_path)
        summary_orchestrator = _make_mock_summary_orchestrator(tmp_path)
        run_lock = _make_mock_run_lock()

        router = _make_router(
            attachment_processor=attachment_processor,
            summary_orchestrator=summary_orchestrator,
            run_lock=run_lock,
        )

        doc_reply = _make_document_reply(
            file_id="doc_abc",
            filename="report.pdf",
            mime_type="application/pdf",
        )
        update = _make_mock_update(
            "@testbot summarize today",
            reply_to_message=doc_reply,
        )

        await router.handle_update(update, MagicMock())

        # Verify attachment summary path was taken
        attachment_processor.process.assert_awaited_once()
        summary_orchestrator.run_attachment_summary.assert_awaited_once()
        router.reply_sender.send_attachment_summary_reply.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_reply_to_unsupported_type_sends_unsupported_reply(self) -> None:
        """Video/audio reply → send_attachment_unsupported_reply."""
        router = _make_router()

        video_reply = _make_video_reply()
        update = _make_mock_update(
            "@testbot summarize today",
            reply_to_message=video_reply,
        )

        await router.handle_update(update, MagicMock())

        # send_attachment_unsupported_reply should have been called
        router.reply_sender.send_attachment_unsupported_reply.assert_awaited_once()
        call_kwargs = router.reply_sender.send_attachment_unsupported_reply.call_args.kwargs
        assert call_kwargs["chat_id"] == -1001
        assert call_kwargs["reply_to_message_id"] == 42
        assert call_kwargs["filename"] == "video.mp4"

        # attachment_processor should NOT be called
        # (router has no attachment_processor set in this test,
        # but even if it did, unsupported types don't route there)

    @pytest.mark.asyncio
    async def test_reply_to_text_message_routes_to_text_message_summary(self, tmp_path) -> None:
        """Plain text reply → _handle_text_message_summary (not topic summary)."""
        summary_orchestrator = _make_mock_summary_orchestrator(tmp_path)
        run_lock = _make_mock_run_lock()

        router = _make_router(
            summary_orchestrator=summary_orchestrator,
            run_lock=run_lock,
        )

        # Plain text reply (no media)
        text_reply = {
            "message_id": 15,
            "chat": {"id": -1001, "title": "Test Group"},
            "from": {"id": 888, "username": "bob", "first_name": "Bob"},
            "date": 1744636700,
            "text": "Read this https://example.com/article",
        }
        update = _make_mock_update(
            "@testbot summarize",
            reply_to_message=text_reply,
        )

        await router.handle_update(update, MagicMock())

        # Should route to text-message summary, not the time-range summary
        summary_orchestrator.run_text_message_summary.assert_awaited_once()
        summary_orchestrator.run_summary.assert_not_called()
        summary_orchestrator.run_attachment_summary.assert_not_called()
        router.reply_sender.send_text_message_summary_reply.assert_awaited_once()

        # The replied-to message text must be passed through verbatim
        call_kwargs = summary_orchestrator.run_text_message_summary.call_args.kwargs
        assert call_kwargs["message_text"] == "Read this https://example.com/article"
        assert call_kwargs["sender_name"] == "Bob"

    @pytest.mark.asyncio
    async def test_reply_to_text_with_time_range_still_routes_to_text_summary(
        self, tmp_path
    ) -> None:
        """Reply context wins over time range — matches attachment behavior."""
        summary_orchestrator = _make_mock_summary_orchestrator(tmp_path)
        run_lock = _make_mock_run_lock()

        router = _make_router(
            summary_orchestrator=summary_orchestrator,
            run_lock=run_lock,
        )

        text_reply = {
            "message_id": 15,
            "chat": {"id": -1001, "title": "Test Group"},
            "from": {"id": 888, "username": "bob", "first_name": "Bob"},
            "date": 1744636700,
            "text": "Read this",
        }
        update = _make_mock_update(
            "@testbot summarize today",
            reply_to_message=text_reply,
        )

        await router.handle_update(update, MagicMock())

        summary_orchestrator.run_text_message_summary.assert_awaited_once()
        summary_orchestrator.run_summary.assert_not_called()

    @pytest.mark.asyncio
    async def test_reply_to_empty_message_falls_through_to_topic_summary(
        self, tmp_path
    ) -> None:
        """Reply to a message with no text and no media → time-range summary."""
        summary_orchestrator = _make_mock_summary_orchestrator(tmp_path)
        run_lock = _make_mock_run_lock()

        router = _make_router(
            summary_orchestrator=summary_orchestrator,
            run_lock=run_lock,
        )

        empty_reply = {
            "message_id": 15,
            "chat": {"id": -1001, "title": "Test Group"},
            "from": {"id": 888, "username": "bob", "first_name": "Bob"},
            "date": 1744636700,
        }
        update = _make_mock_update(
            "@testbot summarize today",
            reply_to_message=empty_reply,
        )

        await router.handle_update(update, MagicMock())

        summary_orchestrator.run_summary.assert_awaited_once()
        summary_orchestrator.run_text_message_summary.assert_not_called()
        summary_orchestrator.run_attachment_summary.assert_not_called()

    @pytest.mark.asyncio
    async def test_no_reply_routes_to_topic_summary(self, tmp_path) -> None:
        """Non-reply summarize → existing path (no regression)."""
        summary_orchestrator = _make_mock_summary_orchestrator(tmp_path)
        run_lock = _make_mock_run_lock()

        router = _make_router(
            summary_orchestrator=summary_orchestrator,
            run_lock=run_lock,
        )

        # No reply_to_message at all
        update = _make_mock_update("@testbot summarize today")

        await router.handle_update(update, MagicMock())

        # Should route to _handle_summarize (not attachment summary)
        summary_orchestrator.run_summary.assert_awaited_once()
        summary_orchestrator.run_attachment_summary.assert_not_called()
        router.reply_sender.send_summary_reply.assert_awaited_once()


class TestAttachmentSummaryLocking:
    """Tests for run_lock behavior in attachment summary path."""

    @pytest.mark.asyncio
    async def test_attachment_summary_acquires_run_lock(self, tmp_path) -> None:
        """run_lock.acquire() called before processing."""
        attachment_processor = _make_mock_attachment_processor(tmp_path)
        summary_orchestrator = _make_mock_summary_orchestrator(tmp_path)
        run_lock = _make_mock_run_lock()

        router = _make_router(
            attachment_processor=attachment_processor,
            summary_orchestrator=summary_orchestrator,
            run_lock=run_lock,
        )

        photo_reply = _make_photo_reply()
        update = _make_mock_update(
            "@testbot summarize today",
            reply_to_message=photo_reply,
        )

        await router.handle_update(update, MagicMock())

        # acquire should be called before any processing
        run_lock.acquire.assert_called_once_with(-1001, None)

    @pytest.mark.asyncio
    async def test_attachment_summary_releases_run_lock_on_success(self, tmp_path) -> None:
        """run_lock.release() in finally block after success."""
        attachment_processor = _make_mock_attachment_processor(tmp_path)
        summary_orchestrator = _make_mock_summary_orchestrator(tmp_path)
        run_lock = _make_mock_run_lock()

        router = _make_router(
            attachment_processor=attachment_processor,
            summary_orchestrator=summary_orchestrator,
            run_lock=run_lock,
        )

        photo_reply = _make_photo_reply()
        update = _make_mock_update(
            "@testbot summarize today",
            reply_to_message=photo_reply,
        )

        await router.handle_update(update, MagicMock())

        # release should have been called
        run_lock.release.assert_called_once_with(-1001, None)

        # send_attachment_summary_reply should have been called (success)
        router.reply_sender.send_attachment_summary_reply.assert_awaited_once()
        router.reply_sender.send_error_reply.assert_not_called()

    @pytest.mark.asyncio
    async def test_attachment_summary_releases_run_lock_on_error(self, tmp_path) -> None:
        """run_lock.release() in finally block on exception."""
        attachment_processor = _make_mock_attachment_processor(tmp_path)
        attachment_processor.process = AsyncMock(side_effect=RuntimeError("download failed"))
        summary_orchestrator = _make_mock_summary_orchestrator(tmp_path)
        run_lock = _make_mock_run_lock()

        router = _make_router(
            attachment_processor=attachment_processor,
            summary_orchestrator=summary_orchestrator,
            run_lock=run_lock,
        )

        photo_reply = _make_photo_reply()
        update = _make_mock_update(
            "@testbot summarize today",
            reply_to_message=photo_reply,
        )

        await router.handle_update(update, MagicMock())

        # release should still be called even on error
        run_lock.release.assert_called_once_with(-1001, None)

        # error reply should have been sent
        router.reply_sender.send_error_reply.assert_awaited_once()


class TestMultipleAttachments:
    """Tests for multiple attachment handling."""

    @pytest.mark.asyncio
    async def test_reply_to_multiple_attachments_sends_unsupported_reply(
        self,
    ) -> None:
        """Reply to message with multiple attachments → unsupported."""
        router = _make_router()

        multi_reply = _make_multi_attachment_reply()
        update = _make_mock_update(
            "@testbot summarize today",
            reply_to_message=multi_reply,
        )

        await router.handle_update(update, MagicMock())

        # send_attachment_unsupported_reply should have been called
        router.reply_sender.send_attachment_unsupported_reply.assert_awaited_once()
        call_kwargs = router.reply_sender.send_attachment_unsupported_reply.call_args.kwargs
        assert call_kwargs["chat_id"] == -1001
        assert call_kwargs["reply_to_message_id"] == 42
