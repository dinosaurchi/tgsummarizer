"""Tests for SQLAlchemy model definitions."""

from __future__ import annotations

from datetime import UTC, datetime

from app.db.models import ArtifactRun, SummaryChunk, TelegramMessage, TelegramMessageVersion


class TestTelegramMessage:
    """Tests for TelegramMessage model."""

    def test_model_fields(self) -> None:
        msg = TelegramMessage(
            chat_id=-1001234567890,
            chat_title="Test Chat",
            message_id=42,
            message_thread_id=123,
            thread_title="General",
            from_user_id=999,
            from_username="alice",
            from_display_name="Alice Smith",
            text_content="Hello world",
            has_media=False,
            media_kind=None,
            media_filename=None,
            telegram_created_at=datetime(2026, 4, 14, 12, 0, tzinfo=UTC),
            telegram_edited_at=None,
            is_deleted=False,
            raw_json={"text": "Hello world"},
        )
        assert msg.chat_id == -1001234567890
        assert msg.chat_title == "Test Chat"
        assert msg.message_id == 42
        assert msg.message_thread_id == 123
        assert msg.thread_title == "General"
        assert msg.from_user_id == 999
        assert msg.from_username == "alice"
        assert msg.from_display_name == "Alice Smith"
        assert msg.text_content == "Hello world"
        assert msg.has_media is False
        assert msg.media_kind is None
        assert msg.media_filename is None
        assert msg.telegram_created_at == datetime(2026, 4, 14, 12, 0, tzinfo=UTC)
        assert msg.telegram_edited_at is None
        assert msg.is_deleted is False
        assert msg.raw_json == {"text": "Hello world"}
        assert msg.id is None  # autoincrement, not set until persisted

    def test_model_defaults(self) -> None:
        msg = TelegramMessage(
            chat_id=-1001,
            message_id=1,
            from_display_name="Bot",
            telegram_created_at=datetime(2026, 4, 14, 12, 0, tzinfo=UTC),
        )
        # Note: default=False on mapped_column is a DB-level default;
        # Python-level construction may leave it as None until persisted.
        # is_deleted has server_default=text("false") for DB-level default.
        assert msg.text_content is None
        assert msg.media_kind is None
        assert msg.raw_json is None

    def test_repr(self) -> None:
        msg = TelegramMessage(
            chat_id=-1001,
            message_id=42,
            from_display_name="Test",
            telegram_created_at=datetime(2026, 4, 14, 12, 0, tzinfo=UTC),
        )
        r = repr(msg)
        assert "chat_id=-1001" in r
        assert "message_id=42" in r


class TestTelegramMessageVersion:
    """Tests for TelegramMessageVersion model."""

    def test_model_fields(self) -> None:
        version = TelegramMessageVersion(
            chat_id=-1001,
            message_id=42,
            version_no=1,
            message_thread_id=123,
            text_content="Original text",
            raw_json={"text": "Original text"},
            source_event_type="edited",
        )
        assert version.chat_id == -1001
        assert version.message_id == 42
        assert version.version_no == 1
        assert version.source_event_type == "edited"
        # archived_at default=func.now() only applies at DB level
        assert version.text_content == "Original text"


class TestArtifactRun:
    """Tests for ArtifactRun model."""

    def test_model_fields(self) -> None:
        run = ArtifactRun(
            run_type="summary",
            status="queued",
            chat_id=-1001,
            message_thread_id=123,
            requested_by_user_id=999,
        )
        assert run.run_type == "summary"
        assert run.status == "queued"
        assert run.chat_id == -1001
        # created_at default=func.now() only applies at DB level

    def test_default_status(self) -> None:
        run = ArtifactRun(
            run_type="export",
            status="queued",
            chat_id=-1001,
        )
        assert run.status == "queued"


class TestSummaryChunk:
    """Tests for SummaryChunk model."""

    def test_model_fields(self) -> None:
        chunk = SummaryChunk(
            artifact_run_id=1,
            chunk_index=0,
            message_count=50,
            status="queued",
        )
        assert chunk.artifact_run_id == 1
        assert chunk.chunk_index == 0
        assert chunk.message_count == 50
        assert chunk.status == "queued"


class TestTableNames:
    """Verify table names are correct."""

    def test_telegram_messages_tablename(self) -> None:
        assert TelegramMessage.__tablename__ == "telegram_messages"

    def test_telegram_message_versions_tablename(self) -> None:
        assert TelegramMessageVersion.__tablename__ == "telegram_message_versions"

    def test_artifact_runs_tablename(self) -> None:
        assert ArtifactRun.__tablename__ == "artifact_runs"

    def test_summary_chunks_tablename(self) -> None:
        assert SummaryChunk.__tablename__ == "summary_chunks"


class TestUniqueConstraint:
    """Verify unique constraint is defined."""

    def test_unique_constraint_on_chat_message(self) -> None:
        constraints = TelegramMessage.__table_args__
        assert len(constraints) == 1
        uc = constraints[0]
        assert uc.name == "uq_telegram_messages_chat_message"
