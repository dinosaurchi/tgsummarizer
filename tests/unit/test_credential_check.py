from unittest.mock import Mock, patch

from app.config import Settings
from app.telegram.credential_check import check_telegram_credentials


def _make_response(payload: dict[str, object]) -> Mock:
    response = Mock()
    response.raise_for_status.return_value = None
    response.json.return_value = payload
    return response


@patch("app.telegram.credential_check.httpx.Client")
def test_check_telegram_credentials(mock_client_cls: Mock) -> None:
    client = mock_client_cls.return_value.__enter__.return_value
    client.get.side_effect = [
        _make_response({"ok": True, "result": {"id": 1, "username": "sumbot"}}),
        _make_response({"ok": True, "result": {"url": ""}}),
        _make_response({"ok": True, "result": {"id": -1001, "title": "Test"}}),
    ]

    settings = Settings(
        DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/db",
        TELEGRAM_BOT_TOKEN="token",
        TELEGRAM_TEST_CHAT_ID="-1001",
    )
    result = check_telegram_credentials(settings)
    assert result["bot"]["username"] == "sumbot"
    assert result["test_chat"]["title"] == "Test"
