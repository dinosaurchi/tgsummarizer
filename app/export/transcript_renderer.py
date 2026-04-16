from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime

logger = logging.getLogger(__name__)


class _TextExtractor:
    pass


@dataclass(frozen=True)
class TranscriptLine:
    timestamp: datetime
    display_name: str
    text_content: str


def render_markdown(*, title: str, lines: list[TranscriptLine]) -> str:
    """Render transcript lines to markdown (legacy format)."""
    output = [f"# {title}", ""]
    for line in lines:
        ts = line.timestamp.isoformat()
        speaker = line.display_name or "Unknown"
        text = line.text_content.strip() or "[empty message]"
        output.append(f"- [{ts}] **{speaker}**: {text}")
    output.append("")
    return "\n".join(output)


class TranscriptRenderer:
    """Renders Telegram messages to markdown transcript format."""

    def render(
        self,
        messages: list[dict],
        chat_id: int,
        topic: str | None,
        range_start: datetime,
        range_end: datetime,
    ) -> str:
        """Render messages to markdown transcript format.

        Each message dict should have keys matching TelegramMessage model fields:
        - telegram_created_at: datetime
        - from_display_name: str
        - from_username: str | None
        - text_content: str | None
        - has_media: bool
        - media_kind: str | None
        - media_filename: str | None
        """
        output: list[str] = []
        output.append("# Telegram Transcript Export")
        output.append("")
        output.append(f"- Chat ID: {chat_id}")
        output.append(f"- Topic: {topic or 'general'}")
        output.append(f"- Range: {range_start.isoformat()} → {range_end.isoformat()}")
        output.append(f"- Message count: {len(messages)}")
        output.append("")
        output.append("## Messages")
        output.append("")

        for msg in messages:
            ts = msg.get("telegram_created_at")
            if ts is None:
                continue
            ts_str = ts.strftime("%Y-%m-%d %H:%M:%S %z")

            display_name = msg.get("from_display_name") or "Unknown"
            username = msg.get("from_username")
            speaker = f"{display_name} (@{username})" if username else display_name

            text = msg.get("text_content")
            has_media = msg.get("has_media", False)
            media_kind = msg.get("media_kind")
            media_filename = msg.get("media_filename")

            if text:
                output.append(f"[{ts_str}] {speaker}: {text}")
                if has_media and media_kind:
                    media_desc = media_filename or media_kind
                    output.append(f"[{ts_str}] {speaker}: [{media_kind}: {media_desc}]")
            elif has_media and media_kind:
                media_desc = media_filename or media_kind
                output.append(f"[{ts_str}] {speaker}: [{media_kind}: {media_desc}]")

            if text or (has_media and media_kind):
                output.append("----")

        output.append("")
        return "\n".join(output)
