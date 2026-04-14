from __future__ import annotations

from typing import Any

import httpx

from app.config import Settings


def _telegram_url(settings: Settings, method: str) -> str:
    return f"{settings.telegram_api_base}/bot{settings.telegram_bot_token}/{method}"


def _ensure_ok(response: httpx.Response) -> dict[str, Any]:
    response.raise_for_status()
    payload = response.json()
    if not payload.get("ok"):
        description = payload.get("description", "Unknown Telegram API error")
        raise RuntimeError(description)
    return payload


def check_telegram_credentials(settings: Settings) -> dict[str, Any]:
    timeout = httpx.Timeout(15.0, connect=15.0)
    with httpx.Client(timeout=timeout) as client:
        me_payload = _ensure_ok(client.get(_telegram_url(settings, "getMe")))
        webhook_payload = _ensure_ok(client.get(_telegram_url(settings, "getWebhookInfo")))
        result: dict[str, Any] = {
            "bot": me_payload["result"],
            "webhook": webhook_payload["result"],
        }
        if settings.telegram_test_chat_id:
            chat_payload = _ensure_ok(
                client.get(
                    _telegram_url(settings, "getChat"),
                    params={"chat_id": settings.telegram_test_chat_id},
                )
            )
            result["test_chat"] = chat_payload["result"]
        return result
