"""Tests for the Telegram message normalizer."""

from __future__ import annotations

from app.ingestion.normalizer import (
    _build_display_name,
    _detect_media,
    _ts_from_telegram,
    normalize_message,
    normalize_update_type,
)

# ── normalize_update_type ─────────────────────────────────────────────


class TestNormalizeUpdateType:
    def test_message(self) -> None:
        assert normalize_update_type({"message": {}}) == "message"

    def test_edited_message(self) -> None:
        assert normalize_update_type({"edited_message": {}}) == "edited_message"

    def test_channel_post(self) -> None:
        assert normalize_update_type({"channel_post": {}}) == "unknown"

    def test_callback_query(self) -> None:
        assert normalize_update_type({"callback_query": {}}) == "unknown"

    def test_empty_update(self) -> None:
        assert normalize_update_type({}) == "unknown"


# ── _ts_from_telegram ────────────────────────────────────────────────


class TestTsFromTelegram:
    def test_unix_timestamp(self) -> None:
        result = _ts_from_telegram(1744636800)
        assert result is not None
        assert result.tzinfo is not None
        assert result.year == 2025  # 1744636800 = 2025-04-14

    def test_string_timestamp(self) -> None:
        result = _ts_from_telegram("1744636800")
        assert result is not None

    def test_none(self) -> None:
        assert _ts_from_telegram(None) is None


# ── _build_display_name ──────────────────────────────────────────────


class TestBuildDisplayName:
    def test_first_and_last(self) -> None:
        result = _build_display_name({"first_name": "Alice", "last_name": "Smith"})
        assert result == "Alice Smith"

    def test_first_only(self) -> None:
        result = _build_display_name({"first_name": "Alice"})
        assert result == "Alice"

    def test_no_name_uses_username(self) -> None:
        result = _build_display_name({"username": "alicebot"})
        assert result == "alicebot"

    def test_none_returns_unknown(self) -> None:
        assert _build_display_name(None) == "Unknown"

    def test_empty_dict_returns_unknown(self) -> None:
        assert _build_display_name({}) == "Unknown"


# ── _detect_media ────────────────────────────────────────────────────


class TestDetectMedia:
    def test_no_media(self) -> None:
        assert _detect_media({"text": "hello"}) == (False, None, None)

    def test_photo(self) -> None:
        assert _detect_media({"photo": [{"file_id": "abc"}]}) == (True, "photo", None)

    def test_document_with_filename(self) -> None:
        assert _detect_media({"document": {"file_id": "xyz", "file_name": "report.pdf"}}) == (
            True,
            "document",
            "report.pdf",
        )

    def test_video(self) -> None:
        assert _detect_media({"video": {"file_id": "vid"}}) == (True, "video", None)

    def test_video_with_filename(self) -> None:
        assert _detect_media({"video": {"file_id": "vid", "file_name": "clip.mp4"}}) == (
            True,
            "video",
            "clip.mp4",
        )

    def test_audio(self) -> None:
        assert _detect_media({"audio": {"file_id": "aud"}}) == (True, "audio", None)

    def test_voice(self) -> None:
        assert _detect_media({"voice": {"file_id": "vo"}}) == (True, "voice", None)

    def test_sticker(self) -> None:
        assert _detect_media({"sticker": {"file_id": "st"}}) == (True, "sticker", None)

    def test_video_note(self) -> None:
        assert _detect_media({"video_note": {"file_id": "vn"}}) == (True, "video_note", None)

    def test_animation(self) -> None:
        assert _detect_media({"animation": {"file_id": "an"}}) == (True, "animation", None)

    def test_priority_order(self) -> None:
        # photo appears before video in _MEDIA_FIELDS
        result = _detect_media({"photo": [{}], "video": {}})
        assert result == (True, "photo", None)


# ── normalize_message ────────────────────────────────────────────────


