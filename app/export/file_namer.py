from __future__ import annotations

import re
from datetime import datetime


def slugify_topic(value: str) -> str:
    lowered = value.strip().lower()
    cleaned = re.sub(r"[^a-z0-9]+", "-", lowered)
    cleaned = cleaned.strip("-")
    return cleaned or "group"


def build_artifact_name(*, kind: str, topic_name: str, at: datetime) -> str:
    topic_slug = slugify_topic(topic_name)
    timestamp = at.strftime("%Y%m%d-%H%M%S")
    return f"{kind}-{topic_slug}-{timestamp}.md"
