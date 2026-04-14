from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ScopeResolution:
    scope: str
    thread_id: int | None


def resolve_scope(*, message_thread_id: int | None) -> ScopeResolution:
    if message_thread_id is None:
        return ScopeResolution(scope="group", thread_id=None)
    return ScopeResolution(scope="topic", thread_id=message_thread_id)
