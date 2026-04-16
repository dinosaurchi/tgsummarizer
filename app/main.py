"""Process entrypoint for the Telegram Topic Summary Bot."""

from __future__ import annotations

import logging
import os
import sys
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import uvicorn
from fastapi import FastAPI

from app import __version__
from app.api.routes_checks import router as checks_router
from app.api.routes_health import router as health_router
from app.api.routes_readyz import router as readyz_router
from app.api.routes_state import router as state_router
from app.config import get_settings
from app.logging import configure_logging
from app.runtime_state import RunLock, RuntimeState

if TYPE_CHECKING:
    from app.telegram.bot_runner import BotRunner

logger = logging.getLogger(__name__)

# Load settings and configure logging
settings = get_settings()
configure_logging(settings.log_level)
runtime_state = RuntimeState()

_bot_runner: BotRunner | None = None


def print_startup_banner() -> None:
    """Print startup banner with bot information."""
    # Extract database display name
    db_url = settings.database_url
    db_display = db_url.split("@")[-1] if "@" in db_url else "N/A"

    banner = f"""
╔══════════════════════════════════════════════════════════════╗
║          Telegram Topic Summary Bot v{__version__:<20s}           ║
╠══════════════════════════════════════════════════════════════╣
║  API Host:     {settings.api_host:<46s}  ║
║  API Port:     {settings.api_port:<46d}  ║
║  Timezone:     {settings.tz:<46s}  ║
║  Log Level:    {settings.log_level:<46s}  ║
║  Database:     {db_display:<46s}  ║
║  Artifacts:    {settings.artifacts_dir:<46s}  ║
║  OpenCode:     {settings.opencode_bin:<46s}  ║
╚══════════════════════════════════════════════════════════════╝
"""
    print(banner, file=sys.stderr)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Application lifespan handler — starts and stops the Telegram bot."""
    global _bot_runner

    logger.info("Starting Telegram Topic Summary Bot...")
    print_startup_banner()

    # Wire up services and start the Telegram bot
    from app.db.repository import MessageRepository
    from app.db.session import async_session_factory
    from app.export.export_service import ExportService
    from app.export.transcript_renderer import TranscriptRenderer
    from app.ingestion.edit_archive_service import EditArchiveService
    from app.ingestion.ingest_service import IngestService
    from app.opencode.prompt_builder import PromptBuilder
    from app.opencode.result_parser import OpenCodeResultParser
    from app.opencode.runner import OpenCodeRunner
    from app.summary.artifact_writer import ArtifactWriter
    from app.summary.attachment_processor import AttachmentProcessor
    from app.summary.chunk_planner import ChunkPlanner
    from app.summary.orchestration import SummaryOrchestrator
    from app.telegram.bot_runner import BotRunner
    from app.telegram.topic_title_resolver import TopicTitleResolver
    from app.telegram.update_router import UpdateRouter

    repository = MessageRepository()
    edit_archive_service = EditArchiveService(repository=repository)
    topic_title_resolver = TopicTitleResolver(session_factory=async_session_factory)
    ingest_service = IngestService(
        session_factory=async_session_factory,
        runtime_state=runtime_state,
        edit_archive_service=edit_archive_service,
        repository=repository,
    )
    export_service = ExportService(
        db_session_factory=async_session_factory,
        artifacts_dir=settings.artifacts_dir,
        repository=repository,
    )

    # OpenCode integration: validate at startup (warn but don't fail)
    opencode_runner = OpenCodeRunner(settings)
    opencode_result_parser = OpenCodeResultParser()
    opencode_prompt_builder = PromptBuilder()
    chunk_planner = ChunkPlanner()
    transcript_renderer = TranscriptRenderer()
    artifact_writer = ArtifactWriter(settings.artifacts_dir)

    try:
        await opencode_runner.validate()
        logger.info("OpenCode preflight passed: binary and config validated")
    except Exception as e:
        logger.warning("OpenCode preflight failed: %s (summarize will not be available)", e)

    summary_orchestrator = SummaryOrchestrator(
        db_session_factory=async_session_factory,
        repository=repository,
        opencode_runner=opencode_runner,
        result_parser=opencode_result_parser,
        prompt_builder=opencode_prompt_builder,
        chunk_planner=chunk_planner,
        transcript_renderer=transcript_renderer,
        artifact_writer=artifact_writer,
        runtime_state=runtime_state,
    )

    run_lock = RunLock()
    _bot_runner = BotRunner(settings, None, runtime_state=runtime_state)

    try:
        await _bot_runner.start()
        logger.info("Telegram bot started successfully")
    except Exception:
        logger.warning("Telegram bot failed to start (continuing without bot)", exc_info=True)
        _bot_runner = None

    if _bot_runner is not None:
        attachment_processor = AttachmentProcessor(
            bot=_bot_runner._bot,
            temp_dir=os.path.join(settings.artifacts_dir, "temp-attachments"),
        )
    else:
        attachment_processor = None

    update_router = UpdateRouter(
        ingest_service=ingest_service,
        runtime_state=runtime_state,
        export_service=export_service,
        summary_orchestrator=summary_orchestrator,
        run_lock=run_lock,
        timezone_name=settings.tz,
        topic_title_resolver=topic_title_resolver,
        attachment_processor=attachment_processor,
    )
    if _bot_runner is not None:
        _bot_runner.update_router = update_router
        # set_bot_username was a no-op during start() because the router
        # didn't exist yet — call it now that both are wired up.
        if _bot_runner.bot_username is not None:
            from app.telegram.reply_sender import ReplySender

            update_router.set_bot_username(
                _bot_runner.bot_username,
                ReplySender(_bot_runner._bot),
            )

    yield

    # Graceful shutdown
    if _bot_runner is not None:
        await _bot_runner.stop()
    logger.info("Shutting down...")


# Create FastAPI app
app = FastAPI(
    title="Telegram Topic Summary Bot",
    version=__version__,
    lifespan=lifespan,
)
app.state.runtime_state = runtime_state
app.state.settings = settings

# Include routers
app.include_router(health_router)
app.include_router(readyz_router)
app.include_router(state_router)
app.include_router(checks_router)


def main() -> None:
    """Main entry point — start the FastAPI server (with bot via lifespan)."""
    uvicorn.run(
        "app.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=False,
    )


if __name__ == "__main__":
    main()
