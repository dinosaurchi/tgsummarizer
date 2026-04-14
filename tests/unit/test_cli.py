"""Tests for the CLI."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

from app.cli.main import build_parser


class TestCliParser:
    def test_messages_count_required_args(self) -> None:
        parser = build_parser()
        args = parser.parse_args(
            [
                "messages",
                "count",
                "--chat-id",
                "123",
                "--from",
                "2026-04-14T00:00:00+00:00",
                "--to",
                "2026-04-14T23:59:59+00:00",
            ]
        )
        assert args.subcommand == "count"
        assert args.chat_id == 123
        assert args.range_from == "2026-04-14T00:00:00+00:00"
        assert args.range_to == "2026-04-14T23:59:59+00:00"
        assert args.as_json is False

    def test_messages_count_with_thread_id(self) -> None:
        parser = build_parser()
        args = parser.parse_args(
            [
                "messages",
                "count",
                "--chat-id",
                "123",
                "--thread-id",
                "456",
                "--from",
                "2026-04-14T00:00:00+00:00",
                "--to",
                "2026-04-14T23:59:59+00:00",
            ]
        )
        assert args.thread_id == 456

    def test_messages_count_json(self) -> None:
        parser = build_parser()
        args = parser.parse_args(
            [
                "messages",
                "count",
                "--chat-id",
                "123",
                "--from",
                "2026-04-14T00:00:00+00:00",
                "--to",
                "2026-04-14T23:59:59+00:00",
                "--json",
            ]
        )
        assert args.as_json is True

    def test_messages_chunks(self) -> None:
        parser = build_parser()
        args = parser.parse_args(
            [
                "messages",
                "chunks",
                "--chat-id",
                "123",
                "--from",
                "2026-04-14T00:00:00+00:00",
                "--to",
                "2026-04-14T23:59:59+00:00",
                "--batch-size",
                "100",
            ]
        )
        assert args.subcommand == "chunks"
        assert args.batch_size == 100

    def test_messages_export(self) -> None:
        parser = build_parser()
        args = parser.parse_args(
            [
                "messages",
                "export",
                "--chat-id",
                "123",
                "--from",
                "2026-04-14T00:00:00+00:00",
                "--to",
                "2026-04-14T23:59:59+00:00",
                "--offset",
                "10",
                "--limit",
                "50",
                "--format",
                "md",
                "--stdout",
            ]
        )
        assert args.subcommand == "export"
        assert args.offset == 10
        assert args.limit == 50

    def test_messages_stats(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["messages", "stats"])
        assert args.subcommand == "stats"
        assert args.as_json is False

    def test_messages_stats_json(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["messages", "stats", "--json"])
        assert args.as_json is True


class TestCliCount:
    @pytest.mark.asyncio
    async def test_count_calls_repo(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")

        mock_db = AsyncMock()
        mock_db.__aenter__ = AsyncMock(return_value=mock_db)
        mock_db.__aexit__ = AsyncMock(return_value=False)

        mock_repo = AsyncMock()
        mock_repo.count_messages_in_range = AsyncMock(return_value=42)

        with (
            patch("app.db.repository.MessageRepository", return_value=mock_repo),
            patch("app.cli.messages.MessageRepository", return_value=mock_repo, create=True),
            patch("app.cli.messages.async_session_factory", return_value=mock_db, create=True),
        ):
            from app.cli.messages import run_count

            result = await run_count(
                chat_id=123,
                thread_id=None,
                range_start=datetime(2026, 4, 14, 0, 0, tzinfo=UTC),
                range_end=datetime(2026, 4, 14, 23, 59, tzinfo=UTC),
            )
            assert result == 42


class TestCliStats:
    @pytest.mark.asyncio
    async def test_stats_calls_repo(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")

        mock_db = AsyncMock()
        mock_db.__aenter__ = AsyncMock(return_value=mock_db)
        mock_db.__aexit__ = AsyncMock(return_value=False)

        mock_repo = AsyncMock()
        mock_repo.get_total_message_count = AsyncMock(return_value=100)
        mock_repo.get_total_version_count = AsyncMock(return_value=20)
        mock_repo.get_completed_run_counts = AsyncMock(return_value={"export": 5, "summary": 3})

        with (
            patch("app.db.repository.MessageRepository", return_value=mock_repo),
            patch("app.cli.messages.MessageRepository", return_value=mock_repo, create=True),
            patch("app.cli.messages.async_session_factory", return_value=mock_db, create=True),
        ):
            from app.cli.messages import run_stats

            stats = await run_stats()
            assert stats["total_messages"] == 100
            assert stats["total_versions"] == 20
            assert stats["completed_runs"]["export"] == 5
