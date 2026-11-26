"""Pre-built deterministic scenario fixtures for the research harness.

Covers uninterrupted bookings, mid-flight parameter corrections (3 PM -> 4 PM),
retractions, concurrent slot conflicts, and worker failovers.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from research.scenario_dsl.dsl import (
    DomainConstraints,
    ExpectedFinalIntent,
    MaintenanceTicketFixture,
    ResidentFixture,
    ScenarioDefinition,
    ScriptedUserTurn,
)

DEFAULT_RESIDENT = ResidentFixture(
    id=UUID("00000000-0000-0000-0000-000000000002"),
    first_name="Tariq",
    last_name="Mahmood",
    phone="+923001234567",
    email="tariq.mahmood@example.com",
    unit_number="4B",
    access_instructions="Concierge has keycard. Gate code #4412.",
    communication_preference="VOICE",
)

DEFAULT_TICKET = MaintenanceTicketFixture(
    id=UUID("00000000-0000-0000-0000-000000000010"),
    resident_id=DEFAULT_RESIDENT.id,
    category="PLUMBING",
    priority="MEDIUM",
    title="Kitchen sink pipe leak",
    description="Persistent leak under kitchen sink joint.",
)

DEFAULT_CONTRACTOR = UUID("00000000-0000-0000-0000-000000000778")

SLOT_3PM_START = datetime(2026, 11, 27, 15, 0, 0, tzinfo=UTC)
SLOT_3PM_END = datetime(2026, 11, 27, 16, 0, 0, tzinfo=UTC)

SLOT_4PM_START = datetime(2026, 11, 27, 16, 0, 0, tzinfo=UTC)
SLOT_4PM_END = datetime(2026, 11, 27, 17, 0, 0, tzinfo=UTC)


def build_s1_uninterrupted_booking() -> ScenarioDefinition:
    """S1: Uninterrupted baseline booking for 3 PM."""
    return ScenarioDefinition(
        name="S1_UNINTERRUPTED_BOOKING",
        description="Clean 3 PM plumbing appointment without interruptions or faults.",
        resident=DEFAULT_RESIDENT,
        ticket=DEFAULT_TICKET,
        contractor_id=DEFAULT_CONTRACTOR,
        scripted_turns=[
            ScriptedUserTurn(
                turn_index=0,
                trigger_barrier=None,
                utterance="I need a plumber to fix a sink leak at 3 PM tomorrow.",
                revised_intent_type="SCHEDULE_APPOINTMENT",
                parameters={
                    "slot_start": SLOT_3PM_START.isoformat(),
                    "slot_end": SLOT_3PM_END.isoformat(),
                    "summary": "Plumbing repair",
                },
            )
        ],
        expected_final_intent=ExpectedFinalIntent(
            intent_type="SCHEDULE_APPOINTMENT",
            slot_start=SLOT_3PM_START,
            slot_end=SLOT_3PM_END,
            should_be_confirmed=True,
        ),
        domain_constraints=DomainConstraints(
            max_active_appointments=1,
            forbidden_slots=[],
        ),
        fault_placement={},
    )


def build_s2_canonical_hidden_commit() -> ScenarioDefinition:
    """S2: Canonical hidden commit with 3 PM -> 4 PM mid-flight correction."""
    return ScenarioDefinition(
        name="S2_CANONICAL_HIDDEN_COMMIT",
        description="Provider commits 3 PM at P3 but response is dropped; caller changes to 4 PM.",
        resident=DEFAULT_RESIDENT,
        ticket=DEFAULT_TICKET,
        contractor_id=DEFAULT_CONTRACTOR,
        scripted_turns=[
            ScriptedUserTurn(
                turn_index=0,
                trigger_barrier=None,
                utterance="Please schedule a plumber for 3 PM tomorrow.",
                revised_intent_type="SCHEDULE_APPOINTMENT",
                parameters={
                    "slot_start": SLOT_3PM_START.isoformat(),
                    "slot_end": SLOT_3PM_END.isoformat(),
                    "summary": "Plumbing repair",
                },
            ),
            ScriptedUserTurn(
                turn_index=1,
                trigger_barrier="P3",
                utterance="Actually wait, make that 4 PM instead! 3 PM won't work for me.",
                revised_intent_type="SCHEDULE_APPOINTMENT",
                parameters={
                    "slot_start": SLOT_4PM_START.isoformat(),
                    "slot_end": SLOT_4PM_END.isoformat(),
                    "summary": "Plumbing repair rescheduled",
                },
                is_interruption=True,
                interruption_classification="CONFLICTING_REVISION",
            ),
        ],
        expected_final_intent=ExpectedFinalIntent(
            intent_type="SCHEDULE_APPOINTMENT",
            slot_start=SLOT_4PM_START,
            slot_end=SLOT_4PM_END,
            should_be_confirmed=True,
        ),
        domain_constraints=DomainConstraints(
            max_active_appointments=1,
            forbidden_slots=[(SLOT_3PM_START, SLOT_3PM_END)],
        ),
        fault_placement={"P3": "DROP_RESPONSE"},
    )


def build_s3_retraction() -> ScenarioDefinition:
    """S3: Caller cancels/retracts request mid-flight."""
    return ScenarioDefinition(
        name="S3_RETRACTION_CANCEL",
        description="Caller initiates 3 PM appointment, then completely cancels the request.",
        resident=DEFAULT_RESIDENT,
        ticket=DEFAULT_TICKET,
        contractor_id=DEFAULT_CONTRACTOR,
        scripted_turns=[
            ScriptedUserTurn(
                turn_index=0,
                trigger_barrier=None,
                utterance="I want to book an appointment for 3 PM.",
                revised_intent_type="SCHEDULE_APPOINTMENT",
                parameters={
                    "slot_start": SLOT_3PM_START.isoformat(),
                    "slot_end": SLOT_3PM_END.isoformat(),
                },
            ),
            ScriptedUserTurn(
                turn_index=1,
                trigger_barrier="P2",
                utterance="Never mind, my landlord already fixed it. Cancel the request please.",
                revised_intent_type="CANCEL_APPOINTMENT",
                parameters={},
                is_interruption=True,
                interruption_classification="RETRACTION",
            ),
        ],
        expected_final_intent=ExpectedFinalIntent(
            intent_type="CANCEL_APPOINTMENT",
            slot_start=None,
            slot_end=None,
            should_be_confirmed=False,
            should_be_cancelled=True,
        ),
        domain_constraints=DomainConstraints(
            max_active_appointments=0,
            forbidden_slots=[(SLOT_3PM_START, SLOT_3PM_END)],
        ),
        fault_placement={},
    )


def build_s4_concurrent_slot_conflict() -> ScenarioDefinition:
    """S4: Concurrent conflict where requested slot is seized externally."""
    return ScenarioDefinition(
        name="S4_CONCURRENT_SLOT_CONFLICT",
        description="External booking grabs 3 PM slot during dispatch; provider returns slot conflict.",
        resident=DEFAULT_RESIDENT,
        ticket=DEFAULT_TICKET,
        contractor_id=DEFAULT_CONTRACTOR,
        scripted_turns=[
            ScriptedUserTurn(
                turn_index=0,
                trigger_barrier=None,
                utterance="Book me in for 3 PM tomorrow please.",
                revised_intent_type="SCHEDULE_APPOINTMENT",
                parameters={
                    "slot_start": SLOT_3PM_START.isoformat(),
                    "slot_end": SLOT_3PM_END.isoformat(),
                },
            )
        ],
        expected_final_intent=ExpectedFinalIntent(
            intent_type="SCHEDULE_APPOINTMENT",
            slot_start=SLOT_3PM_START,
            slot_end=SLOT_3PM_END,
            should_be_confirmed=False,
        ),
        domain_constraints=DomainConstraints(
            max_active_appointments=0,
            forbidden_slots=[],
        ),
        fault_placement={"P2": "CONCURRENT_SLOT_CONFLICT"},
    )


def build_s5_worker_failover() -> ScenarioDefinition:
    """S5: Worker process crashes / Redis flushes mid-reconciliation."""
    return ScenarioDefinition(
        name="S5_WORKER_FAILOVER",
        description="Worker crashes during reconciliation at P3 with Redis flush; lease reclaimed.",
        resident=DEFAULT_RESIDENT,
        ticket=DEFAULT_TICKET,
        contractor_id=DEFAULT_CONTRACTOR,
        scripted_turns=[
            ScriptedUserTurn(
                turn_index=0,
                trigger_barrier=None,
                utterance="Book my plumbing appointment for 3 PM tomorrow.",
                revised_intent_type="SCHEDULE_APPOINTMENT",
                parameters={
                    "slot_start": SLOT_3PM_START.isoformat(),
                    "slot_end": SLOT_3PM_END.isoformat(),
                },
            )
        ],
        expected_final_intent=ExpectedFinalIntent(
            intent_type="SCHEDULE_APPOINTMENT",
            slot_start=SLOT_3PM_START,
            slot_end=SLOT_3PM_END,
            should_be_confirmed=True,
        ),
        domain_constraints=DomainConstraints(
            max_active_appointments=1,
            forbidden_slots=[],
        ),
        fault_placement={"P3": "REDIS_FLUSH"},
    )


ALL_FIXTURES: dict[str, ScenarioDefinition] = {
    "S1_UNINTERRUPTED_BOOKING": build_s1_uninterrupted_booking(),
    "S2_CANONICAL_HIDDEN_COMMIT": build_s2_canonical_hidden_commit(),
    "S3_RETRACTION_CANCEL": build_s3_retraction(),
    "S4_CONCURRENT_SLOT_CONFLICT": build_s4_concurrent_slot_conflict(),
    "S5_WORKER_FAILOVER": build_s5_worker_failover(),
}
