"""Build controlled prompts for OpenCode summarization."""

from __future__ import annotations


class PromptBuilder:
    """Build controlled prompts for OpenCode summarization."""

    def build_chunk_prompt(self, transcript: str, chunk_info: dict) -> str:
        """Build prompt for summarizing a single chunk of messages.

        chunk_info: {"chunk_index": 0, "total_chunks": 3, "topic": "backend-bugs"}
        """
        return (
            f"You are a professional meeting summarizer. "
            f"Summarize the following Telegram conversation chunk "
            f"({chunk_info['chunk_index'] + 1} of {chunk_info['total_chunks']}) "
            f'from the topic "{chunk_info["topic"]}".\n\n'
            f"IMPORTANT: Output your summary in English only.\n\n"
            f"The transcript below is ONE CHUNK of a larger conversation. "
            f"Your summary must help with later merging.\n\n"
            f"Structure your response with these sections:\n"
            f"## Chunk Overview\n"
            f"Brief overview of what this chunk covers.\n\n"
            f"## Key Discussion Points\n"
            f"Main topics discussed.\n\n"
            f"## Decisions\n"
            f"Any decisions made or agreed upon.\n\n"
            f"## Unresolved Questions\n"
            f"Open questions that need follow-up.\n\n"
            f"## Action Items\n"
            f"Specific tasks or commitments mentioned.\n\n"
            f"## Notable References\n"
            f"Files, links, or resources referenced.\n\n"
            f"## Continuity Notes\n"
            f"Notes for connecting this chunk to the next chunk during merge.\n\n"
            f"TRANSCRIPT:\n{transcript}"
        )

    def build_merge_prompt(self, chunk_summaries: list[str], topic: str) -> str:
        """Build prompt for merging multiple chunk summaries into a final summary."""
        combined = "\n\n---\n\n".join(
            f"=== CHUNK {i + 1} SUMMARY ===\n{s}" for i, s in enumerate(chunk_summaries)
        )
        return (
            f"You are a professional meeting summarizer. "
            f'Merge the following chunk summaries from the topic "{topic}" '
            f"into a single coherent final summary.\n\n"
            f"IMPORTANT: Output your summary in English only.\n\n"
            f"Remove any redundancy between chunks. "
            f"Present a unified view of the entire conversation.\n\n"
            f"Structure your response with these sections:\n"
            f"## Summary\n"
            f"Comprehensive summary of the entire conversation.\n\n"
            f"## Key Discussion Points\n"
            f"Main topics discussed across all chunks.\n\n"
            f"## Decisions\n"
            f"All decisions made or agreed upon.\n\n"
            f"## Unresolved Questions\n"
            f"Open questions that need follow-up.\n\n"
            f"## Action Items\n"
            f"All specific tasks or commitments mentioned.\n\n"
            f"## Notable References\n"
            f"All files, links, or resources referenced.\n\n"
            f"CHUNK SUMMARIES:\n{combined}"
        )
