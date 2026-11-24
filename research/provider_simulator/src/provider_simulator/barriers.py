"""Deterministic named synchronization barriers and fault injector.

Strictly uses asyncio.Event — NEVER sleep().
"""

import asyncio
from typing import Any


class BarrierManager:
    """Manages deterministic timing barriers P0-P9 without sleep()."""

    def __init__(self) -> None:
        # Standard barriers P0 through P9
        self._barriers: dict[str, asyncio.Event] = {
            f"P{i}": asyncio.Event() for i in range(10)
        }
        # By default, barriers are NOT paused (events are set)
        for event in self._barriers.values():
            event.set()
        self._paused: set[str] = set()

    def pause_at(self, barrier_id: str) -> None:
        """Pause execution when reaching barrier_id."""
        if barrier_id in self._barriers:
            self._barriers[barrier_id].clear()
            self._paused.add(barrier_id)

    async def wait_at(self, barrier_id: str, timeout: float = 10.0) -> bool:
        """Wait if barrier_id is paused until release() is called.

        Returns True if passed cleanly, False if timed out.
        """
        if barrier_id not in self._barriers:
            return True
        try:
            await asyncio.wait_for(self._barriers[barrier_id].wait(), timeout=timeout)
            return True
        except asyncio.TimeoutError:
            return False

    def release(self, barrier_id: str) -> None:
        """Release any tasks waiting at barrier_id."""
        if barrier_id in self._barriers:
            self._barriers[barrier_id].set()
            self._paused.discard(barrier_id)

    def is_paused(self, barrier_id: str) -> bool:
        return barrier_id in self._paused

    def reset(self) -> None:
        """Reset all barriers to unpaused state."""
        self._paused.clear()
        for event in self._barriers.values():
            event.set()


class FaultManager:
    """Configurable fault injection rules."""

    def __init__(self) -> None:
        # Map of barrier/action -> fault type
        # Fault types: DROP_RESPONSE, DELAY_RESPONSE, HTTP_5XX, PROCESS_CRASH, CONCURRENT_SLOT_CONFLICT
        self._faults: dict[str, str] = {}

    def set_fault(self, target: str, fault_type: str) -> None:
        """Set a fault for a barrier (e.g. set_fault('P3', 'DROP_RESPONSE'))."""
        self._faults[target] = fault_type

    def get_fault(self, target: str) -> str | None:
        return self._faults.get(target)

    def clear_fault(self, target: str) -> None:
        self._faults.pop(target, None)

    def reset(self) -> None:
        self._faults.clear()


class SimulatorConfig:
    """Configurable capabilities of the external booking provider."""

    def __init__(
        self,
        supports_idempotency: bool = True,
        supports_status_lookup: bool = True,
        supports_atomic_reschedule: bool = True,
        visibility_mode: str = "IMMEDIATE",
    ) -> None:
        self.supports_idempotency = supports_idempotency
        self.supports_status_lookup = supports_status_lookup
        self.supports_atomic_reschedule = supports_atomic_reschedule
        # IMMEDIATE | DELAYED | STALE | TEMPORARILY_UNAVAILABLE | PERMANENTLY_UNAVAILABLE
        self.visibility_mode = visibility_mode

    def update(self, **kwargs: Any) -> None:
        for k, v in kwargs.items():
            if hasattr(self, k):
                setattr(self, k, v)
