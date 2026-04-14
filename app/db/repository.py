from __future__ import annotations

from datetime import datetime

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.db.models import TelegramMessage


def build_messages_query(
    *,
    chat_id: int,
    start_at: datetime,
    thread_id: int | None,
) -> Select[tuple[TelegramMessage]]:
    query = select(TelegramMessage).where(
        TelegramMessage.chat_id == chat_id,
        TelegramMessage.telegram_created_at >= start_at,
    )
    if thread_id is None:
        query = query.where(TelegramMessage.message_thread_id.is_(None))
    else:
        query = query.where(TelegramMessage.message_thread_id == thread_id)
    return query.order_by(
        TelegramMessage.telegram_created_at.asc(), TelegramMessage.message_id.asc()
    )


def count_messages(
    *, session: Session, chat_id: int, start_at: datetime, thread_id: int | None
) -> int:
    base = build_messages_query(chat_id=chat_id, start_at=start_at, thread_id=thread_id).subquery()
    return int(session.execute(select(func.count()).select_from(base)).scalar_one())


def list_messages(
    *,
    session: Session,
    chat_id: int,
    start_at: datetime,
    thread_id: int | None,
    limit: int | None = None,
) -> list[TelegramMessage]:
    query = build_messages_query(chat_id=chat_id, start_at=start_at, thread_id=thread_id)
    if limit is not None:
        query = query.limit(limit)
    return list(session.execute(query).scalars().all())
