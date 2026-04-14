"""Artifact writer — writes summary/export files to the artifacts directory."""

from __future__ import annotations

import logging
import shutil
from datetime import datetime
from pathlib import Path

from app.export.file_namer import FileNamer

logger = logging.getLogger(__name__)


class ArtifactWriter:
    """Writes summary and export artifacts to the filesystem."""

    def __init__(self, artifacts_dir: str) -> None:
        self.artifacts_dir = Path(artifacts_dir)
        self._file_namer = FileNamer()

    def _ensure_dir(self) -> None:
        """Create the artifacts directory if it does not exist."""
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)

    def write_summary(self, topic_slug: str, content: str, timestamp: datetime) -> str:
        """Write summary markdown to artifacts directory.

        Returns the absolute path of the written file.
        """
        self._ensure_dir()
        filename = self._file_namer.summary_filename(topic_slug, timestamp)
        path = self.artifacts_dir / filename
        path.write_text(content, encoding="utf-8")
        return str(path)

    def write_export(self, topic_slug: str, content: str, timestamp: datetime) -> str:
        """Write export markdown to artifacts directory."""
        self._ensure_dir()
        filename = self._file_namer.export_filename(topic_slug, timestamp)
        path = self.artifacts_dir / filename
        path.write_text(content, encoding="utf-8")
        return str(path)

    def cleanup_temp_files(self, temp_dir: str) -> None:
        """Clean up temporary working files."""
        path = Path(temp_dir)
        if path.exists() and path.is_dir():
            shutil.rmtree(path, ignore_errors=True)


# Legacy module-level helper (preserved for backward compatibility)
def write_summary(*, output_dir: Path, topic_name: str, content: str, at: datetime) -> Path:
    """Write summary content to a file (legacy helper)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    from app.export.file_namer import build_artifact_name

    filename = build_artifact_name(kind="summary", topic_name=topic_name, at=at)
    output_path = output_dir / filename
    output_path.write_text(content, encoding="utf-8")
    return output_path
