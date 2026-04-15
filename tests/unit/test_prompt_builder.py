"""Tests for the OpenCode prompt builder."""

from __future__ import annotations

from app.opencode.prompt_builder import PromptBuilder


class TestPromptBuilder:
    def setup_method(self) -> None:
        self.builder = PromptBuilder()

    def test_build_chunk_prompt_has_required_sections(self) -> None:
        """Test chunk prompt contains all required sections."""
        prompt = self.builder.build_chunk_prompt(
            "Some transcript text",
            {"chunk_index": 0, "total_chunks": 2, "topic": "backend-bugs"},
        )
        assert "Chunk Overview" in prompt
        assert "Key Discussion Points" in prompt
        assert "Decisions" in prompt
        assert "Unresolved Questions" in prompt
        assert "Action Items" in prompt
        assert "Notable References" in prompt
        assert "Continuity Notes" in prompt

    def test_build_chunk_prompt_has_topic(self) -> None:
        """Test chunk prompt contains the topic name."""
        prompt = self.builder.build_chunk_prompt(
            "transcript",
            {"chunk_index": 0, "total_chunks": 1, "topic": "my-topic"},
        )
        assert "my-topic" in prompt

    def test_build_chunk_prompt_has_chunk_index(self) -> None:
        """Test chunk prompt contains the chunk index."""
        prompt = self.builder.build_chunk_prompt(
            "transcript",
            {"chunk_index": 2, "total_chunks": 5, "topic": "test"},
        )
        assert "3 of 5" in prompt  # chunk_index 2 → displayed as "3 of 5"

    def test_build_chunk_prompt_has_transcript(self) -> None:
        """Test chunk prompt includes the transcript text."""
        prompt = self.builder.build_chunk_prompt(
            "Hello world transcript",
            {"chunk_index": 0, "total_chunks": 1, "topic": "test"},
        )
        assert "Hello world transcript" in prompt

    def test_build_chunk_prompt_english_only(self) -> None:
        """Test chunk prompt specifies English output."""
        prompt = self.builder.build_chunk_prompt(
            "transcript",
            {"chunk_index": 0, "total_chunks": 1, "topic": "test"},
        )
        assert "English only" in prompt

    def test_build_merge_prompt_combines_summaries(self) -> None:
        """Test merge prompt combines all chunk summaries."""
        summaries = ["Summary 1 content", "Summary 2 content", "Summary 3 content"]
        prompt = self.builder.build_merge_prompt(summaries, "backend-bugs")
        assert "Summary 1 content" in prompt
        assert "Summary 2 content" in prompt
        assert "Summary 3 content" in prompt

    def test_build_merge_prompt_has_topic(self) -> None:
        """Test merge prompt contains the topic name."""
        prompt = self.builder.build_merge_prompt(["summary"], "my-topic")
        assert "my-topic" in prompt

    def test_build_merge_prompt_has_required_sections(self) -> None:
        """Test merge prompt contains all required sections."""
        prompt = self.builder.build_merge_prompt(["summary"], "test")
        assert "Summary" in prompt
        assert "Key Discussion Points" in prompt
        assert "Decisions" in prompt
        assert "Unresolved Questions" in prompt
        assert "Action Items" in prompt
        assert "Notable References" in prompt

    def test_build_merge_prompt_english_only(self) -> None:
        """Test merge prompt specifies English output."""
        prompt = self.builder.build_merge_prompt(["summary"], "test")
        assert "English only" in prompt

    def test_build_merge_prompt_chunk_labels(self) -> None:
        """Test merge prompt labels each chunk summary."""
        prompt = self.builder.build_merge_prompt(["first", "second"], "test")
        assert "CHUNK 1 SUMMARY" in prompt
        assert "CHUNK 2 SUMMARY" in prompt

    # Attachment prompt tests

    def test_build_attachment_prompt_includes_filename(self) -> None:
        """Test attachment prompt contains the filename."""
        prompt = self.builder.build_attachment_prompt(
            "Some extracted text",
            filename="document.pdf",
            mime_type=None,
        )
        assert "document.pdf" in prompt

    def test_build_attachment_prompt_includes_mime_type(self) -> None:
        """Test attachment prompt contains MIME type as fallback label."""
        prompt = self.builder.build_attachment_prompt(
            "Some extracted text",
            filename=None,
            mime_type="image/jpeg",
        )
        assert "image/jpeg" in prompt

    def test_build_attachment_prompt_includes_extracted_text(self) -> None:
        """Test attachment prompt includes the extracted text."""
        prompt = self.builder.build_attachment_prompt(
            "Hello world extracted text content",
            filename="doc.txt",
            mime_type="text/plain",
        )
        assert "Hello world extracted text content" in prompt

    def test_build_attachment_prompt_structure_sections(self) -> None:
        """Test attachment prompt contains all 4 required sections."""
        prompt = self.builder.build_attachment_prompt(
            "Some text",
            filename="doc.pdf",
            mime_type=None,
        )
        assert "## Overview" in prompt
        assert "## Key Content" in prompt
        assert "## Summary" in prompt
        assert "## Notes" in prompt

    def test_build_attachment_prompt_english_only(self) -> None:
        """Test attachment prompt specifies English output."""
        prompt = self.builder.build_attachment_prompt(
            "Some text",
            filename="doc.pdf",
            mime_type=None,
        )
        assert "English only" in prompt

    # Text message prompt tests

    def test_build_text_message_prompt_includes_message_text(self) -> None:
        """Test text message prompt includes the message text."""
        prompt = self.builder.build_text_message_prompt(
            "Hello world this is a test message",
            sender_name=None,
        )
        assert "Hello world this is a test message" in prompt

    def test_build_text_message_prompt_includes_sender_name(self) -> None:
        """Test text message prompt includes the sender name."""
        prompt = self.builder.build_text_message_prompt(
            "Some message",
            sender_name="Alice",
        )
        assert "from Alice" in prompt

    def test_build_text_message_prompt_includes_all_sections(self) -> None:
        """Test text message prompt contains all 4 required sections."""
        prompt = self.builder.build_text_message_prompt(
            "Some text",
            sender_name=None,
        )
        assert "## Overview" in prompt
        assert "## Key Points" in prompt
        assert "## Summary" in prompt
        assert "## Notes" in prompt

    def test_build_text_message_prompt_english_only(self) -> None:
        """Test text message prompt specifies English output."""
        prompt = self.builder.build_text_message_prompt(
            "Some text",
            sender_name=None,
        )
        assert "English only" in prompt
