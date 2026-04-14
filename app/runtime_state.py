"""In-memory state tracker for the Telegram Topic Summary Bot."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime


def utcnow() -> datetime:
    """Get current UTC time."""
    return datetime.now(UTC)


@dataclass
class RuntimeState:
    """In-memory runtime state tracker.

    Tracks various timestamps and state information for the bot.
    No persistence needed - all state is in-memory only.
    """

    start_time: datetime = field(default_factory=utcnow)
    last_poll_timestamp: datetime | None = None
    last_update_id: int | None = None
    latest_message_timestamp: datetime | None = None
    latest_summary_request_timestamp: datetime | None = None
    latest_summary_success_timestamp: datetime | None = None
    latest_export_success_timestamp: datetime | None = None
    latest_chat_id: int | None = None
    last_telegram_error: str | None = None
    last_opencode_error: str | None = None
    polling_active: bool = False
    bot_username: str | None = None
    bot_id: int | None = None

    @property
    def started_at(self) -> datetime:
        """Alias for start_time."""
        return self.start_time

    @property
    def last_poll_at(self) -> datetime | None:
        """Alias for last_poll_timestamp."""
        return self.last_poll_timestamp

    @property
    def latest_ingested_message_timestamp(self) -> datetime | None:
        """Alias for latest_message_timestamp."""
        return self.latest_message_timestamp

    @property
    def latest_summary_request_at(self) -> datetime | None:
        """Alias for latest_summary_request_timestamp."""
        return self.latest_summary_request_timestamp

    @property
    def latest_summary_success_at(self) -> datetime | None:
        """Alias for latest_summary_success_timestamp."""
        return self.latest_summary_success_timestamp

    def mark_poll(self, update_id: int | None = None) -> None:
        """Mark that a poll cycle occurred."""
        self.last_poll_timestamp = utcnow()
        if update_id is not None:
            self.last_update_id = update_id

    def mark_message(self, *, chat_id: int, timestamp: datetime) -> None:
        """Mark that a message was ingested."""
        self.latest_chat_id = chat_id
        self.latest_message_timestamp = timestamp

    def mark_summary_requested(self) -> None:
        """Mark that a summary was requested."""
        self.latest_summary_request_timestamp = utcnow()

    def mark_summary_success(self) -> None:
        """Mark that a summary was successfully generated."""
        self.latest_summary_success_timestamp = utcnow()
        self.last_opencode_error = None

    def mark_export_success(self) -> None:
        """Mark that an export was successfully generated."""
        self.latest_export_success_timestamp = utcnow()

    def mark_summary_failure(self, message: str) -> None:
        """Mark that a summary generation failed."""
        self.last_opencode_error = message

    def to_dict(self) -> dict[str, object]:
        """Convert state to dictionary for JSON serialization."""
        result = asdict(self)
        for key, value in list(result.items()):
            if isinstance(value, datetime):
                result[key] = value.isoformat()
        return result


class RunLock:
    """Simple in-memory per-(chat_id, thread_id) concurrency guard."""

    def __init__(self) -> None:
        self._active: set[tuple[int, int | None]] = set()

    def acquire(self, chat_id: int, thread_id: int | None) -> bool:
        """Try to acquire a lock. Returns True if acquired, False if already held."""
        key = (chat_id, thread_id)
        if key in self._active:
            return False
        self._active.add(key)
        return True

    def release(self, chat_id: int, thread_id: int | None) -> None:
        """Release a previously acquired lock."""
        key = (chat_id, thread_id)
        self._active.discard(key)
