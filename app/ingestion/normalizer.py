"""Telegram message normalizer — extracts structured data from raw Telegram updates."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

_MEDIA_FIELDS = [
    "photo",
    "video",
    "document",
    "audio",
    "video_note",
    "sticker",
    "voice",
    "animation",
    "video_message",
]


def _ts_from_telegram(date_value: int | str | None) -> datetime | None:
    """Convert a Telegram API date (unix timestamp) to a timezone-aware datetime."""
    if date_value is None:
        return None
    return datetime.fromtimestamp(int(date_value), tz=UTC)


def _build_display_name(from_info: dict[str, Any] | None) -> str:
    """Build a display name from the 'from' field of a Telegram message."""
    if from_info is None:
        return "Unknown"
    first = from_info.get("first_name", "") or ""
    last = from_info.get("last_name", "") or ""
    name = f"{first} {last}".strip()
    return name or from_info.get("username", "") or "Unknown"


def _detect_media(message: dict[str, Any]) -> tuple[bool, str | None, str | None]:
    """Detect media presence, kind, and filename from a message dict.

    Returns (has_media, media_kind, media_filename).
    """
    for kind in _MEDIA_FIELDS:
        if kind in message and message[kind] is not None:
            filename: str | None = None
            if kind == "document" and isinstance(message["document"], dict):
                filename = message["document"].get("file_name")
            elif kind == "video" and isinstance(message["video"], dict):
                filename = message["video"].get("file_name")
            elif kind == "audio" and isinstance(message["audio"], dict):
                filename = message["audio"].get("file_name")
            return (True, kind, filename)
    return (False, None, None)


def _detect_reply_media(
    reply_to: dict[str, Any],
) -> tuple[bool, str | None, str | None, str | None, str | None]:
    """Detect media presence, kind, filename, file_id, and mime_type from a reply_to_message dict.

    Returns (has_media, media_kind, media_filename, file_id, mime_type).
    """
    for kind in _MEDIA_FIELDS:
        if kind not in reply_to or reply_to[kind] is None:
            continue

        filename: str | None = None
        file_id: str | None = None
        mime_type: str | None = None

        media_obj = reply_to[kind]

        if kind == "photo":
            # Get largest photo size's file_id (last item in photo array)
            if isinstance(media_obj, list) and len(media_obj) > 0:
                largest = media_obj[-1]
                if isinstance(largest, dict):
                    file_id = largest.get("file_id")
            elif isinstance(media_obj, dict):
                file_id = media_obj.get("file_id")
            # Telegram photo objects never carry mime_type; they are always JPEG
            mime_type = "image/jpeg"
            filename = "photo.jpg"
        elif isinstance(media_obj, dict) and kind in (
            "document",
            "video",
            "audio",
            "voice",
            "video_note",
        ):
            filename = media_obj.get("file_name")
            file_id = media_obj.get("file_id")
            mime_type = media_obj.get("mime_type")

        return (True, kind, filename, file_id, mime_type)

    return (False, None, None, None, None)


def normalize_message(update: dict[str, Any]) -> dict[str, Any]:
    """Extract structured message data from a Telegram Update dict.

    Handles both new messages and edited messages.
    """
    # Determine which key carries the message payload
    if "edited_message" in update:
        message = update["edited_message"]
    elif "message" in update:
        message = update["message"]
    else:
        return {}

    chat = message.get("chat", {}) or {}
    from_info = message.get("from") or {}
    reply_to = message.get("reply_to_message") or {}

    text_content: str | None = message.get("text")
    if text_content is None:
        text_content = message.get("caption")

    has_media, media_kind, media_filename = _detect_media(message)

    # Detect reply_to_message media
    (
        reply_to_has_media,
        reply_to_media_kind,
        reply_to_media_filename,
        reply_to_file_id,
        reply_to_mime_type,
    ) = _detect_reply_media(reply_to)

    # Thread title from reply_to_message.forum_topic_created (for first message in a topic)
    thread_title: str | None = None
    forum_topic = reply_to.get("forum_topic_created") or {}
    if forum_topic:
        thread_title = forum_topic.get("name")

    # Also check message.forum_topic_created directly (for topic creation events)
    if thread_title is None:
        msg_forum_topic = message.get("forum_topic_created") or {}
        if msg_forum_topic:
            thread_title = msg_forum_topic.get("name")

    # Fall back to reply_to_message.message_thread_id for context
    if thread_title is None and reply_to:
        reply_thread_title = reply_to.get("thread_title")
        if reply_thread_title:
            thread_title = reply_thread_title

    return {
        "chat_id": chat.get("id"),
        "chat_title": chat.get("title"),
        "message_id": message.get("message_id"),
        "message_thread_id": message.get("message_thread_id"),
        "thread_title": thread_title,
        "from_user_id": from_info.get("id"),
        "from_username": from_info.get("username"),
        "from_display_name": _build_display_name(from_info),
        "text_content": text_content,
        "has_media": has_media,
        "media_kind": media_kind,
        "media_filename": media_filename,
        "telegram_created_at": _ts_from_telegram(message.get("date")),
        "telegram_edited_at": _ts_from_telegram(message.get("edit_date")),
        "raw_json": message,
        "reply_to_message_id": reply_to.get("message_id") if reply_to else None,
        "reply_to_has_media": reply_to_has_media,
        "reply_to_media_kind": reply_to_media_kind,
        "reply_to_media_filename": reply_to_media_filename,
        "reply_to_file_id": reply_to_file_id,
        "reply_to_mime_type": reply_to_mime_type,
    }


def normalize_update_type(update: dict[str, Any]) -> str:
    """Determine the type of a Telegram Update.

    Returns:
        'message' for new messages,
        'edited_message' for edited messages,
        'unknown' for unsupported types (channel posts, etc.).
    """
    if "message" in update:
        return "message"
    if "edited_message" in update:
        return "edited_message"
    return "unknown"
