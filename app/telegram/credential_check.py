"""Telegram credential verification module."""

from __future__ import annotations

from typing import Any

import httpx

TELEGRAM_API_BASE = "https://api.telegram.org"


def _telegram_url(token: str, method: str) -> str:
    """Build Telegram Bot API URL."""
    return f"{TELEGRAM_API_BASE}/bot{token}/{method}"


def _ensure_ok(response: httpx.Response) -> dict[str, Any]:
    """Ensure response is OK and return parsed JSON."""
    response.raise_for_status()
    payload = response.json()
    if not payload.get("ok"):
        description = payload.get("description", "Unknown Telegram API error")
        raise RuntimeError(description)
    return payload


def check_credentials(token: str) -> dict[str, Any]:
    """Verify Telegram bot credentials.

    Args:
        token: Telegram bot token to verify.

    Returns:
        Structured result dict with bot info, webhook status, etc.

    Raises:
        RuntimeError: If token is invalid or API call fails.
        httpx.HTTPStatusError: If HTTP request fails.
    """
    timeout = httpx.Timeout(15.0, connect=15.0)
    with httpx.Client(timeout=timeout) as client:
        # Call getMe to verify token
        me_payload = _ensure_ok(client.get(_telegram_url(token, "getMe")))

        # Call getWebhookInfo to check webhook status
        webhook_payload = _ensure_ok(client.get(_telegram_url(token, "getWebhookInfo")))

        result: dict[str, Any] = {
            "bot": me_payload["result"],
            "webhook": webhook_payload["result"],
        }

        return result


def format_credential_report(result: dict[str, Any]) -> str:
    """Format credential check result for human-readable output.

    Args:
        result: Result dict from check_credentials().

    Returns:
        Human-readable report string.
    """
    lines = ["=== Telegram Credential Check Report ===", ""]

    bot = result.get("bot", {})
    if bot:
        lines.append(f"Bot: @{bot.get('username', 'N/A')}")
        lines.append(f"  ID: {bot.get('id', 'N/A')}")
        lines.append(f"  Name: {bot.get('first_name', 'N/A')}")
        privacy_disabled = bool(bot.get("can_read_all_group_messages"))
        if privacy_disabled:
            lines.append("  Privacy mode: disabled")
        else:
            lines.append("  Privacy mode: enabled")
        lines.append("")

    webhook = result.get("webhook", {})
    if webhook:
        webhook_url = webhook.get("url", "")
        if webhook_url:
            lines.append(f"⚠️  Webhook configured: {webhook_url}")
            lines.append("   (This app uses long polling - clear webhook first!)")
        else:
            lines.append("✓ No webhook configured (good for long polling mode)")
        lines.append("")

    return "\n".join(lines)


# Backward compatibility alias
def check_telegram_credentials(settings: Any) -> dict[str, Any]:
    """Check Telegram credentials using settings object.

    This is a backward-compatible wrapper that extracts the token
    from a settings object.
    """
    token = settings.telegram_bot_token
    result = check_credentials(token)

    # If test_chat_id is set, check chat access
    test_chat_id = getattr(settings, "telegram_test_chat_id", None)
    if test_chat_id:
        timeout = httpx.Timeout(15.0, connect=15.0)
        with httpx.Client(timeout=timeout) as client:
            chat_payload = _ensure_ok(
                client.get(
                    _telegram_url(token, "getChat"),
                    params={"chat_id": test_chat_id},
                )
            )
            result["test_chat"] = chat_payload["result"]

    return result
