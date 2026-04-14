from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.db.repository import MessageRepository
from app.db.session import async_session_factory
from app.export.transcript_renderer import TranscriptLine, render_markdown
from app.time_window import parse_time_window, resolve_window_start


@dataclass(frozen=True)
class QueryArgs:
    chat_id: int
    thread_id: int | None
    window: str
    timezone_name: str


async def run_count(args: QueryArgs) -> int:
    now = datetime.now(UTC)
    window = parse_time_window(args.window)
    start_at = resolve_window_start(now=now, timezone=ZoneInfo(args.timezone_name), spec=window)
    repo = MessageRepository()
    async with async_session_factory() as session:
        return await repo.count_messages_in_range(
            db=session,
            chat_id=args.chat_id,
            thread_id=args.thread_id,
            range_start=start_at,
            range_end=None,
        )


async def run_export(args: QueryArgs, output_path: Path) -> Path:
    now = datetime.now(UTC)
    window = parse_time_window(args.window)
    start_at = resolve_window_start(now=now, timezone=ZoneInfo(args.timezone_name), spec=window)
    repo = MessageRepository()
    async with async_session_factory() as session:
        messages = await repo.get_messages_in_range(
            db=session,
            chat_id=args.chat_id,
            thread_id=args.thread_id,
            range_start=start_at,
            range_end=None,
            offset=None,
            limit=None,
        )
    lines = [
        TranscriptLine(
            timestamp=item.telegram_created_at,
            display_name=item.from_display_name,
            text_content=item.text_content or "",
        )
        for item in messages
    ]
    content = render_markdown(title="Export", lines=lines)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")
    return output_path
