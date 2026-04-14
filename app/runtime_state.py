from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class RuntimeState:
    started_at: datetime = field(default_factory=utcnow)
    last_poll_at: datetime | None = None
    last_update_id: int | None = None
    latest_message_timestamp: datetime | None = None
    latest_chat_id: int | None = None
    latest_summary_request_at: datetime | None = None
    latest_summary_success_at: datetime | None = None
    latest_summary_failure_at: datetime | None = None
    last_telegram_error: str | None = None
    last_opencode_error: str | None = None

    def mark_poll(self, update_id: int | None = None) -> None:
        self.last_poll_at = utcnow()
        if update_id is not None:
            self.last_update_id = update_id

    def mark_message(self, *, chat_id: int, timestamp: datetime) -> None:
        self.latest_chat_id = chat_id
        self.latest_message_timestamp = timestamp

    def mark_summary_requested(self) -> None:
        self.latest_summary_request_at = utcnow()

    def mark_summary_success(self) -> None:
        self.latest_summary_success_at = utcnow()
        self.last_opencode_error = None

    def mark_summary_failure(self, message: str) -> None:
        self.latest_summary_failure_at = utcnow()
        self.last_opencode_error = message

    def to_dict(self) -> dict[str, object]:
        result = asdict(self)
        for key, value in list(result.items()):
            if isinstance(value, datetime):
                result[key] = value.isoformat()
        return result
