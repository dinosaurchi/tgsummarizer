"""Root test configuration — ensures TELEGRAM_BOT_TOKEN is always available."""

import os

# Safety net: ensure TELEGRAM_BOT_TOKEN is set for all tests.
os.environ.setdefault("TELEGRAM_BOT_TOKEN", "test-token")
