"""Tests for runtime state updates (expanded for Pass 2)."""

from datetime import UTC, datetime

from app.runtime_state import RuntimeState


def test_runtime_state_to_dict_serializes_datetimes() -> None:
    state = RuntimeState()
    state.mark_message(chat_id=123, timestamp=datetime(2026, 4, 14, 12, 0, tzinfo=UTC))
    payload = state.to_dict()
    assert payload["latest_chat_id"] == 123
    assert isinstance(payload["latest_message_timestamp"], str)


def test_mark_poll_sets_timestamp() -> None:
    state = RuntimeState()
    state.mark_poll(update_id=42)
    assert state.last_poll_timestamp is not None
    assert state.last_update_id == 42


def test_mark_poll_without_update_id() -> None:
    state = RuntimeState()
    state.mark_poll()
    assert state.last_poll_timestamp is not None
    assert state.last_update_id is None


def test_mark_message_updates_fields() -> None:
    state = RuntimeState()
    ts = datetime(2026, 4, 14, 10, 30, tzinfo=UTC)
    state.mark_message(chat_id=-1001, timestamp=ts)
    assert state.latest_chat_id == -1001
    assert state.latest_message_timestamp == ts


def test_mark_summary_requested() -> None:
    state = RuntimeState()
    state.mark_summary_requested()
    assert state.latest_summary_request_timestamp is not None


def test_mark_summary_success() -> None:
    state = RuntimeState()
    state.last_opencode_error = "some error"
    state.mark_summary_success()
    assert state.latest_summary_success_timestamp is not None
    assert state.last_opencode_error is None


def test_mark_export_success() -> None:
    state = RuntimeState()
    state.mark_export_success()
    assert state.latest_export_success_timestamp is not None


def test_mark_summary_failure() -> None:
    state = RuntimeState()
    state.mark_summary_failure("LLM timeout")
    assert state.last_opencode_error == "LLM timeout"


def test_to_dict_all_keys_present() -> None:
    state = RuntimeState()
    d = state.to_dict()
    expected_keys = {
        "start_time",
        "last_poll_timestamp",
        "last_update_id",
        "latest_message_timestamp",
        "latest_summary_request_timestamp",
        "latest_summary_success_timestamp",
        "latest_export_success_timestamp",
        "latest_chat_id",
        "last_telegram_error",
        "last_opencode_error",
        "polling_active",
        "bot_username",
        "bot_id",
    }
    assert set(d.keys()) == expected_keys


def test_aliases() -> None:
    state = RuntimeState()
    assert state.started_at == state.start_time
    assert state.last_poll_at is None  # initially None
    assert state.latest_ingested_message_timestamp is None
    assert state.latest_summary_request_at is None
    assert state.latest_summary_success_at is None
