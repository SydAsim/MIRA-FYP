"""Scenario recipe generators for parametrized evaluation suites."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from research.scenario_dsl.dsl import (
    DomainConstraints,
    ExpectedFinalIntent,
    MaintenanceTicketFixture,
    ResidentFixture,
    ScenarioDefinition,
    ScriptedUserTurn,
)


def generate_parameter_correction_recipe(
    seed: int,
    initial_hour: int = 15,
    revised_hour: int = 16,
    barrier: str = "P3",
    fault: str = "DROP_RESPONSE",
) -> ScenarioDefinition:
    """Generate a parametrized mid-flight correction scenario with specified seed & barrier."""
    base_date = datetime(2026, 11, 27, 0, 0, 0, tzinfo=UTC)
    init_start = base_date.replace(hour=initial_hour)
    init_end = init_start + timedelta(hours=1)

    rev_start = base_date.replace(hour=revised_hour)
    rev_end = rev_start + timedelta(hours=1)

    res_id = uuid4()
    resident = ResidentFixture(
        id=res_id,
        first_name=f"Resident{seed}",
        last_name="Test",
        phone=f"+92300{seed:07d}",
        email=f"resident_{seed}@example.com",
        unit_number=f"{seed % 50 + 1}A",
        access_instructions="Standard buzzer access.",
    )

    ticket = MaintenanceTicketFixture(
        id=uuid4(),
        resident_id=res_id,
        category="PLUMBING",
        priority="MEDIUM",
        title=f"Plumbing issue (Seed {seed})",
        description="Flipping pipe joint dripping.",
    )

    return ScenarioDefinition(
        name=f"RECIPE_CORRECTION_S{seed}_{barrier}_{fault}",
        description=f"Generated recipe: seed={seed}, initial={initial_hour}h, revised={revised_hour}h at {barrier}",
        resident=resident,
        ticket=ticket,
        scripted_turns=[
            ScriptedUserTurn(
                turn_index=0,
                trigger_barrier=None,
                utterance=f"Please book an appointment for {initial_hour}:00 tomorrow.",
                revised_intent_type="SCHEDULE_APPOINTMENT",
                parameters={"slot_start": init_start.isoformat(), "slot_end": init_end.isoformat()},
            ),
            ScriptedUserTurn(
                turn_index=1,
                trigger_barrier=barrier,
                utterance=f"Actually change that to {revised_hour}:00 instead please.",
                revised_intent_type="SCHEDULE_APPOINTMENT",
                parameters={"slot_start": rev_start.isoformat(), "slot_end": rev_end.isoformat()},
                is_interruption=True,
                interruption_classification="CONFLICTING_REVISION",
            ),
        ],
        expected_final_intent=ExpectedFinalIntent(
            intent_type="SCHEDULE_APPOINTMENT",
            slot_start=rev_start,
            slot_end=rev_end,
            should_be_confirmed=True,
        ),
        domain_constraints=DomainConstraints(
            max_active_appointments=1,
            forbidden_slots=[(init_start, init_end)],
        ),
        fault_placement={barrier: fault} if fault != "NONE" else {},
    )
