"""Summary orchestration — survey-first summarization workflow."""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from app.opencode.errors import OpenCodeError

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.db.repository import MessageRepository
    from app.export.transcript_renderer import TranscriptRenderer
    from app.opencode.prompt_builder import PromptBuilder
    from app.opencode.result_parser import OpenCodeResultParser
    from app.opencode.runner import OpenCodeRunner
    from app.runtime_state import RuntimeState
    from app.summary.artifact_writer import ArtifactWriter
    from app.summary.chunk_planner import ChunkPlanner

logger = logging.getLogger(__name__)


class SummaryOrchestrator:
    """Orchestrates the full summarization workflow.

    Steps:
    1. Count messages in range
    2. Compute chunk plan
    3. For each chunk: query messages → render transcript → call OpenCode → parse result
    4. If multiple chunks, merge summaries
    5. Write final summary artifact
    6. Return artifact path
    """

    def __init__(
        self,
        db_session_factory: async_sessionmaker,
        repository: MessageRepository,
        opencode_runner: OpenCodeRunner,
        result_parser: OpenCodeResultParser,
        prompt_builder: PromptBuilder,
        chunk_planner: ChunkPlanner,
        transcript_renderer: TranscriptRenderer,
        artifact_writer: ArtifactWriter,
        runtime_state: RuntimeState,
    ) -> None:
        self.session_factory = db_session_factory
        self.repository = repository
        self.opencode_runner = opencode_runner
        self.result_parser = result_parser
        self.prompt_builder = prompt_builder
        self.chunk_planner = chunk_planner
        self.transcript_renderer = transcript_renderer
        self.artifact_writer = artifact_writer
        self.runtime_state = runtime_state

    async def run_summary(
        self,
        chat_id: int,
        thread_id: int | None,
        range_start: datetime,
        range_end: datetime,
        timezone_name: str,
        topic_slug: str,
        requested_by_user_id: int | None,
        trigger_message_id: int,
    ) -> dict:
        """Execute the full summarization workflow.

        Returns a dict with:
        - artifact_path: str
        - message_count: int
        - chunk_count: int
        - status: str
        """
        run_id: int | None = None
        t0 = time.monotonic()
        temp_dir: str | None = None

        try:
            # Step 1: Create artifact_run record
            async with self.session_factory() as db:
                run = await self.repository.create_artifact_run(
                    db,
                    {
                        "run_type": "summary",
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

            # Step 2: Count messages in range
            async with self.session_factory() as db:
                total_count = await self.repository.count_messages_in_range(
                    db=db,
                    chat_id=chat_id,
                    thread_id=thread_id,
                    range_start=range_start,
                    range_end=range_end,
                )

            # Step 3: Fail if no messages
            if total_count == 0:
                raise ValueError(
                    f"No messages found in range {range_start} to {range_end} "
                    f"for chat_id={chat_id}, thread_id={thread_id}"
                )

            # Step 4: Compute chunk plan
            chunk_plan = self.chunk_planner.plan(total_count)
            chunk_summaries: list[str] = []

            logger.info(
                "run_type=summary run_id=%s chat_id=%s thread_id=%s topic=%s "
                "messages=%d chunks=%d chunk_plan_created",
                run_id,
                chat_id,
                thread_id,
                topic_slug,
                total_count,
                len(chunk_plan.chunks),
            )

            # Step 5: Process each chunk
            for chunk_spec in chunk_plan.chunks:
                logger.info(
                    "run_type=summary run_id=%s chunk=%d/%d status=processing",
                    run_id,
                    chunk_spec.chunk_index + 1,
                    len(chunk_plan.chunks),
                )
                chunk_summary = await self._process_chunk(
                    run_id=run_id,
                    chat_id=chat_id,
                    thread_id=thread_id,
                    range_start=range_start,
                    range_end=range_end,
                    topic_slug=topic_slug,
                    chunk_spec=chunk_spec,
                    total_chunks=len(chunk_plan.chunks),
                )
                chunk_summaries.append(chunk_summary)
                logger.info(
                    "run_type=summary run_id=%s chunk=%d/%d status=completed",
                    run_id,
                    chunk_spec.chunk_index + 1,
                    len(chunk_plan.chunks),
                )

            # Step 6: Merge if multiple chunks
            if len(chunk_summaries) == 1:
                final_summary = chunk_summaries[0]
            else:
                logger.info(
                    "run_type=summary run_id=%s status=merging chunks=%d",
                    run_id,
                    len(chunk_summaries),
                )
                merge_prompt = self.prompt_builder.build_merge_prompt(chunk_summaries, topic_slug)
                raw_output = await self.opencode_runner.run(merge_prompt)
                final_summary = self.result_parser.parse(raw_output)

            # Step 7: Write final summary
            artifact_path = self.artifact_writer.write_summary(
                topic_slug=topic_slug,
                content=final_summary,
                timestamp=datetime.now(UTC),
            )

            # Step 8: Update artifact_run to completed
            async with self.session_factory() as db:
                await self.repository.update_artifact_run(
                    db,
                    run_id,
                    status="completed",
                    artifact_path=artifact_path,
                    completed_at=datetime.now(UTC),
                )
                await db.commit()

            # Step 9: Update runtime state
            self.runtime_state.mark_summary_success()

            elapsed = time.monotonic() - t0
            logger.info(
                "run_type=summary run_id=%s chat_id=%s thread_id=%s topic=%s "
                "status=completed duration=%.2fs messages=%d chunks=%d",
                run_id,
                chat_id,
                thread_id,
                topic_slug,
                elapsed,
                total_count,
                len(chunk_plan.chunks),
            )

            return {
                "artifact_path": artifact_path,
                "message_count": total_count,
                "chunk_count": len(chunk_plan.chunks),
                "status": "completed",
            }

        except OpenCodeError as e:
            logger.exception("OpenCode error during summary run_id=%s", run_id)
            self.runtime_state.mark_summary_failure(str(e))
            await self._mark_run_failed(run_id, str(e))
            raise

        except Exception as e:
            logger.exception("Summary failed for run_id=%s", run_id)
            self.runtime_state.mark_summary_failure(str(e))
            await self._mark_run_failed(run_id, str(e))
            raise

        finally:
            # Clean up any temp files
            if temp_dir:
                self.artifact_writer.cleanup_temp_files(temp_dir)

    async def store_reply_message_id(self, artifact_path: str, reply_message_id: int) -> None:
        """Store the reply_message_id for the most recent summary run."""
        try:
            async with self.session_factory() as db:
                await self.repository.update_artifact_run_by_path(
                    db,
                    artifact_path,
                    reply_message_id=reply_message_id,
                )
                await db.commit()
        except Exception:
            logger.exception("Failed to store reply_message_id for summary")

    async def _process_chunk(
        self,
        run_id: int,
        chat_id: int,
        thread_id: int | None,
        range_start: datetime,
        range_end: datetime,
        topic_slug: str,
        chunk_spec,
        total_chunks: int,
    ) -> str:
        """Process a single chunk: query, render to file, summarize via OpenCode."""
        async with self.session_factory() as db:
            messages = await self.repository.get_messages_in_range(
                db=db,
                chat_id=chat_id,
                thread_id=thread_id,
                range_start=range_start,
                range_end=range_end,
                offset=chunk_spec.offset,
                limit=chunk_spec.limit,
            )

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

        transcript = self.transcript_renderer.render(
            messages=msg_dicts,
            chat_id=chat_id,
            topic=topic_slug,
            range_start=range_start,
            range_end=range_end,
        )

        workspace_dir = self.artifact_writer.artifacts_dir.parent / "opencode-workspace"
        workspace_dir.mkdir(parents=True, exist_ok=True)
        transcript_file = workspace_dir / f"transcript-run{run_id}-chunk{chunk_spec.chunk_index}.md"
        transcript_file.write_text(transcript, encoding="utf-8")

        chunk_info = {
            "chunk_index": chunk_spec.chunk_index,
            "total_chunks": total_chunks,
            "topic": topic_slug,
        }
        prompt = self.prompt_builder.build_chunk_prompt(transcript_file.name, chunk_info)
        raw_output = await self.opencode_runner.run(prompt)
        return self.result_parser.parse(raw_output)

    async def _mark_run_failed(self, run_id: int | None, error_message: str) -> None:
        """Mark an artifact run as failed."""
        if run_id is None:
            return
        try:
            async with self.session_factory() as db:
                await self.repository.update_artifact_run(
                    db, run_id, status="failed", error_message=error_message
                )
                await db.commit()
        except Exception:
            logger.exception("Failed to update artifact_run status to failed")

    async def run_attachment_summary(
        self,
        extracted_text: str,
        filename: str | None,
        mime_type: str | None,
        chat_id: int,
        thread_id: int | None,
        topic_slug: str,
        requested_by_user_id: int | None,
        trigger_message_id: int,
    ) -> dict:
        """Summarize a single attachment's extracted text.

        Returns dict with:
        - artifact_path: str
        - status: str
        """
        # Validate extracted text
        if not extracted_text or not extracted_text.strip():
            raise ValueError("Extracted text is empty. Cannot summarize an empty attachment.")
        if len(extracted_text) > 500_000:
            raise ValueError(
                f"Extracted text exceeds 500,000 character limit "
                f"(got {len(extracted_text)} characters). "
                f"Please use a smaller attachment or split it into parts."
            )

        run_id: int | None = None
        artifact_path: str | None = None

        try:
            # Step 1: Create artifact_run record
            async with self.session_factory() as db:
                run = await self.repository.create_artifact_run(
                    db,
                    {
                        "run_type": "attachment_summary",
                        "status": "running",
                        "chat_id": chat_id,
                        "message_thread_id": thread_id,
                        "requested_by_user_id": requested_by_user_id,
                        "trigger_message_id": trigger_message_id,
                        "topic_slug": topic_slug,
                    },
                )
                run_id = run.id
                await db.commit()

            # Step 2: Build prompt and call OpenCode
            prompt = self.prompt_builder.build_attachment_prompt(
                extracted_text, filename, mime_type
            )
            raw_output = await self.opencode_runner.run(prompt)

            # Step 3: Parse result
            summary = self.result_parser.parse(raw_output)

            # Step 4: Write artifact (not topic-scoped)
            timestamp = datetime.now(UTC)
            artifact_path = self.artifact_writer.artifacts_dir / (
                f"summary-attachment-{timestamp.strftime('%Y%m%d-%H%M%S')}.md"
            )
            self.artifact_writer.artifacts_dir.mkdir(parents=True, exist_ok=True)
            artifact_path.write_text(summary, encoding="utf-8")
            artifact_path = str(artifact_path)

            # Step 5: Update artifact_run to completed
            async with self.session_factory() as db:
                await self.repository.update_artifact_run(
                    db,
                    run_id,
                    status="completed",
                    artifact_path=artifact_path,
                    completed_at=datetime.now(UTC),
                )
                await db.commit()

            logger.info(
                "run_type=attachment_summary run_id=%s chat_id=%s thread_id=%s "
                "status=completed artifact_path=%s",
                run_id,
                chat_id,
                thread_id,
                artifact_path,
            )

            return {"artifact_path": artifact_path, "status": "completed"}

        except OpenCodeError as e:
            logger.exception("OpenCode error during attachment_summary run_id=%s", run_id)
            await self._mark_run_failed(run_id, str(e))
            raise

        except Exception as e:
            logger.exception("Attachment summary failed for run_id=%s", run_id)
            await self._mark_run_failed(run_id, str(e))
            raise

    async def run_text_message_summary(
        self,
        message_text: str,
        sender_name: str | None,
        chat_id: int,
        thread_id: int | None,
        topic_slug: str,
        requested_by_user_id: int | None,
        trigger_message_id: int,
    ) -> dict:
        """Summarize a single text message.

        Returns dict with:
        - artifact_path: str
        - status: str
        """
        # Validate
        if not message_text or not message_text.strip():
            raise ValueError("Cannot summarize empty message")

        text_len = len(message_text)
        if text_len > 500_000:
            raise ValueError(f"Message too long ({text_len} chars). Maximum is 500,000.")

        run_id: int | None = None
        artifact_path: str | None = None

        try:
            # Step 1: Create artifact_run record
            async with self.session_factory() as db:
                run = await self.repository.create_artifact_run(
                    db,
                    {
                        "run_type": "text_message_summary",
                        "status": "running",
                        "chat_id": chat_id,
                        "message_thread_id": thread_id,
                        "requested_by_user_id": requested_by_user_id,
                        "trigger_message_id": trigger_message_id,
                        "topic_slug": topic_slug,
                    },
                )
                run_id = run.id
                await db.commit()

            # Step 2: Build prompt and call OpenCode
            prompt = self.prompt_builder.build_text_message_prompt(message_text, sender_name)
            raw_output = await self.opencode_runner.run(prompt)

            # Step 3: Parse result
            summary = self.result_parser.parse(raw_output)

            # Step 4: Write artifact
            timestamp = datetime.now(UTC)
            artifact_path = self.artifact_writer.artifacts_dir / (
                f"summary-textmsg-{timestamp.strftime('%Y%m%d-%H%M%S')}.md"
            )
            self.artifact_writer.artifacts_dir.mkdir(parents=True, exist_ok=True)
            artifact_path.write_text(summary, encoding="utf-8")
            artifact_path = str(artifact_path)

            # Step 5: Update artifact_run to completed
            async with self.session_factory() as db:
                await self.repository.update_artifact_run(
                    db,
                    run_id,
                    status="completed",
                    artifact_path=artifact_path,
                    completed_at=datetime.now(UTC),
                )
                await db.commit()

            logger.info(
                "run_type=text_message_summary run_id=%s chat_id=%s thread_id=%s "
                "status=completed artifact_path=%s",
                run_id,
                chat_id,
                thread_id,
                artifact_path,
            )

            return {"artifact_path": artifact_path, "status": "completed"}

        except OpenCodeError as e:
            logger.exception("OpenCode error during text_message_summary run_id=%s", run_id)
            await self._mark_run_failed(run_id, str(e))
            raise

        except Exception as e:
            logger.exception("Text message summary failed for run_id=%s", run_id)
            await self._mark_run_failed(run_id, str(e))
            raise
