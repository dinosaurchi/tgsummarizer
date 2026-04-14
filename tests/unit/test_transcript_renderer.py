from datetime import datetime, timezone

from app.export.transcript_renderer import TranscriptLine, render_markdown


def test_render_markdown() -> None:
    output = render_markdown(
        title="Export",
        lines=[
            TranscriptLine(
                timestamp=datetime(2026, 4, 14, 12, 0, tzinfo=timezone.utc),
                display_name="Alice",
                text_content="Hello",
            )
        ],
    )
    assert "# Export" in output
    assert "**Alice**: Hello" in output
