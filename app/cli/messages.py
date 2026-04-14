from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.db.repository import count_messages, list_messages
from app.db.session import SessionLocal
from app.export.transcript_renderer import TranscriptLine, render_markdown
from app.time_window import parse_time_window, resolve_window_start


@dataclass(frozen=True)
class QueryArgs:
    chat_id: int
    thread_id: int | None
    window: str
    timezone_name: str


def run_count(args: QueryArgs) -> int:
    now = datetime.now(UTC)
    window = parse_time_window(args.window)
    start_at = resolve_window_start(now=now, timezone=ZoneInfo(args.timezone_name), spec=window)
    with SessionLocal() as session:
        return count_messages(
            session=session,
            chat_id=args.chat_id,
            start_at=start_at,
            thread_id=args.thread_id,
        )


def run_export(args: QueryArgs, output_path: Path) -> Path:
    now = datetime.now(UTC)
    window = parse_time_window(args.window)
    start_at = resolve_window_start(now=now, timezone=ZoneInfo(args.timezone_name), spec=window)
    with SessionLocal() as session:
        messages = list_messages(
            session=session,
            chat_id=args.chat_id,
            start_at=start_at,
            thread_id=args.thread_id,
        )
    lines = [
        TranscriptLine(
            timestamp=item.telegram_created_at,
            display_name=item.display_name,
            text_content=item.text_content,
        )
        for item in messages
    ]
    content = render_markdown(title="Export", lines=lines)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")
    return output_path
