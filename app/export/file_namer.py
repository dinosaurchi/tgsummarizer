from __future__ import annotations

import re
from datetime import datetime


def slugify_topic(value: str) -> str:
    """Convert a topic name to a URL-safe slug."""
    lowered = value.strip().lower()
    cleaned = re.sub(r"[^a-z0-9]+", "-", lowered)
    cleaned = cleaned.strip("-")
    return cleaned or "group"


def build_artifact_name(*, kind: str, topic_name: str, at: datetime) -> str:
    """Build an artifact filename: {kind}-{topic_slug}-{timestamp}.md"""
    topic_slug = slugify_topic(topic_name)
    timestamp = at.strftime("%Y%m%d-%H%M%S")
    return f"{kind}-{topic_slug}-{timestamp}.md"


class FileNamer:
    """Generates deterministic filenames for exports and summaries."""

    def export_filename(self, topic_slug: str, timestamp: datetime) -> str:
        """Generate: export-<topic>-<timestamp>.md"""
        ts = timestamp.strftime("%Y%m%d-%H%M%S")
        return f"export-{topic_slug}-{ts}.md"

    def summary_filename(self, topic_slug: str, timestamp: datetime) -> str:
        """Generate: summary-<topic>-<timestamp>.md"""
        ts = timestamp.strftime("%Y%m%d-%H%M%S")
        return f"summary-{topic_slug}-{ts}.md"
