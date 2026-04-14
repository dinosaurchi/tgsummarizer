"""Tests for the structured logging module."""

from __future__ import annotations

import logging
import re

from app.logging import StructuredFormatter, configure_logging


class TestStructuredFormatter:
    def test_format_includes_timestamp(self) -> None:
        """Test that formatted log includes ISO timestamp."""
        formatter = StructuredFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="hello",
            args=None,
            exc_info=None,
        )
        result = formatter.format(record)
        # Should contain an ISO-like timestamp (YYYY-MM-DDTHH:MM:SS)
        assert re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", result)

    def test_format_includes_level(self) -> None:
        """Test that formatted log includes log level."""
        formatter = StructuredFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="hello",
            args=None,
            exc_info=None,
        )
        result = formatter.format(record)
        assert "INFO" in result

    def test_format_includes_logger_name(self) -> None:
        """Test that formatted log includes logger name."""
        formatter = StructuredFormatter()
        record = logging.LogRecord(
            name="app.ingestion",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="hello",
            args=None,
            exc_info=None,
        )
        result = formatter.format(record)
        assert "app.ingestion" in result

    def test_format_includes_message(self) -> None:
        """Test that formatted log includes the message."""
        formatter = StructuredFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="test message content",
            args=None,
            exc_info=None,
        )
        result = formatter.format(record)
        assert "test message content" in result

    def test_format_includes_exception_info(self) -> None:
        """Test that formatted log includes exception traceback when present."""
        formatter = StructuredFormatter()
        try:
            raise ValueError("test error")
        except ValueError:
            import sys

            exc_info = sys.exc_info()

        record = logging.LogRecord(
            name="test",
            level=logging.ERROR,
            pathname="test.py",
            lineno=1,
            msg="error occurred",
            args=None,
            exc_info=exc_info,
        )
        result = formatter.format(record)
        assert "error occurred" in result
        assert "ValueError" in result
        assert "test error" in result

    def test_format_with_extra_fields_in_message(self) -> None:
        """Test that extra fields passed via message formatting are included."""
        formatter = StructuredFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="run_type=export chat_id=123 status=completed",
            args=None,
            exc_info=None,
        )
        result = formatter.format(record)
        assert "run_type=export" in result
        assert "chat_id=123" in result
        assert "status=completed" in result

    def test_format_error_level(self) -> None:
        """Test that ERROR level is properly formatted."""
        formatter = StructuredFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.ERROR,
            pathname="test.py",
            lineno=1,
            msg="something failed",
            args=None,
            exc_info=None,
        )
        result = formatter.format(record)
        assert "ERROR" in result
        assert "something failed" in result

    def test_format_debug_level(self) -> None:
        """Test that DEBUG level is properly formatted."""
        formatter = StructuredFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.DEBUG,
            pathname="test.py",
            lineno=1,
            msg="debug info",
            args=None,
            exc_info=None,
        )
        result = formatter.format(record)
        assert "DEBUG" in result
        assert "debug info" in result


class TestConfigureLogging:
    def test_configure_logging_sets_level(self) -> None:
        """Test that configure_logging sets the root logger level."""
        configure_logging("WARNING")
        root_logger = logging.getLogger()
        assert root_logger.level == logging.WARNING

    def test_configure_logging_info_level(self) -> None:
        """Test that configure_logging INFO level works."""
        configure_logging("INFO")
        root_logger = logging.getLogger()
        assert root_logger.level == logging.INFO

    def test_configure_logging_has_handler(self) -> None:
        """Test that configure_logging adds a handler to root logger."""
        configure_logging("INFO")
        root_logger = logging.getLogger()
        assert len(root_logger.handlers) > 0

    def test_configure_logging_handler_uses_structured_formatter(self) -> None:
        """Test that the handler uses StructuredFormatter."""
        configure_logging("INFO")
        root_logger = logging.getLogger()
        handler = root_logger.handlers[0]
        assert isinstance(handler.formatter, StructuredFormatter)

    def test_noisy_loggers_suppressed(self) -> None:
        """Test that noisy third-party loggers are set to WARNING."""
        configure_logging("DEBUG")
        assert logging.getLogger("httpx").level == logging.WARNING
        assert logging.getLogger("httpcore").level == logging.WARNING
        assert logging.getLogger("asyncpg").level == logging.WARNING
        assert logging.getLogger("sqlalchemy").level == logging.WARNING

    def test_run_logging_includes_required_fields(self) -> None:
        """Test that a run log message includes the required structured fields."""
        formatter = StructuredFormatter()
        record = logging.LogRecord(
            name="app.telegram.update_router",
            level=logging.INFO,
            pathname="update_router.py",
            lineno=1,
            msg=(
                "run_type=export chat_id=-1001 thread_id=123 topic=general "
                "range_start=2026-04-14T00:00:00 range_end=2026-04-14T23:59:59 "
                "status=running"
            ),
            args=None,
            exc_info=None,
        )
        result = formatter.format(record)
        assert "run_type=export" in result
        assert "chat_id=-1001" in result
        assert "thread_id=123" in result
        assert "topic=general" in result
        assert "status=running" in result
        assert "range_start=2026-04-14T00:00:00" in result
        assert "range_end=2026-04-14T23:59:59" in result
