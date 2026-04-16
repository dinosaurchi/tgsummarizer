"""Async repository layer for database operations."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ArtifactRun, TelegramMessage, TelegramMessageVersion


class MessageRepository:
    """Async repository for message and artifact database operations."""

    async def upsert_message(
        self, db: AsyncSession, message_data: dict[str, Any]
    ) -> TelegramMessage:
        """Insert or update a message. Returns the persisted TelegramMessage."""
        chat_id = message_data["chat_id"]
        message_id = message_data["message_id"]

        result = await db.execute(
            select(TelegramMessage).where(
                TelegramMessage.chat_id == chat_id,
                TelegramMessage.message_id == message_id,
            )
        )
        msg = result.scalar_one_or_none()

        if msg is not None:
            for key, value in message_data.items():
                if hasattr(msg, key):
                    setattr(msg, key, value)
        else:
            # Filter message_data to only include fields that exist on the model
            valid_fields = {k: v for k, v in message_data.items() if hasattr(TelegramMessage, k)}
            msg = TelegramMessage(**valid_fields)
            db.add(msg)

        await db.flush()
        await db.refresh(msg)
        return msg

    async def get_message(
        self, db: AsyncSession, chat_id: int, message_id: int
    ) -> TelegramMessage | None:
        """Get a single message by chat_id and message_id."""
        result = await db.execute(
            select(TelegramMessage).where(
                TelegramMessage.chat_id == chat_id,
                TelegramMessage.message_id == message_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_messages_in_range(
        self,
        db: AsyncSession,
        chat_id: int,
        thread_id: int | None,
        range_start: datetime | None,
        range_end: datetime | None,
        offset: int | None = None,
        limit: int | None = None,
    ) -> list[TelegramMessage]:
        """Get messages in a time range for export."""
        query = select(TelegramMessage).where(
            TelegramMessage.chat_id == chat_id,
            TelegramMessage.is_deleted.is_(False),
        )
        if thread_id is not None:
            query = query.where(TelegramMessage.message_thread_id == thread_id)
        if range_start is not None:
            query = query.where(TelegramMessage.telegram_created_at >= range_start)
        if range_end is not None:
            query = query.where(TelegramMessage.telegram_created_at <= range_end)
        query = query.order_by(
            TelegramMessage.telegram_created_at.asc(),
            TelegramMessage.message_id.asc(),
        )
        if offset is not None:
            query = query.offset(offset)
        if limit is not None:
            query = query.limit(limit)
        result = await db.execute(query)
        return list(result.scalars().all())

    async def count_messages_in_range(
        self,
        db: AsyncSession,
        chat_id: int,
        thread_id: int | None,
        range_start: datetime | None,
        range_end: datetime | None,
    ) -> int:
        """Count messages in a time range."""
        query: Select[tuple[int]] = (
            select(func.count())
            .select_from(TelegramMessage)
            .where(
                TelegramMessage.chat_id == chat_id,
                TelegramMessage.is_deleted.is_(False),
            )
        )
        if thread_id is not None:
            query = query.where(TelegramMessage.message_thread_id == thread_id)
        if range_start is not None:
            query = query.where(TelegramMessage.telegram_created_at >= range_start)
        if range_end is not None:
            query = query.where(TelegramMessage.telegram_created_at <= range_end)
        result = await db.execute(query)
        return int(result.scalar_one())

    async def archive_version(
        self,
        db: AsyncSession,
        chat_id: int,
        message_id: int,
        source_event_type: str,
        version_data: dict[str, Any],
    ) -> TelegramMessageVersion:
        """Archive a version of a message."""
        latest = await self.get_latest_version_no(db, chat_id, message_id)
        version_no = (latest or 0) + 1

        version = TelegramMessageVersion(
            chat_id=chat_id,
            message_id=message_id,
            version_no=version_no,
            source_event_type=source_event_type,
            **version_data,
        )
        db.add(version)
        await db.flush()
        await db.refresh(version)
        return version

    async def get_latest_version_no(
        self, db: AsyncSession, chat_id: int, message_id: int
    ) -> int | None:
        """Get the latest version number for a message."""
        result = await db.execute(
            select(func.max(TelegramMessageVersion.version_no)).where(
                TelegramMessageVersion.chat_id == chat_id,
                TelegramMessageVersion.message_id == message_id,
            )
        )
        return result.scalar_one()

    async def create_artifact_run(self, db: AsyncSession, run_data: dict[str, Any]) -> ArtifactRun:
        """Create a new artifact run."""
        run = ArtifactRun(**run_data)
        db.add(run)
        await db.flush()
        await db.refresh(run)
        return run

    async def update_artifact_run(
        self, db: AsyncSession, run_id: int, **kwargs: Any
    ) -> ArtifactRun | None:
        """Update an artifact run by id."""
        result = await db.execute(select(ArtifactRun).where(ArtifactRun.id == run_id))
        run = result.scalar_one_or_none()
        if run is None:
            return None
        for key, value in kwargs.items():
            if hasattr(run, key):
                setattr(run, key, value)
        await db.flush()
        await db.refresh(run)
        return run

    async def update_artifact_run_by_path(
        self, db: AsyncSession, artifact_path: str, **kwargs: Any
    ) -> ArtifactRun | None:
        """Update the most recent completed artifact run matching artifact_path."""
        result = await db.execute(
            select(ArtifactRun)
            .where(ArtifactRun.artifact_path == artifact_path)
            .order_by(ArtifactRun.id.desc())
            .limit(1)
        )
        run = result.scalar_one_or_none()
        if run is None:
            return None
        for key, value in kwargs.items():
            if hasattr(run, key):
                setattr(run, key, value)
        await db.flush()
        await db.refresh(run)
        return run

    async def get_total_message_count(self, db: AsyncSession) -> int:
        """Get total number of messages."""
        result = await db.execute(select(func.count()).select_from(TelegramMessage))
        return int(result.scalar_one())

    async def get_total_version_count(self, db: AsyncSession) -> int:
        """Get total number of archived versions."""
        result = await db.execute(select(func.count()).select_from(TelegramMessageVersion))
        return int(result.scalar_one())

    async def get_completed_run_counts(self, db: AsyncSession) -> dict[str, int]:
        """Get counts of completed summary and export runs."""
        result = await db.execute(
            select(ArtifactRun.run_type, func.count())
            .where(ArtifactRun.status == "completed")
            .group_by(ArtifactRun.run_type)
        )
        return {row[0]: int(row[1]) for row in result.all()}
