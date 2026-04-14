"""Script entrypoint for credential checking.

This module can be run directly with:
    python -m app.scripts.check_credentials
"""

from __future__ import annotations

import json
import sys

import httpx

from app.config import get_settings
from app.telegram.credential_check import check_telegram_credentials, format_credential_report


def main() -> int:
    """Run credential check and print results.

    Returns:
        0 on success, 1 on failure.
    """
    try:
        settings = get_settings()
    except Exception as exc:
        print(f"[ERROR] Configuration invalid: {exc}", file=sys.stderr)
        return 1

    try:
        result = check_telegram_credentials(settings)
    except httpx.HTTPStatusError as exc:
        print(
            f"[ERROR] Telegram API returned {exc.response.status_code}: {exc.response.text}",
            file=sys.stderr,
        )
        return 1
    except httpx.RequestError as exc:
        print(f"[ERROR] Could not reach Telegram API: {exc}", file=sys.stderr)
        return 1
    except RuntimeError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    # Print JSON result
    print(json.dumps(result, indent=2, sort_keys=True))

    # Print human-readable report
    print("\n" + format_credential_report(result), file=sys.stderr)

    # Check webhook status
    webhook_url = result.get("webhook", {}).get("url", "")
    if webhook_url:
        print(
            f"\n[WARN] Webhook is configured ({webhook_url!r}). "
            "This app uses long polling — clear the webhook first.",
            file=sys.stderr,
        )
        return 1

    # Print bot identity
    bot = result.get("bot", {})
    print(
        f"\n[OK] Bot identity: @{bot.get('username')} "
        f"(id={bot.get('id')}, name={bot.get('first_name')!r})",
        file=sys.stderr,
    )
    privacy_disabled = bool(bot.get("can_read_all_group_messages"))
    if not privacy_disabled:
        print(
            "[WARN] Bot privacy mode is enabled. Disable privacy mode in BotFather "
            "so group mention commands are delivered reliably.",
            file=sys.stderr,
        )
        return 1

    print("[OK] Bot privacy mode is disabled", file=sys.stderr)

    # Check test chat if configured
    if settings.telegram_test_chat_id:
        chat = result.get("test_chat", {})
        print(
            f"[OK] Test chat accessible: {chat.get('title', '?')} (type={chat.get('type')})",
            file=sys.stderr,
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
