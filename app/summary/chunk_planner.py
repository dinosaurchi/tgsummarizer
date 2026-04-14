from __future__ import annotations


def plan_chunks(total_messages: int, batch_size: int) -> list[tuple[int, int]]:
    if total_messages < 0 or batch_size <= 0:
        raise ValueError("Invalid chunk planner inputs")
    chunks: list[tuple[int, int]] = []
    start = 0
    while start < total_messages:
        end = min(start + batch_size, total_messages)
        chunks.append((start, end))
        start = end
    return chunks
