from __future__ import annotations

from datetime import datetime
from pathlib import Path

from app.export.file_namer import build_artifact_name


def write_summary(*, output_dir: Path, topic_name: str, content: str, at: datetime) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    filename = build_artifact_name(kind="summary", topic_name=topic_name, at=at)
    output_path = output_dir / filename
    output_path.write_text(content, encoding="utf-8")
    return output_path
