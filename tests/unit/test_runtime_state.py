from datetime import datetime, timezone

from app.runtime_state import RuntimeState


def test_runtime_state_to_dict_serializes_datetimes() -> None:
    state = RuntimeState()
    state.mark_message(chat_id=123, timestamp=datetime(2026, 4, 14, 12, 0, tzinfo=timezone.utc))
    payload = state.to_dict()
    assert payload["latest_chat_id"] == 123
    assert isinstance(payload["latest_message_timestamp"], str)
