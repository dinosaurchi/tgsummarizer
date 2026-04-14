"""Scope resolver — determines chat/thread/topic context from Telegram updates."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ResolvedScope:
    chat_id: int
    thread_id: int | None  # None means whole group
    topic_slug: str  # e.g. "backend-bugs" or "general" or "group"


def slugify_topic(title: str) -> str:
    """Convert thread title to URL-safe slug.

    Lowercase, replace non-alphanumeric with hyphens, strip, max 50 chars.
    """
    lowered = title.strip().lower()
    cleaned = re.sub(r"[^a-z0-9]+", "-", lowered)
    cleaned = cleaned.strip("-")
    cleaned = cleaned[:50].rstrip("-")
    return cleaned or "group"


def resolve_scope(update: dict, thread_title: str | None = None) -> ResolvedScope:
    """Resolve the scope (chat, thread, topic) from a Telegram update dict.

    If message_thread_id is present and non-zero → that topic.
    If no thread context → whole group (topic_slug = "general").
    """
    message = update.get("message") or update.get("edited_message") or {}
    chat = message.get("chat", {}) or {}
    chat_id = chat.get("id", 0)
    thread_id = message.get("message_thread_id")

    if thread_id is not None and thread_id != 0:
        if thread_title:
            slug = slugify_topic(thread_title)
        else:
            # Try to get from the message's thread_title field
            msg_thread_title = message.get("thread_title")
            slug = slugify_topic(msg_thread_title) if msg_thread_title else f"thread-{thread_id}"
        return ResolvedScope(chat_id=chat_id, thread_id=thread_id, topic_slug=slug)

    return ResolvedScope(chat_id=chat_id, thread_id=None, topic_slug="general")
