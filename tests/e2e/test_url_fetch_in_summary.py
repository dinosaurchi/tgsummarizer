"""E2E test: URL content is fetched and reflected in the summary artifact.

No messages are sent to Telegram. The flow:
1. Seed one substantive message (containing a public URL) directly via IngestService.
2. Inject a synthetic @bot summarize trigger via UpdateRouter.handle_update().
3. Assert the produced artifact references content fetched from the URL.

Uses https://example.com — a stable IANA domain with predictable content
("Example Domain", "illustrative examples") that requires no authentication
and returns plain HTML without JavaScript rendering.

Requires: RUN_E2E_TELEGRAM=1, live DB, working OpenCode.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy import select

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
from app.telegram.update_router import UpdateRouter

pytestmark = [pytest.mark.asyncio, pytest.mark.e2e]

# A stable IANA domain — always returns readable HTML, no auth required.
_PUBLIC_URL = "https://example.com"
_PUBLIC_URL_KEYWORDS = ["example domain", "example.com", "illustrative", "iana"]

_TEST_CHAT_ID = -1003808962832
_TEST_THREAD_ID = 2


def _require_live_env() -> Settings:
    if os.getenv("RUN_E2E_TELEGRAM") != "1":
        pytest.skip("Set RUN_E2E_TELEGRAM=1 to run this e2e test.")
    settings = Settings()
    if settings.telegram_bot_token == "test-token":
        pytest.skip("Requires a real TELEGRAM_BOT_TOKEN.")
    return settings


def _make_reply_sender_mock() -> MagicMock:
    mock = MagicMock()
    mock.acknowledge_message = AsyncMock()
    mock.send_summary_reply = AsyncMock(return_value=99999)
    mock.send_error_reply = AsyncMock()
    mock.start_typing_indicator = AsyncMock(return_value=MagicMock(stop=AsyncMock()))
    return mock


def _build_router(settings: Settings, reply_sender_mock: MagicMock) -> UpdateRouter:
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
    router.bot_username = "telesummarizerbot"
    router.reply_sender = reply_sender_mock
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


async def test_summary_fetches_url_content() -> None:
    """Summary artifact must reference content fetched from a public URL.

    Uses https://example.com which is always accessible, JS-free, and has
    stable content ('Example Domain', 'illustrative examples').
    """
    settings = _require_live_env()

    reply_sender_mock = _make_reply_sender_mock()
    router = _build_router(settings, reply_sender_mock)

    now = datetime.now(UTC)
    base_id = int(now.timestamp())

    # Seed: one message containing the public URL
    seed_update = {
        "update_id": base_id,
        "message": {
            "message_id": base_id,
            "chat": {"id": _TEST_CHAT_ID, "title": "Test Bots", "type": "supergroup"},
            "from": {
                "id": 999001,
                "is_bot": False,
                "username": "test_andy",
                "first_name": "Andy",
            },
            "date": int((now - timedelta(minutes=5)).timestamp()),
            "text": (
                f"Here is a useful reference for our docs: {_PUBLIC_URL} "
                f"— everyone should bookmark this."
            ),
            "message_thread_id": _TEST_THREAD_ID,
        },
    }
    await router.ingest_service.ingest_update(seed_update)

    # Trigger: synthetic @bot summarize (10m window covers the seed)
    trigger_id = base_id + 1
    trigger_update = {
        "update_id": trigger_id,
        "message": {
            "message_id": trigger_id,
            "chat": {"id": _TEST_CHAT_ID, "title": "Test Bots", "type": "supergroup"},
            "from": {
                "id": 999002,
                "is_bot": False,
                "username": "test_driver",
                "first_name": "Driver",
            },
            "date": int(now.timestamp()),
            "text": "@telesummarizerbot summarize 10m",
            "message_thread_id": _TEST_THREAD_ID,
        },
    }

    from telegram import Update

    await router.handle_update(Update.de_json(trigger_update, None), context=MagicMock())

    # Verify the run completed
    run = await _find_run_by_trigger(trigger_id)
    assert run is not None, "No ArtifactRun found for trigger message"
    assert run.status == "completed", f"Run status: {run.status}"
    assert run.artifact_path, "No artifact path recorded"

    artifact_path = Path(run.artifact_path)
    assert artifact_path.exists(), f"Artifact file not found: {artifact_path}"

    content = artifact_path.read_text(encoding="utf-8")
    print("\n--- ARTIFACT CONTENT ---")
    print(content)
    print("------------------------")

    assert content.strip(), "Artifact is empty"
    assert "##" in content, "Artifact has no sections"

    # The summary must reference content actually fetched from the URL.
    # example.com page text: "Example Domain — This domain is for use in
    # illustrative examples in documents."
    assert any(
        keyword in content.lower() for keyword in _PUBLIC_URL_KEYWORDS
    ), (
        f"Summary does not reference URL content from {_PUBLIC_URL}. "
        f"Expected one of {_PUBLIC_URL_KEYWORDS}.\nGot:\n{content}"
    )
