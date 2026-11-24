"""Unit tests for pure domain state machines and invariants in packages/domain."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from domain.enums import (
    Applicability,
    AppointmentStatus,
    EffectKnowledge,
    IntentChangeCategory,
    OperationType,
    ProcessingPhase,
    SpeechEligibility,
    TicketCategory,
    TicketPriority,
    TicketStatus,
)
from domain.models import Appointment, MaintenanceTicket, Operation, Workflow
from domain.state_machines import (
    can_transition_effect_knowledge,
    can_transition_processing_phase,
    classify_intent_change,
    validate_operation_transition,
)


def test_pure_domain_models_creation() -> None:
    now = datetime.now(UTC)
    wf = Workflow(
        id=uuid4(),
        call_session_id=uuid4(),
        resident_id=uuid4(),
        current_revision=1,
        version=1,
        status="ACTIVE",
        created_at=now,
        updated_at=now,
    )
    assert wf.current_revision == 1
    assert wf.version == 1

    ticket = MaintenanceTicket(
        id=uuid4(),
        resident_id=uuid4(),
        property_id=uuid4(),
        category=TicketCategory.PLUMBING,
        priority=TicketPriority.STANDARD,
        title="Pipe leak",
        description="Leaking pipe in kitchen",
        status=TicketStatus.OPEN,
        lock_version=1,
        created_at=now,
        updated_at=now,
    )
    assert ticket.category == TicketCategory.PLUMBING
    assert ticket.lock_version == 1


def test_appointment_slot_order_validation() -> None:
    now = datetime.now(UTC)
    # Valid slot
    apt = Appointment(
        id=uuid4(),
        ticket_id=uuid4(),
        resident_id=uuid4(),
        contractor_id=uuid4(),
        slot_start=datetime(2026, 9, 24, 15, 0, tzinfo=UTC),
        slot_end=datetime(2026, 9, 24, 15, 30, tzinfo=UTC),
        iana_timezone="Asia/Karachi",
        status=AppointmentStatus.HELD,
        lock_version=1,
        created_at=now,
        updated_at=now,
    )
    assert apt.iana_timezone == "Asia/Karachi"

    # Invalid slot: slot_end <= slot_start
    with pytest.raises(ValueError, match="slot_end must be strictly greater than slot_start"):
        Appointment(
            id=uuid4(),
            ticket_id=uuid4(),
            resident_id=uuid4(),
            contractor_id=uuid4(),
            slot_start=datetime(2026, 9, 24, 15, 30, tzinfo=UTC),
            slot_end=datetime(2026, 9, 24, 15, 0, tzinfo=UTC),
            iana_timezone="Asia/Karachi",
            status=AppointmentStatus.HELD,
            lock_version=1,
            created_at=now,
            updated_at=now,
        )


def test_processing_phase_state_transitions() -> None:
    # Legal transitions
    assert can_transition_processing_phase(ProcessingPhase.DRAFT, ProcessingPhase.READY) is True
    assert (
        can_transition_processing_phase(ProcessingPhase.READY, ProcessingPhase.DISPATCH_RECORDED)
        is True
    )
    assert (
        can_transition_processing_phase(
            ProcessingPhase.DISPATCH_RECORDED, ProcessingPhase.RECONCILING
        )
        is True
    )
    assert (
        can_transition_processing_phase(ProcessingPhase.RECONCILING, ProcessingPhase.VERIFYING)
        is True
    )

    # Illegal transitions
    assert can_transition_processing_phase(ProcessingPhase.TERMINAL, ProcessingPhase.READY) is False
    assert (
        can_transition_processing_phase(ProcessingPhase.DRAFT, ProcessingPhase.VERIFYING) is False
    )


def test_effect_knowledge_state_transitions() -> None:
    # Invariant 3: UNKNOWN is legal after NOT_ATTEMPTED or ABSENT
    assert (
        can_transition_effect_knowledge(EffectKnowledge.NOT_ATTEMPTED, EffectKnowledge.UNKNOWN)
        is True
    )
    assert can_transition_effect_knowledge(EffectKnowledge.UNKNOWN, EffectKnowledge.PRESENT) is True
    assert (
        can_transition_effect_knowledge(EffectKnowledge.PRESENT, EffectKnowledge.COMPENSATED)
        is True
    )

    # Illegal transition: cannot go backward from COMPENSATED
    assert (
        can_transition_effect_knowledge(EffectKnowledge.COMPENSATED, EffectKnowledge.PRESENT)
        is False
    )


def test_validate_operation_transition_speech_safety() -> None:
    now = datetime.now(UTC)
    op = Operation(
        id=uuid4(),
        workflow_id=uuid4(),
        intent_revision=1,
        idempotency_key="test-key",
        request_hash="test-hash",
        operation_type=OperationType.CREATE_APPOINTMENT,
        processing_phase=ProcessingPhase.READY,
        effect_knowledge=EffectKnowledge.NOT_ATTEMPTED,
        applicability=Applicability.CURRENT,
        speech_eligibility=SpeechEligibility.BLOCKED,
        reconciliation_required=False,
        lock_version=1,
        dispatch_recorded_at=None,
        created_at=now,
        updated_at=now,
    )

    # Invariant 6: CLAIM_PERMITTED speech rejected if effect is UNKNOWN
    with pytest.raises(
        ValueError, match="CLAIM_PERMITTED speech requires PRESENT or COMPENSATED effect"
    ):
        validate_operation_transition(
            op,
            new_effect=EffectKnowledge.UNKNOWN,
            new_speech=SpeechEligibility.CLAIM_PERMITTED,
        )

    # Invariant 6: CLAIM_PERMITTED speech rejected if applicability is SUPERSEDED
    with pytest.raises(
        ValueError, match="CLAIM_PERMITTED speech rejected for SUPERSEDED operation"
    ):
        validate_operation_transition(
            op,
            new_effect=EffectKnowledge.PRESENT,
            new_applicability=Applicability.SUPERSEDED,
            new_speech=SpeechEligibility.CLAIM_PERMITTED,
        )


def test_classify_intent_change() -> None:
    assert (
        classify_intent_change(None, {"slot": "3pm"}, is_initial=True)
        == IntentChangeCategory.INITIAL
    )
    assert classify_intent_change({"slot": "3pm"}, {}) == IntentChangeCategory.RETRACTION
    assert (
        classify_intent_change({"slot": "3pm"}, {"slot": "4pm"})
        == IntentChangeCategory.PARAMETER_CORRECTION
    )
    assert (
        classify_intent_change({"slot_start": "15:00"}, {"slot_start": "16:00"})
        == IntentChangeCategory.PARAMETER_CORRECTION
    )
    assert (
        classify_intent_change({"category": "plumbing"}, {"time": "evening"})
        == IntentChangeCategory.UNRELATED
    )
