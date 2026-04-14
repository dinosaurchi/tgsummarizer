"""Tests for the artifact writer."""

from __future__ import annotations

from datetime import UTC, datetime

from app.summary.artifact_writer import ArtifactWriter


class TestArtifactWriter:
    def test_write_summary_file(self, tmp_path) -> None:
        """Test writing a summary file."""
        writer = ArtifactWriter(str(tmp_path))
        ts = datetime(2026, 4, 14, 12, 30, tzinfo=UTC)
        path = writer.write_summary("backend-bugs", "Summary content", ts)
        assert "summary-backend-bugs" in path
        assert path.endswith(".md")

        import os

        assert os.path.exists(path)
        with open(path) as f:
            assert f.read() == "Summary content"

    def test_write_export_file(self, tmp_path) -> None:
        """Test writing an export file."""
        writer = ArtifactWriter(str(tmp_path))
        ts = datetime(2026, 4, 14, 12, 30, tzinfo=UTC)
        path = writer.write_export("general", "Export content", ts)
        assert "export-general" in path
        assert path.endswith(".md")

        import os

        assert os.path.exists(path)
        with open(path) as f:
            assert f.read() == "Export content"

    def test_cleanup_temp_files(self, tmp_path) -> None:
        """Test cleaning up temporary files."""
        temp_dir = tmp_path / "temp_work"
        temp_dir.mkdir()
        (temp_dir / "file1.txt").write_text("test")
        (temp_dir / "file2.txt").write_text("test")

        writer = ArtifactWriter(str(tmp_path))
        writer.cleanup_temp_files(str(temp_dir))
        assert not temp_dir.exists()

    def test_cleanup_nonexistent_dir(self, tmp_path) -> None:
        """Test cleaning up nonexistent directory doesn't raise."""
        writer = ArtifactWriter(str(tmp_path))
        writer.cleanup_temp_files(str(tmp_path / "nonexistent"))

    def test_creates_artifacts_dir_lazily(self, tmp_path) -> None:
        """Test that ArtifactWriter creates the artifacts directory lazily on write."""
        new_dir = tmp_path / "new_artifacts"
        writer = ArtifactWriter(str(new_dir))
        # Directory should NOT exist yet (lazy creation)
        assert not new_dir.exists()
        # Writing a summary should trigger directory creation
        ts = datetime(2026, 4, 14, 12, 30, tzinfo=UTC)
        writer.write_summary("lazy-dir-test", "content", ts)
        assert new_dir.exists()