def _make_message_update(
    message_id: int = 42,
    text: str | None = "Hello",
    chat_id: int = -1001,
    chat_title: str = "Test Group",
    thread_id: int | None = None,
    from_user_id: int = 999,
    from_username: str = "alice",
    from_first: str = "Alice",
    from_last: str | None = "Smith",
    date: int = 1744636800,
    edit_date: int | None = None,
    media: dict | None = None,
    caption: str | None = None,
) -> dict:
    """Helper to build a Telegram update dict with a message."""
    msg: dict = {
        "message_id": message_id,
        "chat": {"id": chat_id, "title": chat_title},
        "from": {
            "id": from_user_id,
            "username": from_username,
            "first_name": from_first,
        },
        "date": date,
    }
    if from_last:
        msg["from"]["last_name"] = from_last
    if thread_id is not None:
        msg["message_thread_id"] = thread_id
    if text is not None:
        msg["text"] = text
    if caption is not None:
        msg["caption"] = caption
    if edit_date is not None:
        msg["edit_date"] = edit_date
    if media is not None:
        msg.update(media)
    return {"update_id": 1, "message": msg}


class TestNormalizeMessage:
    def test_basic_text_message(self) -> None:
        update = _make_message_update()
        result = normalize_message(update)

        assert result["chat_id"] == -1001
        assert result["chat_title"] == "Test Group"
        assert result["message_id"] == 42
        assert result["from_user_id"] == 999
        assert result["from_username"] == "alice"
        assert result["from_display_name"] == "Alice Smith"
        assert result["text_content"] == "Hello"
        assert result["has_media"] is False
        assert result["media_kind"] is None
        assert result["telegram_created_at"] is not None
        assert result["telegram_edited_at"] is None
        assert result["raw_json"]["text"] == "Hello"

    def test_message_with_thread(self) -> None:
        update = _make_message_update(thread_id=123)
        result = normalize_message(update)
        assert result["message_thread_id"] == 123

    def test_edited_message(self) -> None:
        update = {
            "update_id": 2,
            "edited_message": {
                "message_id": 42,
                "chat": {"id": -1001},
                "from": {"id": 999, "first_name": "Alice", "last_name": "Smith"},
                "date": 1744636800,
                "edit_date": 1744636860,
                "text": "Updated text",
            },
        }
        result = normalize_message(update)
        assert result["text_content"] == "Updated text"
        assert result["telegram_edited_at"] is not None

    def test_photo_message(self) -> None:
        update = _make_message_update(
            text=None,
            caption="Nice photo",
            media={"photo": [{"file_id": "abc"}]},
        )
        result = normalize_message(update)
        assert result["has_media"] is True
        assert result["media_kind"] == "photo"
        assert result["text_content"] == "Nice photo"

    def test_document_message(self) -> None:
        update = _make_message_update(
            text=None,
            media={"document": {"file_id": "xyz", "file_name": "report.pdf"}},
        )
        result = normalize_message(update)
        assert result["has_media"] is True
        assert result["media_kind"] == "document"
        assert result["media_filename"] == "report.pdf"

    def test_empty_update_returns_empty_dict(self) -> None:
        result = normalize_message({"update_id": 1})
        assert result == {}

    def test_channel_post_returns_empty_dict(self) -> None:
        result = normalize_message({"update_id": 1, "channel_post": {"text": "hi"}})
        assert result == {}

    def test_caption_text_fallback(self) -> None:
        update = _make_message_update(
            text=None,
            caption="A caption",
        )
        result = normalize_message(update)
        assert result["text_content"] == "A caption"

    def test_no_from_field(self) -> None:
        update = {
            "update_id": 1,
            "message": {
                "message_id": 1,
                "chat": {"id": -1001},
                "date": 1744636800,
                "text": "anonymous",
            },
        }
        result = normalize_message(update)
        assert result["from_display_name"] == "Unknown"

    def test_thread_title_from_forum_topic_created_in_reply(self) -> None:
        """Test thread_title extracted from reply_to_message.forum_topic_created."""
        update = {
            "update_id": 1,
            "message": {
                "message_id": 1,
                "chat": {"id": -1001},
                "from": {"id": 999, "first_name": "Alice"},
                "date": 1744636800,
                "text": "First message in topic",
                "message_thread_id": 42,
                "reply_to_message": {
                    "message_id": 0,
                    "forum_topic_created": {"name": "Backend Bugs"},
                },
            },
        }
        result = normalize_message(update)
        assert result["thread_title"] == "Backend Bugs"

    def test_thread_title_from_message_forum_topic_created(self) -> None:
        """Test thread_title extracted from message.forum_topic_created directly."""
        update = {
            "update_id": 1,
            "message": {
                "message_id": 1,
                "chat": {"id": -1001},
                "from": {"id": 999, "first_name": "Alice"},
                "date": 1744636800,
                "text": "First message",
                "message_thread_id": 42,
                "forum_topic_created": {"name": "General Discussion"},
            },
        }
        result = normalize_message(update)
        assert result["thread_title"] == "General Discussion"

    def test_thread_title_from_reply_thread_title(self) -> None:
        """Test thread_title extracted from reply_to_message.thread_title."""
        update = {
            "update_id": 1,
            "message": {
                "message_id": 2,
                "chat": {"id": -1001},
                "from": {"id": 999, "first_name": "Bob"},
                "date": 1744636800,
                "text": "Reply in topic",
                "message_thread_id": 42,
                "reply_to_message": {
                    "message_id": 1,
                    "thread_title": "Feature Requests",
                },
            },
        }
        result = normalize_message(update)
        assert result["thread_title"] == "Feature Requests"

    def test_thread_title_priority_reply_forum_over_reply_thread(self) -> None:
        """Test that forum_topic_created takes priority over reply thread_title."""
        update = {
            "update_id": 1,
            "message": {
                "message_id": 1,
                "chat": {"id": -1001},
                "from": {"id": 999, "first_name": "Alice"},
                "date": 1744636800,
                "text": "First message",
                "message_thread_id": 42,
                "reply_to_message": {
                    "message_id": 0,
                    "forum_topic_created": {"name": "Bug Reports"},
                    "thread_title": "Old Title",
                },
            },
        }
        result = normalize_message(update)
        assert result["thread_title"] == "Bug Reports"

    def test_no_thread_title_when_none_available(self) -> None:
        """Test thread_title is None when no source provides it."""
        update = _make_message_update()
        result = normalize_message(update)
        assert result["thread_title"] is None

    def test_reply_to_photo_extracts_file_id(self) -> None:
        """Photo reply: check reply_to_has_media, kind='photo', and file_id."""
        update = {
            "update_id": 1,
            "message": {
                "message_id": 2,
                "chat": {"id": -1001},
                "from": {"id": 999, "first_name": "Alice"},
                "date": 1744636800,
                "text": "Nice!",
                "reply_to_message": {
                    "message_id": 1,
                    "photo": [{"file_id": "small"}, {"file_id": "large_photo_id"}],
                },
            },
        }
        result = normalize_message(update)
        assert result["reply_to_has_media"] is True
        assert result["reply_to_media_kind"] == "photo"
        assert result["reply_to_file_id"] == "large_photo_id"
        assert result["reply_to_mime_type"] == "image/jpeg"

    def test_reply_to_document_extracts_file_id_and_mime_type(self) -> None:
        """Document reply → reply_to_media_kind='document', reply_to_file_id, reply_to_mime_type."""
        update = {
            "update_id": 1,
            "message": {
                "message_id": 2,
                "chat": {"id": -1001},
                "from": {"id": 999, "first_name": "Alice"},
                "date": 1744636800,
                "text": "Got it!",
                "reply_to_message": {
                    "message_id": 1,
                    "document": {
                        "file_id": "doc_abc123",
                        "mime_type": "application/pdf",
                        "file_name": "report.pdf",
                    },
                },
            },
        }
        result = normalize_message(update)
        assert result["reply_to_has_media"] is True
        assert result["reply_to_media_kind"] == "document"
        assert result["reply_to_file_id"] == "doc_abc123"
        assert result["reply_to_mime_type"] == "application/pdf"

    def test_reply_to_text_message_no_attachment_fields(self) -> None:
        """Reply to plain text → reply_to_has_media=False."""
        update = {
            "update_id": 1,
            "message": {
                "message_id": 2,
                "chat": {"id": -1001},
                "from": {"id": 999, "first_name": "Alice"},
                "date": 1744636800,
                "text": "Agreed.",
                "reply_to_message": {
                    "message_id": 1,
                    "text": "Plain text message",
                },
            },
        }
        result = normalize_message(update)
        assert result["reply_to_has_media"] is False
        assert result["reply_to_media_kind"] is None
        assert result["reply_to_file_id"] is None
        assert result["reply_to_mime_type"] is None

    def test_no_reply_returns_none_fields(self) -> None:
        """No reply_to_message → all reply_to_* fields are None."""
        update = _make_message_update()
        result = normalize_message(update)
        assert result["reply_to_message_id"] is None
        assert result["reply_to_has_media"] is False
        assert result["reply_to_media_kind"] is None
        assert result["reply_to_file_id"] is None
        assert result["reply_to_mime_type"] is None
