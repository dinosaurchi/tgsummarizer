"""Tests for the credential check module."""

from __future__ import annotations

from unittest.mock import Mock, patch

import pytest

from app.config import Settings
from app.telegram.credential_check import (
    check_credentials,
    check_telegram_credentials,
    format_credential_report,
)


def _make_response(payload: dict[str, object]) -> Mock:
    """Create a mock HTTP response."""
    response = Mock()
    response.raise_for_status.return_value = None
    response.json.return_value = payload
    return response


class TestCheckCredentials:
    """Tests for the check_credentials function."""

    @patch("app.telegram.credential_check.httpx.Client")
    def test_check_credentials_success(self, mock_client_cls: Mock) -> None:
        """Test successful credential check."""
        client = mock_client_cls.return_value.__enter__.return_value
        client.get.side_effect = [
            _make_response(
                {
                    "ok": True,
                    "result": {
                        "id": 1,
                        "username": "sumbot",
                        "can_read_all_group_messages": True,
                    },
                }
            ),
            _make_response({"ok": True, "result": {"url": ""}}),
        ]

        result = check_credentials("test-token")
        assert result["bot"]["username"] == "sumbot"
        assert result["webhook"]["url"] == ""

    @patch("app.telegram.credential_check.httpx.Client")
    def test_check_credentials_with_webhook(self, mock_client_cls: Mock) -> None:
        """Test credential check with webhook configured."""
        client = mock_client_cls.return_value.__enter__.return_value
        client.get.side_effect = [
            _make_response(
                {
                    "ok": True,
                    "result": {
                        "id": 1,
                        "username": "sumbot",
                        "can_read_all_group_messages": False,
                    },
                }
            ),
            _make_response({"ok": True, "result": {"url": "https://example.com/webhook"}}),
        ]

        result = check_credentials("test-token")
        assert result["webhook"]["url"] == "https://example.com/webhook"

    @patch("app.telegram.credential_check.httpx.Client")
    def test_check_credentials_invalid_token(self, mock_client_cls: Mock) -> None:
        """Test credential check with invalid token."""
        client = mock_client_cls.return_value.__enter__.return_value
        client.get.return_value = _make_response({"ok": False, "description": "Unauthorized"})

        with pytest.raises(RuntimeError, match="Unauthorized"):
            check_credentials("invalid-token")


class TestCheckTelegramCredentials:
    """Tests for the check_telegram_credentials function (backward compat)."""

    @patch("app.telegram.credential_check.httpx.Client")
    def test_check_telegram_credentials_success(self, mock_client_cls: Mock) -> None:
        """Test successful credential check with settings object."""
        client = mock_client_cls.return_value.__enter__.return_value
        client.get.side_effect = [
            _make_response(
                {
                    "ok": True,
                    "result": {
                        "id": 1,
                        "username": "sumbot",
                        "can_read_all_group_messages": True,
                    },
                }
            ),
            _make_response({"ok": True, "result": {"url": ""}}),
        ]

        settings = Settings(
            database_url="postgresql://u:p@localhost:5432/db",
            telegram_bot_token="token",
        )
        result = check_telegram_credentials(settings)
        assert result["bot"]["username"] == "sumbot"

    @patch("app.telegram.credential_check.httpx.Client")
    def test_check_telegram_credentials_with_test_chat(self, mock_client_cls: Mock) -> None:
        """Test credential check with test chat ID."""
        client = mock_client_cls.return_value.__enter__.return_value
        client.get.side_effect = [
            _make_response(
                {
                    "ok": True,
                    "result": {
                        "id": 1,
                        "username": "sumbot",
                        "can_read_all_group_messages": True,
                    },
                }
            ),
            _make_response({"ok": True, "result": {"url": ""}}),
            _make_response({"ok": True, "result": {"id": -1001, "title": "Test"}}),
        ]

        settings = Settings(
            database_url="postgresql://u:p@localhost:5432/db",
            telegram_bot_token="token",
            telegram_test_chat_id=-1001,
        )
        result = check_telegram_credentials(settings)
        assert result["bot"]["username"] == "sumbot"
        assert result["test_chat"]["title"] == "Test"


class TestFormatCredentialReport:
    """Tests for the format_credential_report function."""

    def test_format_report_with_bot_info(self) -> None:
        """Test report formatting with bot info."""
        result = {
            "bot": {
                "username": "testbot",
                "id": 123,
                "first_name": "Test Bot",
                "can_read_all_group_messages": True,
            },
            "webhook": {"url": ""},
        }
        report = format_credential_report(result)
        assert "@testbot" in report
        assert "123" in report
        assert "Test Bot" in report
        assert "No webhook configured" in report
        assert "Privacy mode: disabled" in report

    def test_format_report_with_webhook(self) -> None:
        """Test report formatting with webhook configured."""
        result = {
            "bot": {
                "username": "testbot",
                "id": 123,
                "first_name": "Test Bot",
                "can_read_all_group_messages": False,
            },
            "webhook": {"url": "https://example.com/webhook"},
        }
        report = format_credential_report(result)
        assert "Webhook configured" in report
        assert "https://example.com/webhook" in report
        assert "Privacy mode: enabled" in report

    def test_format_report_empty(self) -> None:
        """Test report formatting with empty result."""
        result = {}
        report = format_credential_report(result)
        assert "Telegram Credential Check Report" in report
