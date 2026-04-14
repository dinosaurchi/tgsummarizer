from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class TranscriptLine:
    timestamp: datetime
    display_name: str
    text_content: str


def render_markdown(*, title: str, lines: list[TranscriptLine]) -> str:
    output = [f"# {title}", ""]
    for line in lines:
        ts = line.timestamp.isoformat()
        speaker = line.display_name or "Unknown"
        text = line.text_content.strip() or "[empty message]"
        output.append(f"- [{ts}] **{speaker}**: {text}")
    output.append("")
    return "\n".join(output)
