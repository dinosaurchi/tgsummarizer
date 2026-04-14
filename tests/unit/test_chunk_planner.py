"""Tests for the chunk planner."""

from __future__ import annotations

from app.summary.chunk_planner import ChunkPlanner


class TestChunkPlanner:
    def setup_method(self) -> None:
        self.planner = ChunkPlanner(default_batch_size=200)

    def test_plan_zero_messages(self) -> None:
        """Test plan with 0 messages returns empty plan."""
        plan = self.planner.plan(0)
        assert plan.chunks == []

    def test_plan_50_messages_single_chunk(self) -> None:
        """Test plan with 50 messages and batch 200 → 1 chunk."""
        plan = self.planner.plan(50)
        assert len(plan.chunks) == 1
        chunk = plan.chunks[0]
        assert chunk.chunk_index == 0
        assert chunk.offset == 0
        assert chunk.limit == 50
        assert chunk.message_count == 50

    def test_plan_200_messages_single_chunk(self) -> None:
        """Test plan with exactly 200 messages → 1 chunk."""
        plan = self.planner.plan(200)
        assert len(plan.chunks) == 1
        assert plan.chunks[0].message_count == 200

    def test_plan_250_messages_two_chunks(self) -> None:
        """Test plan with 250 messages and batch 200 → 2 chunks."""
        plan = self.planner.plan(250)
        assert len(plan.chunks) == 2
        assert plan.chunks[0].message_count == 200
        assert plan.chunks[1].message_count == 50

    def test_plan_600_messages_three_chunks(self) -> None:
        """Test plan with 600 messages and batch 200 → 3 chunks."""
        plan = self.planner.plan(600)
        assert len(plan.chunks) == 3
        for chunk in plan.chunks:
            assert chunk.message_count == 200

    def test_plan_custom_batch_size(self) -> None:
        """Test plan with custom batch size."""
        plan = self.planner.plan(100, batch_size=30)
        assert len(plan.chunks) == 4  # 30, 30, 30, 10
        assert plan.chunks[0].message_count == 30
        assert plan.chunks[1].message_count == 30
        assert plan.chunks[2].message_count == 30
        assert plan.chunks[3].message_count == 10

    def test_plan_chunk_offsets(self) -> None:
        """Test chunk offsets are correct."""
        plan = self.planner.plan(450, batch_size=200)
        assert plan.chunks[0].offset == 0
        assert plan.chunks[1].offset == 200
        assert plan.chunks[2].offset == 400

    def test_plan_chunk_indices(self) -> None:
        """Test chunk indices are sequential."""
        plan = self.planner.plan(500)
        for i, chunk in enumerate(plan.chunks):
            assert chunk.chunk_index == i

    def test_plan_single_message(self) -> None:
        """Test plan with 1 message."""
        plan = self.planner.plan(1)
        assert len(plan.chunks) == 1
        assert plan.chunks[0].message_count == 1

    def test_plan_batch_size_larger_than_total(self) -> None:
        """Test plan when batch size is larger than total messages."""
        plan = self.planner.plan(10, batch_size=100)
        assert len(plan.chunks) == 1
        assert plan.chunks[0].message_count == 10
