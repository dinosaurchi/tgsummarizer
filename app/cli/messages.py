from __future__ import annotations

from datetime import datetime
from typing import Any


async def run_count(
    chat_id: int,
    thread_id: int | None,
    range_start: datetime,
    range_end: datetime,
) -> int:
    """Count messages in range."""
    from app.db.repository import MessageRepository
    from app.db.session import async_session_factory

    repo = MessageRepository()
    async with async_session_factory() as session:
        return await repo.count_messages_in_range(
            db=session,
            chat_id=chat_id,
            thread_id=thread_id,
            range_start=range_start,
            range_end=range_end,
        )


async def run_chunks(
    chat_id: int,
    thread_id: int | None,
    range_start: datetime,
    range_end: datetime,
    batch_size: int = 200,
) -> list[dict[str, Any]]:
    """Compute chunk plan for messages in range."""
    from app.db.repository import MessageRepository
    from app.db.session import async_session_factory

    repo = MessageRepository()
    async with async_session_factory() as session:
        total = await repo.count_messages_in_range(
            db=session,
            chat_id=chat_id,
            thread_id=thread_id,
            range_start=range_start,
            range_end=range_end,
        )

        # Get actual range boundaries from first/last messages
        messages = await repo.get_messages_in_range(
            db=session,
            chat_id=chat_id,
            thread_id=thread_id,
            range_start=range_start,
            range_end=range_end,
            offset=0,
            limit=1,
        )
        first_ts = (
            messages[0].telegram_created_at.isoformat() if messages else range_start.isoformat()
        )

        if total > 0:
            last_msgs = await repo.get_messages_in_range(
                db=session,
                chat_id=chat_id,
                thread_id=thread_id,
                range_start=range_start,
                range_end=range_end,
                offset=total - 1,
                limit=1,
            )
            last_ts = (
                last_msgs[0].telegram_created_at.isoformat() if last_msgs else range_end.isoformat()
            )
        else:
            last_ts = range_end.isoformat()

    chunks: list[dict[str, Any]] = []
    num_chunks = max(1, (total + batch_size - 1) // batch_size)
    for i in range(num_chunks):
        offset = i * batch_size
        limit = min(batch_size, total - offset)
        chunk_count = limit
        chunks.append(
            {
                "chunk_index": i,
                "offset": offset,
                "limit": limit,
                "message_count": chunk_count,
                "range_start": first_ts if i == 0 else None,
                "range_end": last_ts if i == num_chunks - 1 else None,
            }
        )
    return chunks


async def run_export_stdout(
    chat_id: int,
    thread_id: int | None,
    range_start: datetime,
    range_end: datetime,
    offset: int = 0,
    limit: int = 200,
) -> str:
    """Query messages and render markdown to stdout."""
    from app.db.repository import MessageRepository
    from app.db.session import async_session_factory
    from app.export.transcript_renderer import TranscriptRenderer

    repo = MessageRepository()
    async with async_session_factory() as session:
        messages = await repo.get_messages_in_range(
            db=session,
            chat_id=chat_id,
            thread_id=thread_id,
            range_start=range_start,
            range_end=range_end,
            offset=offset,
            limit=limit,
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

    renderer = TranscriptRenderer()
    return renderer.render(
        messages=msg_dicts,
        chat_id=chat_id,
        topic=None,
        range_start=range_start,
        range_end=range_end,
    )


async def run_stats() -> dict[str, Any]:
    """Get overall message statistics."""
    from app.db.repository import MessageRepository
    from app.db.session import async_session_factory

    repo = MessageRepository()
    async with async_session_factory() as session:
        total_messages = await repo.get_total_message_count(session)
        total_versions = await repo.get_total_version_count(session)
        completed_runs = await repo.get_completed_run_counts(session)

    return {
        "total_messages": total_messages,
        "total_versions": total_versions,
        "completed_runs": completed_runs,
    }
