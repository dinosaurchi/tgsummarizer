"""Logging configuration for the Telegram Topic Summary Bot."""

from __future__ import annotations

import logging
import sys
from datetime import UTC, datetime


class StructuredFormatter(logging.Formatter):
    """Structured log formatter with timestamps."""

    def format(self, record: logging.LogRecord) -> str:
        """Format log record with structured output."""
        timestamp = datetime.now(UTC).isoformat()
        level = record.levelname
        name = record.name
        message = record.getMessage()

        # Add exception info if present
        if record.exc_info:
            exc_text = self.formatException(record.exc_info)
            message = f"{message}\n{exc_text}"

        return f"{timestamp} {level:8s} {name:30s} {message}"


def configure_logging(level: str = "INFO") -> None:
    """Configure Python logging based on LOG_LEVEL from config."""
    log_level = getattr(logging, level.upper(), logging.INFO)

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)

    # Remove existing handlers
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    # Create console handler
    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(log_level)

    # Create formatter
    formatter = StructuredFormatter()
    console_handler.setFormatter(formatter)

    # Add handler to root logger
    root_logger.addHandler(console_handler)

    # Set level for common noisy loggers
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("asyncpg").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy").setLevel(logging.WARNING)
