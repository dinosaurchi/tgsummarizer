"""Manual live end-to-end summary test against the real Telegram bot stack.

This test is intentionally not part of normal CI. It requires:
- a live PostgreSQL/database configuration
- a valid Telegram bot token and test chat id
- a working OpenCode runtime/configuration

The flow is a pragmatic hybrid:
- send a few visible seed messages to the test chat as the bot
- seed matching recent messages through the app's ingestion layer
- invoke the summarize command through the real update router and real bot client
- verify a completed summary artifact run with a Telegram reply message id

Why hybrid? Telegram bots do not receive their own outgoing messages as incoming updates,
and this repo does not have a separate user-account credential for sending a real human
command message. This test still exercises the real summarization and reply path.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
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


async def test_live_recent_one_minute_summary() -> None:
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
        visible_seed_lines = [
            "e2e seed alpha: discuss deployment rollback window",
            "e2e seed beta: confirm summarize 1m covers these messages",
            "e2e seed gamma: verify summary reply is posted as attachment",
        ]

        for index, text in enumerate(visible_seed_lines, start=1):
            await bot.send_message(chat_id=settings.telegram_test_chat_id, text=text)

            seed_update = {
                "update_id": base_message_id + index,
                "message": {
                    "message_id": base_message_id + index,
                    "chat": {"id": settings.telegram_test_chat_id, "title": "E2E Test Chat"},
                    "from": {
                        "id": 900000 + index,
                        "username": f"e2e_user_{index}",
                        "first_name": f"E2E{index}",
                    },
                    "date": int((now - timedelta(seconds=45 - (index * 10))).timestamp()),
                    "text": text,
                    "message_thread_id": None,
                },
            }
            await router.ingest_service.ingest_update(seed_update)

        trigger_text = f"@{router.bot_username} summarize 1m"
        trigger_message = await bot.send_message(
            chat_id=settings.telegram_test_chat_id,
            text=trigger_text,
        )
        trigger_message_id = trigger_message.message_id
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
                },
            },
        )

        await router.handle_update(trigger_update, context=None)

        run = await _find_run_by_trigger(trigger_message_id)
        assert run is not None
        assert run.status == "completed"
        assert run.reply_message_id is not None
        assert run.artifact_path

        artifact_path = Path(run.artifact_path)
        assert artifact_path.exists()
        content = artifact_path.read_text(encoding="utf-8")
        assert content.strip()
        assert "##" in content
    finally:
        await bot.shutdown()
