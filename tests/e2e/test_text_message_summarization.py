"""End-to-end test for text message summarization.

Flow:
1. Bot sends a visible long message to the test chat
2. That message is ingested into the DB
3. A synthetic "user replies to that message with @sumbot summarize" update is constructed
4. The update is routed through UpdateRouter.handle_update()
5. _handle_text_message_summary is invoked
6. Orchestrator calls OpenCode to summarize the message text
7. Artifact is written to disk
8. Bot sends a document reply back (via ReplySender)
9. ArtifactRun is marked completed in DB

Requires RUN_E2E_TELEGRAM=1, plus real TELEGRAM_BOT_TOKEN and TELEGRAM_TEST_CHAT_ID.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import select
from telegram import Bot

from app.config import Settings
from app.db.models import ArtifactRun
from app.db.repository import MessageRepository
from app.db.session import async_session_factory
from app.export.transcript_renderer import TranscriptRenderer
from app.ingestion.edit_archive_service import EditArchiveService
from app.ingestion.ingest_service import IngestService
from app.opencode.prompt_builder import PromptBuilder
from app.opencode.result_parser import OpenCodeResultParser
from app.opencode.runner import OpenCodeRunner
from app.runtime_state import RunLock, RuntimeState
from app.summary.artifact_writer import ArtifactWriter
from app.summary.chunk_planner import ChunkPlanner
from app.summary.orchestration import SummaryOrchestrator
from app.telegram.reply_sender import ReplySender
from app.telegram.update_router import UpdateRouter

pytestmark = [pytest.mark.asyncio, pytest.mark.e2e]

LONG_TEST_MESSAGE = (
    "This is a substantial test message that contains enough content for the summarizer "
    "to process and generate a meaningful summary. The message talks about various topics "
    "including software development practices, team collaboration, and project management "
    "approaches. It discusses the importance of writing clean, maintainable code that other "
    "developers can easily understand and modify. The message also emphasizes the value of "
    " thorough testing, code reviews, and continuous integration in maintaining high-quality "
    "software products. Additionally, it covers the significance of clear communication "
    "within teams and the need for proper documentation to ensure knowledge transfer and "
    "onboarding of new team members. The message concludes by highlighting the benefits of "
    "adopting modern development tools and practices to improve productivity and reduce "
    "technical debt over time."
)


@dataclass
class _SyntheticUpdate:
    """Minimal Update-like object for UpdateRouter tests."""

    update_id: int
    payload: dict

    def to_dict(self) -> dict:
        return self.payload


def _require_live_env() -> Settings:
    if os.getenv("RUN_E2E_TELEGRAM") != "1":
        pytest.skip("Set RUN_E2E_TELEGRAM=1 to run live Telegram e2e tests.")

    settings = Settings()
    if settings.telegram_bot_token == "test-token":
        pytest.skip("Live Telegram e2e test requires a real TELEGRAM_BOT_TOKEN.")
    if settings.telegram_test_chat_id is None:
        pytest.skip("Live Telegram e2e test requires TELEGRAM_TEST_CHAT_ID.")
    return settings


def _build_router(settings: Settings, bot: Bot, bot_username: str) -> UpdateRouter:
    repository = MessageRepository()
    runtime_state = RuntimeState()
    ingest_service = IngestService(
        session_factory=async_session_factory,
        runtime_state=runtime_state,
        edit_archive_service=EditArchiveService(repository=repository),
        repository=repository,
    )
    summary_orchestrator = SummaryOrchestrator(
        db_session_factory=async_session_factory,
        repository=repository,
        opencode_runner=OpenCodeRunner(settings),
        result_parser=OpenCodeResultParser(),
        prompt_builder=PromptBuilder(),
        chunk_planner=ChunkPlanner(),
        transcript_renderer=TranscriptRenderer(),
        artifact_writer=ArtifactWriter(settings.artifacts_dir),
        runtime_state=runtime_state,
    )
    router = UpdateRouter(
        ingest_service=ingest_service,
        runtime_state=runtime_state,
        summary_orchestrator=summary_orchestrator,
        run_lock=RunLock(),
        timezone_name=settings.tz,
    )
    router.set_bot_username(bot_username, ReplySender(bot))
    return router


async def _find_run_by_trigger(trigger_message_id: int) -> ArtifactRun | None:
    async with async_session_factory() as db:
        result = await db.execute(
            select(ArtifactRun)
            .where(ArtifactRun.trigger_message_id == trigger_message_id)
            .order_by(ArtifactRun.id.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()


async def test_text_message_summarization() -> None:
    settings = _require_live_env()
    assert settings.telegram_test_chat_id is not None

    bot = Bot(token=settings.telegram_bot_token)
    await bot.initialize()
    try:
        me = await bot.get_me()
        bot_username = settings.telegram_bot_username or me.username or "telesummarizerbot"
        router = _build_router(settings, bot, bot_username)

        now = datetime.now(UTC)
        base_message_id = int(now.timestamp())

        # Step 1: Bot sends a visible long message to the test chat
        long_message = await bot.send_message(
            chat_id=settings.telegram_test_chat_id,
            text=LONG_TEST_MESSAGE,
        )
        long_message_id = long_message.message_id

        # Step 2: Ingest that message into the DB
        ingest_update = {
            "update_id": base_message_id,
            "message": {
                "message_id": long_message_id,
                "chat": {"id": settings.telegram_test_chat_id, "title": "E2E Test Chat"},
                "from": {
                    "id": 900001,
                    "username": "e2e_sender",
                    "first_name": "E2E Sender",
                },
                "date": int(now.timestamp()),
                "text": LONG_TEST_MESSAGE,
                "message_thread_id": None,
            },
        }
        await router.ingest_service.ingest_update(ingest_update)

        # Step 3: Build a synthetic update representing user replying to that message
        # with "@sumbot summarize"
        trigger_text = f"@{bot_username} summarize"
        trigger_message = await bot.send_message(
            chat_id=settings.telegram_test_chat_id,
            text=trigger_text,
            reply_to_message_id=long_message_id,
        )
        trigger_message_id = trigger_message.message_id

        # The synthetic update must include reply_to_message with the original message
        trigger_update = _SyntheticUpdate(
            update_id=trigger_message_id,
            payload={
                "update_id": trigger_message_id,
                "message": {
                    "message_id": trigger_message_id,
                    "chat": {"id": settings.telegram_test_chat_id, "title": "E2E Test Chat"},
                    "from": {"id": 901000, "username": "e2e_driver", "first_name": "E2E"},
                    "date": int(datetime.now(UTC).timestamp()),
                    "text": trigger_text,
                    "message_thread_id": None,
                    "reply_to_message": {
                        "message_id": long_message_id,
                        "chat": {"id": settings.telegram_test_chat_id, "title": "E2E Test Chat"},
                        "from": {
                            "id": 900001,
                            "username": "e2e_sender",
                            "first_name": "E2E Sender",
                        },
                        "date": int(now.timestamp()),
                        "text": LONG_TEST_MESSAGE,
                        "message_thread_id": None,
                    },
                },
            },
        )

        # Step 4: Route the update through UpdateRouter.handle_update()
        await router.handle_update(trigger_update, context=None)

        # Step 5 & 6: Poll DB for ArtifactRun with matching trigger_message_id
        run = await _find_run_by_trigger(trigger_message_id)

        # Step 7 & 8 & 9: Verify status == "completed" and artifact_path exists
        assert run is not None, "ArtifactRun should be created for text message summary"
        assert run.status == "completed", f"Expected status 'completed', got '{run.status}'"
        assert run.reply_message_id is not None, "reply_message_id should be set"
        assert run.artifact_path, "artifact_path should be set"

        artifact_path = Path(run.artifact_path)
        assert artifact_path.exists(), f"Artifact file should exist at {artifact_path}"
        content = artifact_path.read_text(encoding="utf-8")
        assert content.strip(), "Artifact content should not be empty"
        assert "##" in content, "Artifact should contain markdown heading"
    finally:
        await bot.shutdown()
