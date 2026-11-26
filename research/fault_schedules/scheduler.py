"""Fault scheduler for deterministic error injection across P0-P9 barriers."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx

from research.fault_schedules.barriers import BarrierOrchestrator


@dataclass
class InjectedFaultRecord:
    target_barrier: str
    fault_type: str
    injected_at: str
    metadata: dict[str, Any] = field(default_factory=dict)


class FaultScheduler:
    """Schedules faults and coordinates barrier pauses."""

    ALLOWED_FAULTS = {
        "DROP_RESPONSE",
        "DELAY_RESPONSE",
        "DUPLICATE_REQUEST",
        "HTTP_5XX",
        "PROCESS_CRASH",
        "PARTIAL_EFFECT",
        "CONCURRENT_SLOT_CONFLICT",
        "REDIS_FLUSH",
    }

    def __init__(
        self,
        orchestrator: BarrierOrchestrator | None = None,
        simulator_base_url: str = "http://localhost:8010",
    ) -> None:
        self.orchestrator = orchestrator or BarrierOrchestrator()
        self.simulator_base_url = simulator_base_url
        self.fault_records: list[InjectedFaultRecord] = []
        self.active_faults: dict[str, str] = {}

    def schedule_fault(self, barrier_id: str, fault_type: str, pause_barrier: bool = True) -> None:
        """Schedule a fault for a given barrier point."""
        if fault_type not in self.ALLOWED_FAULTS and fault_type != "NONE":
            raise ValueError(f"Unknown fault_type {fault_type}. Allowed: {self.ALLOWED_FAULTS}")

        if fault_type != "NONE":
            self.active_faults[barrier_id] = fault_type
            if pause_barrier:
                self.orchestrator.pause_at(barrier_id)

    async def apply_to_simulator(self) -> None:
        """Propagate scheduled faults and pauses to the HTTP provider simulator if running."""
        try:
            async with httpx.AsyncClient(base_url=self.simulator_base_url, timeout=2.0) as client:
                for barrier_id, fault_type in self.active_faults.items():
                    # Set fault on simulator
                    await client.post(
                        "/simulator/faults",
                        json={"target": barrier_id, "fault_type": fault_type},
                    )
                    # Pause simulator barrier if paused locally
                    if self.orchestrator.is_paused(barrier_id):
                        await client.post(f"/simulator/barriers/{barrier_id}/pause")
        except Exception:
            # Running in local/offline test mode without live simulator process
            pass

    def record_injection(
        self, barrier_id: str, fault_type: str, metadata: dict[str, Any] | None = None
    ) -> None:
        """Record that a fault was actually injected during execution."""
        record = InjectedFaultRecord(
            target_barrier=barrier_id,
            fault_type=fault_type,
            injected_at=datetime.now(UTC).isoformat(),
            metadata=metadata or {},
        )
        self.fault_records.append(record)

    def export_fault_records(self) -> list[dict[str, Any]]:
        return [
            {
                "target_barrier": r.target_barrier,
                "fault_type": r.fault_type,
                "injected_at": r.injected_at,
                "metadata": r.metadata,
            }
            for r in self.fault_records
        ]

    def reset(self) -> None:
        self.orchestrator.reset()
        self.active_faults.clear()
        self.fault_records.clear()
