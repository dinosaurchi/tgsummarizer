"""Update router — dispatches incoming Telegram updates to appropriate services."""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

from app.ingestion.ingest_service import IngestService
from app.ingestion.normalizer import _MEDIA_FIELDS, _detect_reply_media, normalize_update_type
from app.runtime_state import RuntimeState
from app.summary.attachment_processor import AttachmentProcessor
from app.telegram.command_parser import CommandVerb, ParseError, parse_command
from app.telegram.range_resolver import resolve_time_range
from app.telegram.scope_resolver import ResolvedScope, resolve_scope, slugify_topic
from app.telegram.topic_title_resolver import TopicTitleResolver

if TYPE_CHECKING:
    from telegram import Update
    from telegram.ext import ContextTypes

    from app.export.export_service import ExportService
    from app.runtime_state import RunLock
    from app.summary.attachment_processor import AttachmentProcessor
    from app.summary.orchestration import SummaryOrchestrator
    from app.telegram.reply_sender import ReplySender, _TypingIndicator

logger = logging.getLogger(__name__)


def _message_thread_id(message: dict) -> int | None:
    """Extract message thread id if present."""
    return message.get("message_thread_id")


class UpdateRouter:
    """Routes incoming Telegram updates to the appropriate service.

    Dispatches to IngestService for message/edited_message ingestion.
    After ingestion, checks if the message is a bot command and handles it.
    Unsupported update types are ignored safely.
    """

    def __init__(
        self,
        ingest_service: IngestService,
        runtime_state: RuntimeState,
        export_service: ExportService | None = None,
        summary_orchestrator: SummaryOrchestrator | None = None,
        run_lock: RunLock | None = None,
        attachment_processor: AttachmentProcessor | None = None,
        timezone_name: str = "Asia/Ho_Chi_Minh",
        topic_title_resolver: TopicTitleResolver | None = None,
    ) -> None:
        self.ingest_service = ingest_service
        self.runtime_state = runtime_state
        self.export_service = export_service
        self.summary_orchestrator = summary_orchestrator
        self.run_lock = run_lock
        self.attachment_processor = attachment_processor
        self.timezone_name = timezone_name
        self.topic_title_resolver = topic_title_resolver or TopicTitleResolver()
        self.bot_username: str | None = None
        self.reply_sender: ReplySender | None = None

    def set_bot_username(self, bot_username: str, reply_sender: ReplySender) -> None:
        """Configure bot username and reply sender after bot initialization."""
        self.bot_username = bot_username
        self.reply_sender = reply_sender

    async def _enrich_topic_title(self, scope: ResolvedScope) -> ResolvedScope:
        """Resolve real topic title when scope has a fallback thread-N slug."""
        if scope.thread_id is None or not scope.topic_slug.startswith("thread-"):
            return scope
        if self.reply_sender is None:
            return scope
        title = await self.topic_title_resolver.resolve(
            self.reply_sender.bot, scope.chat_id, scope.thread_id
        )
        if title:
            return ResolvedScope(
                chat_id=scope.chat_id,
                thread_id=scope.thread_id,
                topic_slug=slugify_topic(title),
            )
        return scope

    async def handle_update(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle a single incoming Telegram Update.

        Updates runtime_state and dispatches to the ingest service.
        Then checks if the message is a bot command.
        """
        update_id = update.update_id
        self.runtime_state.mark_poll(update_id=update_id)

        update_dict = update.to_dict()
        update_type = normalize_update_type(update_dict)

        if update_type == "unknown":
            logger.debug(
                "UpdateRouter: ignoring unsupported update_id=%s keys=%s",
                update_id,
                list(update_dict.keys()),
            )
            return

        # Step 1: Ingest the message
        try:
            await self.ingest_service.ingest_update(update_dict)
        except Exception:
            logger.exception(
                "UpdateRouter: error processing update_id=%s type=%s",
                update_id,
                update_type,
            )

        # Step 2: Check for bot commands (only on new messages)
        if self.bot_username is None or self.reply_sender is None:
            return

        message = update_dict.get("message")
        if message is None:
            return  # edited messages don't trigger commands

        text = message.get("text")
        if not text:
            return

        # Step 3: Try to parse as command
        try:
            parsed = parse_command(text, self.bot_username)
        except ParseError:
            try:
                await self.reply_sender.acknowledge_message(
                    chat_id=message["chat"]["id"],
                    message_id=message["message_id"],
                )
                await self.reply_sender.send_invalid_command_reply(
                    chat_id=message["chat"]["id"],
                    reply_to_message_id=message["message_id"],
                    bot_username=self.bot_username,
                )
            except Exception:
                logger.exception("Error sending invalid command reply")
            return

        if parsed is None:
            return  # not a command for this bot

        await self.reply_sender.acknowledge_message(
            chat_id=message["chat"]["id"],
            message_id=message["message_id"],
        )

        # Step 4: Resolve scope and time range
        scope = resolve_scope(update_dict)
        scope = await self._enrich_topic_title(scope)
        resolved_range = resolve_time_range(parsed.time_range, self.timezone_name)

        # Step 5: Execute the command
        if parsed.verb == CommandVerb.EXPORT:
            await self._handle_export(message, scope, resolved_range)
        elif parsed.verb == CommandVerb.SUMMARIZE:
            # Check for reply-to-attachment
            reply_to_message = message.get("reply_to_message")
            if reply_to_message is not None:
                has_media, media_kind, media_filename, file_id, mime_type = _detect_reply_media(
                    reply_to_message
                )
                if has_media:
                    # Check for multiple attachments
                    media_count = sum(
                        1
                        for kind in _MEDIA_FIELDS
                        if kind in reply_to_message and reply_to_message[kind] is not None
                    )
                    # Unsupported kinds: video, audio, voice, video_note,
                    # sticker, animation, video_message
                    unsupported_kinds = {
                        "video",
                        "audio",
                        "voice",
                        "video_note",
                        "sticker",
                        "animation",
                        "video_message",
                    }

                    if media_count > 1 or media_kind in unsupported_kinds:
                        await self.reply_sender.send_attachment_unsupported_reply(
                            chat_id=message["chat"]["id"],
                            reply_to_message_id=message["message_id"],
                            filename=media_filename,
                        )
                        return

                    await self._handle_attachment_summary(
                        message,
                        scope,
                        resolved_range,
                        reply_to_message,
                        file_id,
                        mime_type,
                        media_filename,
                    )
                    return

                # Reply to a text-only message — summarize that message.
                if reply_to_message.get("text"):
                    await self._handle_text_message_summary(
                        message, scope, reply_to_message
                    )
                    return

            # No reply (or reply has neither media nor text) — fall through to
            # time-range summary.
            await self._handle_summarize(message, scope, resolved_range)

    async def _handle_export(
        self,
        message: dict,
        scope,
        resolved_range,
    ) -> None:
        """Handle an export command."""
        assert self.export_service is not None
        assert self.reply_sender is not None

        from_user = message.get("from")
        user_id = from_user.get("id") if from_user else None
        typing_indicator: _TypingIndicator | None = None

        logger.info(
            "run_type=export chat_id=%s thread_id=%s topic=%s "
            "range_start=%s range_end=%s status=running",
            scope.chat_id,
            scope.thread_id,
            scope.topic_slug,
            resolved_range.range_start.isoformat(),
            resolved_range.range_end.isoformat(),
        )
        t0 = time.monotonic()

        try:
            typing_indicator = await self.reply_sender.start_typing_indicator(
                chat_id=scope.chat_id,
                message_thread_id=_message_thread_id(message),
            )
            artifact_path, message_count = await self.export_service.run_export(
                chat_id=scope.chat_id,
                thread_id=scope.thread_id,
                range_start=resolved_range.range_start,
                range_end=resolved_range.range_end,
                timezone_name=resolved_range.timezone_name,
                topic_slug=scope.topic_slug,
                requested_by_user_id=user_id,
                trigger_message_id=message["message_id"],
            )
            reply_message_id = await self.reply_sender.send_export_reply(
                chat_id=scope.chat_id,
                reply_to_message_id=message["message_id"],
                artifact_path=artifact_path,
                topic_slug=scope.topic_slug,
                message_count=message_count,
                range_start=resolved_range.range_start,
                range_end=resolved_range.range_end,
            )

            # Store reply_message_id in artifact_run
            await self.export_service.store_reply_message_id(
                artifact_path=artifact_path,
                reply_message_id=reply_message_id,
            )

            self.runtime_state.mark_export_success()
            elapsed = time.monotonic() - t0
            logger.info(
                "run_type=export chat_id=%s thread_id=%s topic=%s "
                "status=completed duration=%.2fs messages=%d",
                scope.chat_id,
                scope.thread_id,
                scope.topic_slug,
                elapsed,
                message_count,
            )
        except Exception as e:
            elapsed = time.monotonic() - t0
            logger.exception(
                "run_type=export chat_id=%s thread_id=%s topic=%s "
                "status=failed duration=%.2fs error=%s",
                scope.chat_id,
                scope.thread_id,
                scope.topic_slug,
                elapsed,
                e,
            )
            try:
                await self.reply_sender.send_error_reply(
                    chat_id=scope.chat_id,
                    reply_to_message_id=message["message_id"],
                    error_message=f"Export failed: {e}",
                )
            except Exception:
                logger.exception("Error sending export failure reply")
        finally:
            if typing_indicator is not None:
                await typing_indicator.stop()

    async def _handle_summarize(self, message: dict, scope, resolved_range) -> None:
        """Handle a summarize command using the SummaryOrchestrator."""
        assert self.reply_sender is not None
        typing_indicator: _TypingIndicator | None = None

        # Check concurrency lock
        if self.run_lock is not None and not self.run_lock.acquire(scope.chat_id, scope.thread_id):
            try:
                await self.reply_sender.send_already_running_reply(
                    chat_id=scope.chat_id,
                    reply_to_message_id=message["message_id"],
                )
            except Exception:
                logger.exception("Error sending already-running reply")
            return

        self.runtime_state.mark_summary_requested()

        if self.summary_orchestrator is None:
            await self.reply_sender.send_error_reply(
                chat_id=scope.chat_id,
                reply_to_message_id=message["message_id"],
                error_message="Summarization is not available (OpenCode not configured).",
            )
            if self.run_lock is not None:
                self.run_lock.release(scope.chat_id, scope.thread_id)
            return

        from_user = message.get("from")
        user_id = from_user.get("id") if from_user else None

        logger.info(
            "run_type=summary chat_id=%s thread_id=%s topic=%s "
            "range_start=%s range_end=%s status=running",
            scope.chat_id,
            scope.thread_id,
            scope.topic_slug,
            resolved_range.range_start.isoformat(),
            resolved_range.range_end.isoformat(),
        )
        t0 = time.monotonic()

        try:
            typing_indicator = await self.reply_sender.start_typing_indicator(
                chat_id=scope.chat_id,
                message_thread_id=_message_thread_id(message),
            )
            result = await self.summary_orchestrator.run_summary(
                chat_id=scope.chat_id,
                thread_id=scope.thread_id,
                range_start=resolved_range.range_start,
                range_end=resolved_range.range_end,
                timezone_name=resolved_range.timezone_name,
                topic_slug=scope.topic_slug,
                requested_by_user_id=user_id,
                trigger_message_id=message["message_id"],
            )
            reply_message_id = await self.reply_sender.send_summary_reply(
                chat_id=scope.chat_id,
                reply_to_message_id=message["message_id"],
                artifact_path=result["artifact_path"],
                topic_slug=scope.topic_slug,
                message_count=result["message_count"],
                range_start=resolved_range.range_start,
                range_end=resolved_range.range_end,
                chunk_count=result["chunk_count"],
            )

            # Store reply_message_id in artifact_run
            await self.summary_orchestrator.store_reply_message_id(
                artifact_path=result["artifact_path"],
                reply_message_id=reply_message_id,
            )

            # Update runtime state
            self.runtime_state.mark_summary_success()

            elapsed = time.monotonic() - t0
            logger.info(
                "run_type=summary chat_id=%s thread_id=%s topic=%s "
                "status=completed duration=%.2fs messages=%d chunks=%d",
                scope.chat_id,
                scope.thread_id,
                scope.topic_slug,
                elapsed,
                result["message_count"],
                result["chunk_count"],
            )
        except Exception as e:
            elapsed = time.monotonic() - t0
            logger.exception(
                "run_type=summary chat_id=%s thread_id=%s topic=%s "
                "status=failed duration=%.2fs error=%s",
                scope.chat_id,
                scope.thread_id,
                scope.topic_slug,
                elapsed,
                e,
            )
            try:
                await self.reply_sender.send_error_reply(
                    chat_id=scope.chat_id,
                    reply_to_message_id=message["message_id"],
                    error_message=str(e),
                )
            except Exception:
                logger.exception("Error sending summary failure reply")
        finally:
            if typing_indicator is not None:
                await typing_indicator.stop()
            if self.run_lock is not None:
                self.run_lock.release(scope.chat_id, scope.thread_id)

    async def _handle_attachment_summary(
        self,
        message: dict,
        scope,
        resolved_range,
        reply_to_message: dict,
        file_id: str | None,
        mime_type: str | None,
        filename: str | None,
    ) -> None:
        """Handle a summarize command that replies to a message with an attachment."""
        assert self.reply_sender is not None
        typing_indicator: _TypingIndicator | None = None

        # Check concurrency lock
        if self.run_lock is not None and not self.run_lock.acquire(scope.chat_id, scope.thread_id):
            try:
                await self.reply_sender.send_already_running_reply(
                    chat_id=scope.chat_id,
                    reply_to_message_id=message["message_id"],
                )
            except Exception:
                logger.exception("Error sending already-running reply")
            return

        self.runtime_state.mark_summary_requested()

        if self.attachment_processor is None:
            await self.reply_sender.send_error_reply(
                chat_id=scope.chat_id,
                reply_to_message_id=message["message_id"],
                error_message="Attachment processing is not available.",
            )
            if self.run_lock is not None:
                self.run_lock.release(scope.chat_id, scope.thread_id)
            return

        if self.summary_orchestrator is None:
            await self.reply_sender.send_error_reply(
                chat_id=scope.chat_id,
                reply_to_message_id=message["message_id"],
                error_message="Summarization is not available (OpenCode not configured).",
            )
            if self.run_lock is not None:
                self.run_lock.release(scope.chat_id, scope.thread_id)
            return

        from_user = message.get("from")
        user_id = from_user.get("id") if from_user else None

        logger.info(
            "run_type=attachment_summary chat_id=%s thread_id=%s topic=%s "
            "filename=%s mime_type=%s status=running",
            scope.chat_id,
            scope.thread_id,
            scope.topic_slug,
            filename,
            mime_type,
        )
        t0 = time.monotonic()

        try:
            typing_indicator = await self.reply_sender.start_typing_indicator(
                chat_id=scope.chat_id,
                message_thread_id=_message_thread_id(message),
            )

            # Step 1: Extract text from attachment
            # file_id is guaranteed to be present when has_media is True
            assert file_id is not None
            extracted_text = await self.attachment_processor.process(
                file_id=file_id,  # type: ignore[arg-type]
                mime_type=mime_type,
                filename=filename,
                chat_id=scope.chat_id,
                message_id=message["message_id"],
            )

            # Step 2: Run attachment summary
            result = await self.summary_orchestrator.run_attachment_summary(
                extracted_text=extracted_text,
                filename=filename,
                mime_type=mime_type,
                chat_id=scope.chat_id,
                thread_id=scope.thread_id,
                topic_slug=scope.topic_slug,
                requested_by_user_id=user_id,
                trigger_message_id=message["message_id"],
            )

            # Step 3: Send reply
            await self.reply_sender.send_attachment_summary_reply(
                chat_id=scope.chat_id,
                reply_to_message_id=message["message_id"],
                artifact_path=result["artifact_path"],
                filename=filename,
                mime_type=mime_type,
            )

            # Update runtime state
            self.runtime_state.mark_summary_success()

            elapsed = time.monotonic() - t0
            logger.info(
                "run_type=attachment_summary chat_id=%s thread_id=%s topic=%s "
                "status=completed duration=%.2fs",
                scope.chat_id,
                scope.thread_id,
                scope.topic_slug,
                elapsed,
            )
        except Exception as e:
            elapsed = time.monotonic() - t0
            logger.exception(
                "run_type=attachment_summary chat_id=%s thread_id=%s topic=%s "
                "status=failed duration=%.2fs error=%s",
                scope.chat_id,
                scope.thread_id,
                scope.topic_slug,
                elapsed,
                e,
            )
            try:
                await self.reply_sender.send_error_reply(
                    chat_id=scope.chat_id,
                    reply_to_message_id=message["message_id"],
                    error_message=str(e),
                )
            except Exception:
                logger.exception("Error sending attachment summary failure reply")
        finally:
            if typing_indicator is not None:
                await typing_indicator.stop()
            if self.run_lock is not None:
                self.run_lock.release(scope.chat_id, scope.thread_id)

    async def _handle_text_message_summary(
        self,
        message: dict,
        scope,
        reply_to_message: dict,
    ) -> None:
        """Handle a summarize command that replies to a plain text message with no time range."""
        assert self.reply_sender is not None
        typing_indicator: _TypingIndicator | None = None

        # Check concurrency lock
        if self.run_lock is not None and not self.run_lock.acquire(scope.chat_id, scope.thread_id):
            try:
                await self.reply_sender.send_already_running_reply(
                    chat_id=scope.chat_id,
                    reply_to_message_id=message["message_id"],
                )
            except Exception:
                logger.exception("Error sending already-running reply")
            return

        self.runtime_state.mark_summary_requested()

        if self.summary_orchestrator is None:
            await self.reply_sender.send_error_reply(
                chat_id=scope.chat_id,
                reply_to_message_id=message["message_id"],
                error_message="Summarization is not available (OpenCode not configured).",
            )
            if self.run_lock is not None:
                self.run_lock.release(scope.chat_id, scope.thread_id)
            return

        from_user = message.get("from")
        user_id = from_user.get("id") if from_user else None

        # Extract text from reply_to_message
        message_text = reply_to_message.get("text")
        if not message_text:
            await self.reply_sender.send_error_reply(
                chat_id=scope.chat_id,
                reply_to_message_id=message["message_id"],
                error_message="The replied message has no text content to summarize.",
            )
            if self.run_lock is not None:
                self.run_lock.release(scope.chat_id, scope.thread_id)
            return

        # Extract sender name from reply_to_message
        from_info = reply_to_message.get("from", {})
        sender_name = from_info.get("first_name") or from_info.get("username")

        logger.info(
            "run_type=text_message_summary chat_id=%s thread_id=%s topic=%s status=running",
            scope.chat_id,
            scope.thread_id,
            scope.topic_slug,
        )
        t0 = time.monotonic()

        try:
            typing_indicator = await self.reply_sender.start_typing_indicator(
                chat_id=scope.chat_id,
                message_thread_id=_message_thread_id(message),
            )

            # Run text message summary
            result = await self.summary_orchestrator.run_text_message_summary(
                message_text=message_text,
                sender_name=sender_name,
                chat_id=scope.chat_id,
                thread_id=scope.thread_id,
                topic_slug=scope.topic_slug,
                requested_by_user_id=user_id,
                trigger_message_id=message["message_id"],
            )

            # Send reply
            await self.reply_sender.send_text_message_summary_reply(
                chat_id=scope.chat_id,
                reply_to_message_id=message["message_id"],
                artifact_path=result["artifact_path"],
            )

            # Update runtime state
            self.runtime_state.mark_summary_success()

            elapsed = time.monotonic() - t0
            logger.info(
                "run_type=text_message_summary chat_id=%s thread_id=%s topic=%s "
                "status=completed duration=%.2fs",
                scope.chat_id,
                scope.thread_id,
                scope.topic_slug,
                elapsed,
            )
        except Exception as e:
            elapsed = time.monotonic() - t0
            logger.exception(
                "run_type=text_message_summary chat_id=%s thread_id=%s topic=%s "
                "status=failed duration=%.2fs error=%s",
                scope.chat_id,
                scope.thread_id,
                scope.topic_slug,
                elapsed,
                e,
            )
            try:
                await self.reply_sender.send_error_reply(
                    chat_id=scope.chat_id,
                    reply_to_message_id=message["message_id"],
                    error_message=str(e),
                )
            except Exception:
                logger.exception("Error sending text message summary failure reply")
        finally:
            if typing_indicator is not None:
                await typing_indicator.stop()
            if self.run_lock is not None:
                self.run_lock.release(scope.chat_id, scope.thread_id)
