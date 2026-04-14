from __future__ import annotations

import json

from app.config import get_settings
from app.telegram.credential_check import check_telegram_credentials


def main() -> int:
    settings = get_settings()
    result = check_telegram_credentials(settings)
    print(json.dumps(result, indent=2, sort_keys=True))
    webhook_url = result.get("webhook", {}).get("url", "")
    if webhook_url:
        raise SystemExit("Webhook is configured. This baseline expects long polling for v1.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
