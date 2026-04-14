from __future__ import annotations

import json
import sys

import httpx

from app.config import get_settings
from app.telegram.credential_check import check_telegram_credentials


def main() -> int:
    try:
        settings = get_settings()
    except Exception as exc:
        print(f"[ERROR] Configuration invalid: {exc}", file=sys.stderr)
        return 1

    try:
        result = check_telegram_credentials(settings)
    except httpx.HTTPStatusError as exc:
        print(f"[ERROR] Telegram API returned {exc.response.status_code}: {exc.response.text}", file=sys.stderr)
        return 1
    except httpx.RequestError as exc:
        print(f"[ERROR] Could not reach Telegram API: {exc}", file=sys.stderr)
        return 1
    except RuntimeError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2, sort_keys=True))

    webhook_url = result.get("webhook", {}).get("url", "")
    if webhook_url:
        print(f"\n[WARN] Webhook is configured ({webhook_url!r}). This app uses long polling — clear the webhook first.", file=sys.stderr)
        return 1

    bot = result.get("bot", {})
    print(f"\n[OK] Bot identity: @{bot.get('username')} (id={bot.get('id')}, name={bot.get('first_name')!r})", file=sys.stderr)
    if settings.telegram_test_chat_id:
        chat = result.get("test_chat", {})
        print(f"[OK] Test chat accessible: {chat.get('title', '?')} (type={chat.get('type')})", file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
