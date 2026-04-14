"""Chunk planning for large conversation summarization."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ChunkSpec:
    chunk_index: int
    offset: int
    limit: int
    message_count: int


@dataclass
class ChunkPlan:
    chunks: list[ChunkSpec] = field(default_factory=list)


class ChunkPlanner:
    """Plan message chunks for batch summarization."""

    def __init__(self, default_batch_size: int = 200) -> None:
        self.default_batch_size = default_batch_size

    def plan(self, total_count: int, batch_size: int | None = None) -> ChunkPlan:
        """Compute chunk plan based on message count and batch size.

        If total_count is 0, return empty plan.
        """
        batch = batch_size or self.default_batch_size
        if total_count == 0:
            return ChunkPlan(chunks=[])

        chunks: list[ChunkSpec] = []
        remaining = total_count
        offset = 0
        index = 0
        while remaining > 0:
            count = min(batch, remaining)
            chunks.append(
                ChunkSpec(
                    chunk_index=index,
                    offset=offset,
                    limit=count,
                    message_count=count,
                )
            )
            offset += count
            remaining -= count
            index += 1

        return ChunkPlan(chunks=chunks)
