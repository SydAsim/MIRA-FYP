from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest
from api_controller.dashboard_routes import (
    _call_language,
    _call_outcome,
    _call_record,
    _intent_details,
    _public_slot,
    _trace_steps,
)
from asyncpg import Record
from fastapi import HTTPException
from provider_simulator.main import _clinic_slot_range


def _receipt_row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "receipt_id": "receipt-1",
        "receipt_invalidated_at": None,
        "receipt_valid_until": datetime.now(UTC) + timedelta(minutes=5),
        "receipt_revision": 2,
        "receipt_valid_from": datetime.now(UTC) - timedelta(minutes=1),
        "current_revision": 2,
        "operation_revision": 2,
        "applicability": "CURRENT",
        "receipt_result": "SATISFIED",
        "permit_state": "CONSUMED",
        "permit_revision": 2,
        "revision_no": 2,
    }
    row.update(overrides)
    return row


def test_unknown_receipt_is_not_projected_as_failure() -> None:
    outcome = _call_outcome(
        cast(Record, _receipt_row(receipt_result="UNKNOWN")),
        evidence_count=1,
        now=datetime.now(UTC),
    )
    assert outcome is None


def test_satisfied_receipt_requires_consumed_permit_for_success() -> None:
    outcome = _call_outcome(
        cast(Record, _receipt_row(permit_state="AUTHORIZED")),
        evidence_count=1,
        now=datetime.now(UTC),
    )
    assert outcome is None


def test_violated_receipt_requires_consumed_permit_for_failure_claim() -> None:
    outcome = _call_outcome(
        cast(
            Record,
            _receipt_row(receipt_result="VIOLATED", permit_state="AUTHORIZED"),
        ),
        evidence_count=1,
        now=datetime.now(UTC),
    )

    assert outcome is None


def test_violated_receipt_with_current_consumed_permit_is_failure_outcome() -> None:
    outcome = _call_outcome(
        cast(
            Record,
            _receipt_row(receipt_result="VIOLATED", permit_state="CONSUMED"),
        ),
        evidence_count=1,
        now=datetime.now(UTC),
    )

    assert outcome == "failed"


def test_future_receipt_is_not_current_evidence() -> None:
    outcome = _call_outcome(
        cast(
            Record,
            _receipt_row(receipt_valid_from=datetime.now(UTC) + timedelta(minutes=1)),
        ),
        evidence_count=1,
        now=datetime.now(UTC),
    )
    assert outcome is None


def test_missing_transcript_and_intent_are_not_inferred_as_english_booking() -> None:
    _, intent, _ = _intent_details(
        cast(
            Record,
            {
                "revision_parameters": {},
                "intent_type": None,
                "revision_no": None,
            },
        )
    )

    assert _call_language([]) == "Unknown"
    assert intent == "Intent not captured"


def test_revision_bound_satisfied_receipt_and_consumed_permit_are_recovered() -> None:
    outcome = _call_outcome(
        cast(Record, _receipt_row()),
        evidence_count=1,
        now=datetime.now(UTC),
    )
    assert outcome == "recovered"


@pytest.mark.parametrize(
    ("call_status", "expected_status"),
    [
        ("ACTIVE", "pending"),
        ("CLOSED", "unknown"),
        ("DISCONNECTED", "unknown"),
    ],
)
def test_call_without_current_receipt_keeps_transcript_and_unknown_state(
    call_status: str,
    expected_status: str,
) -> None:
    now = datetime.now(UTC)
    started_at = now - timedelta(minutes=2)
    row: dict[str, Any] = {
        "call_id": "call-1",
        "call_status": call_status,
        "conversation_phase": "LISTENING",
        "started_at": started_at,
        "ended_at": now if call_status == "CLOSED" else None,
        "first_name": "Amina",
        "last_name": "Khan",
        "phone": "+923001234567",
        "current_revision": None,
        "revision_no": None,
        "intent_type": None,
        "revision_parameters": {},
        "revision_created_at": None,
        "operation_id": None,
        "operation_revision": None,
        "operation_created_at": None,
        "operation_updated_at": None,
        "effect_knowledge": None,
        "receipt_id": None,
        "receipt_revision": None,
        "receipt_result": None,
        "receipt_valid_from": None,
        "receipt_valid_until": None,
        "receipt_invalidated_at": None,
        "receipt_created_at": None,
        "applicability": None,
        "permit_state": None,
        "permit_revision": None,
    }
    utterance: dict[str, Any] = {
        "id": "utterance-1",
        "speaker": "CALLER",
        "transcript": "Please book an appointment.",
        "created_at": started_at + timedelta(seconds=10),
    }

    record = _call_record(
        cast(Record, row),
        [cast(Record, utterance)],
        [],
        evidence_latency_ms=0,
        evidence_executed_at=now,
        now=now,
    )

    assert record["verifiedStatus"] == expected_status
    assert record["transcript"][0]["text"] == "Please book an appointment."
    assert record["postCondition"]["initialCheck"]["status"] == "UNKNOWN"
    assert record["postCondition"]["initialCheck"]["passed"] is None
    if call_status == "DISCONNECTED":
        assert record["durationSec"] is None
        assert record["durationLabel"] == "Unavailable"
        assert record["steps"][-1]["durationMs"] == 0
    else:
        assert record["durationSec"] == 120


def test_voice_slot_is_only_projected_verified_after_gate() -> None:
    slot: dict[str, Any] = {
        "id": "VOICE-1",
        "dateIso": "2026-11-28",
        "startHour": 15,
        "startTimeLabel": "3:00 PM",
        "durationMin": 60,
        "doctor": "Dr. Tariq Mehmood",
        "patientName": "Amina Khan",
        "intent": "Follow-up consultation",
        "status": "failed",
        "source": "VOICE",
        "pendingStatus": "verified",
        "providerBookingId": "booking-1",
    }

    assert _public_slot(slot)["status"] == "unknown"
    assert _public_slot(slot, {"booking-1"})["status"] == "verified"


def test_trace_contains_exactly_six_ordered_stages() -> None:
    now = datetime.now(UTC)
    row: dict[str, Any] = {
        "call_status": "CLOSED",
        "started_at": now,
        "ended_at": None,
        "revision_created_at": now,
        "revision_no": 1,
        "operation_created_at": now,
        "operation_updated_at": now,
        "operation_id": "operation-1",
        "effect_knowledge": "PRESENT",
        "receipt_created_at": now,
        "receipt_id": "receipt-1",
    }

    steps = _trace_steps(cast(Record, row), outcome="verified", utterances=[])

    assert [step["stage"] for step in steps] == [
        "Plan",
        "Observe",
        "Execute",
        "Verify",
        "Recover",
        "Complete",
    ]


def test_clinic_slot_range_parses_fractional_hours_in_karachi() -> None:
    start, end = _clinic_slot_range("2026-11-28", 11.75, 45)

    assert start.isoformat() == "2026-11-28T11:45:00+05:00"
    assert end - start == timedelta(minutes=45)


def test_invalid_clinic_slot_range_is_rejected() -> None:
    with pytest.raises(HTTPException) as error:
        _clinic_slot_range("2026-11-28", 24, 45)

    assert error.value.status_code == 422


@pytest.mark.parametrize(
    ("start_hour", "duration_min"),
    [(float("nan"), 45), (11.5, 45.5)],
)
def test_non_finite_or_fractional_clinic_slot_values_are_rejected(
    start_hour: float,
    duration_min: float,
) -> None:
    with pytest.raises(HTTPException) as error:
        _clinic_slot_range("2026-11-28", start_hour, duration_min)

    assert error.value.status_code == 422
