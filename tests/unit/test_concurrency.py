"""Tests for the concurrency guard (RunLock)."""

from app.runtime_state import RunLock


class TestRunLock:
    def setup_method(self) -> None:
        self.lock = RunLock()

    def test_acquire_and_release(self) -> None:
        assert self.lock.acquire(100, None) is True
        self.lock.release(100, None)
        # After release, should be able to acquire again
        assert self.lock.acquire(100, None) is True

    def test_reject_concurrent_request(self) -> None:
        assert self.lock.acquire(100, None) is True
        assert self.lock.acquire(100, None) is False
        self.lock.release(100, None)
        assert self.lock.acquire(100, None) is True

    def test_different_scopes_are_independent(self) -> None:
        assert self.lock.acquire(100, None) is True
        assert self.lock.acquire(100, 42) is True
        assert self.lock.acquire(200, None) is True
        self.lock.release(100, None)
        assert self.lock.acquire(100, None) is True

    def test_release_nonexistent_key(self) -> None:
        # Should not raise
        self.lock.release(999, None)

    def test_release_after_completion(self) -> None:
        self.lock.acquire(100, 42)
        self.lock.release(100, 42)
        assert self.lock.acquire(100, 42) is True

    def test_multiple_threads_same_scope(self) -> None:
        """Simulate multiple requests for the same scope."""
        self.lock.acquire(-1001, 123)
        self.lock.acquire(-1001, 123)  # Should return False
        self.lock.acquire(-1001, 123)  # Should return False
        self.lock.release(-1001, 123)
        assert self.lock.acquire(-1001, 123) is True

    def test_empty_lock(self) -> None:
        assert len(self.lock._active) == 0
