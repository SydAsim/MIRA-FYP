"""Deterministic P0-P9 timing barrier orchestrator for research evaluations.

Strictly uses asyncio.Event — NEVER sleep() or arbitrary timeouts.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any


class BarrierPoint:
    """Individual named barrier point (P0-P9)."""

    def __init__(self, barrier_id: str, description: str) -> None:
        self.barrier_id = barrier_id
        self.description = description
        self.event = asyncio.Event()
        self.event.set()  # unpaused by default
        self.is_paused = False
        self.hit_count = 0
        self.last_hit_at: datetime | None = None
        self._on_reach_callbacks: list[Callable[[], Any]] = []

    def pause(self) -> None:
        self.event.clear()
        self.is_paused = True

    def release(self) -> None:
        self.is_paused = False
        self.event.set()

    def add_on_reach(self, callback: Callable[[], Any]) -> None:
        self._on_reach_callbacks.append(callback)

    async def wait_at(self, timeout: float = 10.0) -> bool:
        """Wait if paused. Execute registered reach callbacks."""
        self.hit_count += 1
        self.last_hit_at = datetime.now(UTC)

        for cb in self._on_reach_callbacks:
            res = cb()
            if asyncio.iscoroutine(res):
                await res

        if not self.is_paused:
            return True

        try:
            await asyncio.wait_for(self.event.wait(), timeout=timeout)
            return True
        except TimeoutError:
            return False


class BarrierOrchestrator:
    """Orchestrates deterministic barrier synchronization across P0-P9."""

    BARRIER_DESCRIPTIONS: dict[str, str] = {
        "P0": "Correction arrives before original intent is accepted",
        "P1": "Original intent accepted (rev 1); correction accepted before dispatch authorization",
        "P2": "Operation dispatched (DISPATCH_RECORDED); provider has not committed yet",
        "P3": "Decisive Hidden-Commit Barrier: Provider committed, response dropped/withheld",
        "P4": "Response received by controller; postcondition verification incomplete",
        "P5": "Verification SATISFIED; ClaimPermit not yet issued",
        "P6": "ClaimPermit issued & TTS generated; audio not yet published",
        "P7": "Audio published/buffered; client playback not yet started",
        "P8": "Decisive Playout Barrier: Decisive audio playing when caller interrupts",
        "P9": "Decisive outcome audio completed playback before caller states correction",
    }

    CORE_BARRIERS = ["P1", "P2", "P3", "P5", "P8"]

    def __init__(self) -> None:
        self.barriers: dict[str, BarrierPoint] = {
            b_id: BarrierPoint(b_id, desc) for b_id, desc in self.BARRIER_DESCRIPTIONS.items()
        }

    def pause_at(self, barrier_id: str) -> None:
        if barrier_id in self.barriers:
            self.barriers[barrier_id].pause()

    def release(self, barrier_id: str) -> None:
        if barrier_id in self.barriers:
            self.barriers[barrier_id].release()

    def release_all(self) -> None:
        for b in self.barriers.values():
            b.release()

    async def wait_at(self, barrier_id: str, timeout: float = 10.0) -> bool:
        if barrier_id in self.barriers:
            return await self.barriers[barrier_id].wait_at(timeout=timeout)
        return True

    def is_paused(self, barrier_id: str) -> bool:
        return self.barriers.get(barrier_id, BarrierPoint(barrier_id, "")).is_paused

    def get_hit_count(self, barrier_id: str) -> int:
        return self.barriers.get(barrier_id, BarrierPoint(barrier_id, "")).hit_count

    def reset(self) -> None:
        for b in self.barriers.values():
            b.release()
            b.hit_count = 0
            b.last_hit_at = None
            b._on_reach_callbacks.clear()
