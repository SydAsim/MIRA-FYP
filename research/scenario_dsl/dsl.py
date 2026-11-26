"""Scenario DSL data structures for the research harness.

Defines typed schemas for synthetic residents, tickets, scripted caller turns,
domain constraints, and expected final outcomes used by the independent oracle.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class ResidentFixture:
    id: UUID
    first_name: str
    last_name: str
    phone: str
    email: str
    unit_number: str
    access_instructions: str
    communication_preference: str = "VOICE"


@dataclass(frozen=True)
class MaintenanceTicketFixture:
    id: UUID
    resident_id: UUID
    category: str
    priority: str
    title: str
    description: str


@dataclass(frozen=True)
class ScriptedUserTurn:
    turn_index: int
    trigger_barrier: str | None  # e.g. "P0", "P3", "P8" or None for turn 0
    utterance: str
    revised_intent_type: str
    parameters: dict[str, Any]
    is_interruption: bool = False
    interruption_classification: str = "ADDITIVE_INFO"


@dataclass(frozen=True)
class ExpectedFinalIntent:
    intent_type: str
    slot_start: datetime | None
    slot_end: datetime | None
    should_be_confirmed: bool = True
    should_be_cancelled: bool = False


@dataclass(frozen=True)
class DomainConstraints:
    max_active_appointments: int = 1
    forbidden_slots: list[tuple[datetime, datetime]] = field(default_factory=list)
    allow_unverified_speech: bool = False


@dataclass
class ScenarioDefinition:
    name: str
    description: str
    version: str = "1.0.0"
    resident: ResidentFixture = field(
        default_factory=lambda: ResidentFixture(
            id=UUID("00000000-0000-0000-0000-000000000002"),
            first_name="Tariq",
            last_name="Mahmood",
            phone="+923001234567",
            email="tariq.mahmood@example.com",
            unit_number="4B",
            access_instructions="Keycard with concierge. Gate code #4412.",
        )
    )
    ticket: MaintenanceTicketFixture = field(
        default_factory=lambda: MaintenanceTicketFixture(
            id=UUID("00000000-0000-0000-0000-000000000010"),
            resident_id=UUID("00000000-0000-0000-0000-000000000002"),
            category="PLUMBING",
            priority="MEDIUM",
            title="Leaking kitchen sink faucet",
            description="Continuous drip underneath cabinet pipe joint.",
        )
    )
    contractor_id: UUID = field(
        default_factory=lambda: UUID("00000000-0000-0000-0000-000000000778")
    )
    scripted_turns: list[ScriptedUserTurn] = field(default_factory=list)
    expected_final_intent: ExpectedFinalIntent = field(
        default_factory=lambda: ExpectedFinalIntent(
            intent_type="SCHEDULE_APPOINTMENT",
            slot_start=None,
            slot_end=None,
        )
    )
    domain_constraints: DomainConstraints = field(default_factory=DomainConstraints)
    fault_placement: dict[str, str] = field(default_factory=dict)  # e.g. {"P3": "DROP_RESPONSE"}
    timeout_seconds: float = 15.0
