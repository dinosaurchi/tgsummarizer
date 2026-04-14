"""Tests for the file namer."""

from datetime import UTC, datetime

from app.export.file_namer import FileNamer, build_artifact_name, slugify_topic


class TestSlugifyTopic:
    def test_basic(self) -> None:
        assert slugify_topic("My Topic / 1") == "my-topic-1"

    def test_special_chars(self) -> None:
        assert slugify_topic("Hello, World!") == "hello-world"

    def test_empty(self) -> None:
        assert slugify_topic("") == "group"


class TestBuildArtifactName:
    def test_build_artifact_name(self) -> None:
        result = build_artifact_name(
            kind="summary",
            topic_name="My Topic / 1",
            at=datetime(2026, 4, 14, 12, 30, 45, tzinfo=UTC),
        )
        assert result == "summary-my-topic-1-20260414-123045.md"

    def test_export_kind(self) -> None:
        result = build_artifact_name(
            kind="export",
            topic_name="Backend Bugs",
            at=datetime(2026, 4, 14, 8, 0, 0, tzinfo=UTC),
        )
        assert result == "export-backend-bugs-20260414-080000.md"


class TestFileNamer:
    def setup_method(self) -> None:
        self.namer = FileNamer()

    def test_export_filename(self) -> None:
        ts = datetime(2026, 4, 14, 12, 30, 45, tzinfo=UTC)
        result = self.namer.export_filename("backend-bugs", ts)
        assert result == "export-backend-bugs-20260414-123045.md"

    def test_summary_filename(self) -> None:
        ts = datetime(2026, 4, 14, 12, 30, 45, tzinfo=UTC)
        result = self.namer.summary_filename("general", ts)
        assert result == "summary-general-20260414-123045.md"

    def test_export_filename_special_chars_in_slug(self) -> None:
        ts = datetime(2026, 4, 14, 8, 0, 0, tzinfo=UTC)
        # FileNamer uses the slug as-is, doesn't slugify
        result = self.namer.export_filename("test-topic", ts)
        assert result == "export-test-topic-20260414-080000.md"
