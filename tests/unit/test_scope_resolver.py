"""Tests for the scope resolver."""

import pytest

from app.telegram.scope_resolver import ResolvedScope, resolve_scope, slugify_topic


class TestResolveScope:
    def test_thread_context(self) -> None:
        update = {
            "message": {
                "message_id": 1,
                "chat": {"id": -1001},
                "message_thread_id": 42,
            }
        }
        scope = resolve_scope(update)
        assert scope.chat_id == -1001
        assert scope.thread_id == 42
        assert scope.topic_slug == "thread-42"

    def test_thread_context_with_title(self) -> None:
        update = {
            "message": {
                "message_id": 1,
                "chat": {"id": -1001},
                "message_thread_id": 42,
            }
        }
        scope = resolve_scope(update, thread_title="Backend Bugs")
        assert scope.topic_slug == "backend-bugs"

    def test_no_thread_whole_group(self) -> None:
        update = {
            "message": {
                "message_id": 1,
                "chat": {"id": -1001},
            }
        }
        scope = resolve_scope(update)
        assert scope.chat_id == -1001
        assert scope.thread_id is None
        assert scope.topic_slug == "general"

    def test_thread_id_zero_is_whole_group(self) -> None:
        update = {
            "message": {
                "message_id": 1,
                "chat": {"id": -1001},
                "message_thread_id": 0,
            }
        }
        scope = resolve_scope(update)
        assert scope.thread_id is None
        assert scope.topic_slug == "general"

    def test_edited_message(self) -> None:
        update = {
            "edited_message": {
                "message_id": 1,
                "chat": {"id": -1001},
                "message_thread_id": 99,
            }
        }
        scope = resolve_scope(update)
        assert scope.chat_id == -1001
        assert scope.thread_id == 99
        assert scope.topic_slug == "thread-99"

    def test_message_with_thread_title_field(self) -> None:
        update = {
            "message": {
                "message_id": 1,
                "chat": {"id": -1001},
                "message_thread_id": 42,
                "thread_title": "General Discussion",
            }
        }
        scope = resolve_scope(update)
        assert scope.topic_slug == "general-discussion"


class TestSlugifyTopic:
    def test_simple(self) -> None:
        assert slugify_topic("Backend Bugs") == "backend-bugs"

    def test_special_chars(self) -> None:
        assert slugify_topic("Hello, World!") == "hello-world"

    def test_numbers(self) -> None:
        assert slugify_topic("Topic 123") == "topic-123"

    def test_multiple_spaces(self) -> None:
        assert slugify_topic("  Hello   World  ") == "hello-world"

    def test_only_special_chars(self) -> None:
        assert slugify_topic("!!!") == "group"

    def test_empty_string(self) -> None:
        assert slugify_topic("") == "group"

    def test_max_50_chars(self) -> None:
        long_title = "a" * 100
        result = slugify_topic(long_title)
        assert len(result) <= 50

    def test_max_50_with_hyphens(self) -> None:
        title = "word " * 30  # long title with spaces
        result = slugify_topic(title)
        assert len(result) <= 50

    def test_unicode_stripped(self) -> None:
        assert slugify_topic("café résumé") == "caf-r-sum"


class TestResolvedScope:
    def test_frozen(self) -> None:
        scope = ResolvedScope(chat_id=-1001, thread_id=42, topic_slug="test")
        # Should be frozen (immutable)
        with pytest.raises(AttributeError):
            scope.chat_id = -1002  # type: ignore[misc]
