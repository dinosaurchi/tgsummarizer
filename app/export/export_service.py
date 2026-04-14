from __future__ import annotations

import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from app.export.file_namer import FileNamer, build_artifact_name
from app.export.transcript_renderer import TranscriptRenderer

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.db.repository import MessageRepository

logger = logging.getLogger(__name__)


class ExportService:
    """Service for executing exports of Telegram messages."""

    def __init__(
        self,
        db_session_factory: async_sessionmaker,
        artifacts_dir: str,
        repository: MessageRepository | None = None,
    ) -> None:
        self.session_factory = db_session_factory
        self.artifacts_dir = Path(artifacts_dir)
        self.repository = repository or MessageRepository()
        self.renderer = TranscriptRenderer()
        self.file_namer = FileNamer()

    async def run_export(
        self,
        chat_id: int,
        thread_id: int | None,
        range_start: datetime,
        range_end: datetime,
        timezone_name: str,
        topic_slug: str,
        requested_by_user_id: int | None,
        trigger_message_id: int,
    ) -> tuple[str, int]:
        """Execute export and return (artifact_path, message_count).

        Creates an artifact_run, queries messages, renders markdown, saves file.
        """
        run_id: int | None = None

        try:
            async with self.session_factory() as db:
                # Step 1: Create artifact_run record
                run = await self.repository.create_artifact_run(
                    db,
                    {
                        "run_type": "export",
                        "status": "running",
                        "chat_id": chat_id,
                        "message_thread_id": thread_id,
                        "requested_by_user_id": requested_by_user_id,
                        "trigger_message_id": trigger_message_id,
                        "range_start": range_start,
                        "range_end": range_end,
                        "timezone_name": timezone_name,
                        "topic_slug": topic_slug,
                    },
                )
                run_id = run.id
                await db.commit()

            # Step 2: Query messages in range
            async with self.session_factory() as db:
                messages = await self.repository.get_messages_in_range(
                    db=db,
                    chat_id=chat_id,
                    thread_id=thread_id,
                    range_start=range_start,
                    range_end=range_end,
                )
                message_count = len(messages)

            # Step 3: Render markdown transcript
            msg_dicts = [
                {
                    "telegram_created_at": m.telegram_created_at,
                    "from_display_name": m.from_display_name,
                    "from_username": m.from_username,
                    "text_content": m.text_content,
                    "has_media": m.has_media,
                    "media_kind": m.media_kind,
                    "media_filename": m.media_filename,
                }
                for m in messages
            ]
            content = self.renderer.render(
                messages=msg_dicts,
                chat_id=chat_id,
                topic=topic_slug,
                range_start=range_start,
                range_end=range_end,
            )

            # Step 4: Save to artifacts_dir
            self.artifacts_dir.mkdir(parents=True, exist_ok=True)
            filename = self.file_namer.export_filename(topic_slug, datetime.now(range_start.tzinfo))
            artifact_path = self.artifacts_dir / filename
            artifact_path.write_text(content, encoding="utf-8")
            artifact_path_str = str(artifact_path)

            # Step 5: Update artifact_run to status='completed'
            async with self.session_factory() as db:
                await self.repository.update_artifact_run(
                    db,
                    run_id,
                    status="completed",
                    artifact_path=artifact_path_str,
                    completed_at=datetime.now(UTC),
                )
                await db.commit()

            logger.info(
                "Export completed: run_id=%s path=%s messages=%d",
                run_id,
                artifact_path_str,
                message_count,
            )
            return (artifact_path_str, message_count)

        except Exception as e:
            # Step 6: Handle errors — set status='failed'
            logger.exception("Export failed for run_id=%s", run_id)
            if run_id is not None:
                try:
                    async with self.session_factory() as db:
                        await self.repository.update_artifact_run(
                            db,
                            run_id,
                            status="failed",
                            error_message=str(e),
                        )
                        await db.commit()
                except Exception:
                    logger.exception("Failed to update artifact_run status to failed")
            raise

    async def store_reply_message_id(self, artifact_path: str, reply_message_id: int) -> None:
        """Store the reply_message_id for the most recent export run."""
        try:
            async with self.session_factory() as db:
                await self.repository.update_artifact_run_by_path(
                    db,
                    artifact_path,
                    reply_message_id=reply_message_id,
                )
                await db.commit()
        except Exception:
            logger.exception("Failed to store reply_message_id for export")


def write_export(*, output_dir: Path, topic_name: str, content: str, at: datetime) -> Path:
    """Write export content to a file (legacy helper)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    filename = build_artifact_name(kind="export", topic_name=topic_name, at=at)
    output_path = output_dir / filename
    output_path.write_text(content, encoding="utf-8")
    return output_path
