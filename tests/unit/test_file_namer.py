from datetime import datetime, timezone

from app.export.file_namer import build_artifact_name


def test_build_artifact_name() -> None:
    result = build_artifact_name(
        kind="summary",
        topic_name="My Topic / 1",
        at=datetime(2026, 4, 14, 12, 30, 45, tzinfo=timezone.utc),
    )
    assert result == "summary-my-topic-1-20260414-123045.md"
