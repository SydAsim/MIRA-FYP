"""Transactional command handlers enforcing deterministic lock order and invariants.

Deterministic Lock Order (Rule 00.1):
workflows -> operations -> domain resource (appointments/tickets) -> claim_permits
"""

import json
from datetime import datetime
from typing import Any
from uuid import UUID

import asyncpg
from domain import OutboxDestination

from .errors import (
    IdempotencyConflict,
    ProblemDetailError,
    StaleIntentRevisionConflict,
    StaleResourceVersionConflict,
)


async def create_call(
    conn: asyncpg.Connection,
    actor_id: UUID,
    resident_id: UUID,
    property_id: UUID,
    livekit_room: str,
) -> tuple[UUID, UUID]:
    """Initialize call session and corresponding active workflow aggregate."""
    if not conn.is_in_transaction():
        raise RuntimeError("create_call must be executed within an active transaction block")

    call_id: UUID = await conn.fetchval(
        """
        INSERT INTO call_sessions (actor_id, resident_id, property_id, livekit_room, status, conversation_phase)
        VALUES ($1, $2, $3, $4, 'ACTIVE', 'LISTENING')
        RETURNING id;
        """,
        actor_id,
        resident_id,
        property_id,
        livekit_room,
    )

    workflow_id: UUID = await conn.fetchval(
        """
        INSERT INTO workflows (call_session_id, resident_id, current_revision, version, status)
        VALUES ($1, $2, 0, 1, 'ACTIVE')
        RETURNING id;
        """,
        call_id,
        resident_id,
    )

    return call_id, workflow_id


async def resolve_or_create_sip_caller(
    conn: asyncpg.Connection,
    caller_phone: str,
    dialed_trunk: str | None = None,
    livekit_room: str | None = None,
) -> tuple[UUID, UUID, UUID]:
    """Resolve or auto-create resident from normalized phone and initialize call session + workflow.

    Returns (resident_id, call_id, workflow_id).
    """
    if not conn.is_in_transaction():
        raise RuntimeError(
            "resolve_or_create_sip_caller must be executed within an active transaction block"
        )

    clean_phone = caller_phone.strip()
    # H-01: Transaction-scoped advisory lock serializes concurrent onboarding for identical phone numbers
    await conn.execute("SELECT pg_advisory_xact_lock(hashtext($1));", clean_phone)

    resident_row = await conn.fetchrow(
        "SELECT id, actor_id FROM residents WHERE phone = $1 LIMIT 1;",
        clean_phone,
    )

    if resident_row:
        resident_id = resident_row["id"]
        actor_id = resident_row["actor_id"]
    else:
        # Look up or create default resident actor
        actor_id = await conn.fetchval("SELECT id FROM actors WHERE role = 'RESIDENT' LIMIT 1;")
        if not actor_id:
            actor_id = await conn.fetchval(
                """
                INSERT INTO actors (name, role, phone)
                VALUES ($1, 'RESIDENT', $2)
                RETURNING id;
                """,
                f"Inbound Caller {clean_phone}",
                clean_phone,
            )

        # Look up or create default property
        property_id = await conn.fetchval("SELECT id FROM properties LIMIT 1;")
        if not property_id:
            property_id = await conn.fetchval(
                """
                INSERT INTO properties (name, address, timezone)
                VALUES ('Default Property', '123 Main St, Peshawar', 'Asia/Karachi')
                RETURNING id;
                """
            )

        suffix = clean_phone[-4:] if len(clean_phone) >= 4 else clean_phone
        resident_id = await conn.fetchval(
            """
            INSERT INTO residents (actor_id, first_name, last_name, phone, unit_number, access_instructions)
            VALUES ($1, 'Inbound', $2, $3, 'SIP-1A', 'Gate access via phone verification')
            RETURNING id;
            """,
            actor_id,
            f"Caller {suffix}",
            clean_phone,
        )

    # Fetch property_id
    property_id = await conn.fetchval("SELECT id FROM properties LIMIT 1;")
    room = livekit_room or f"sip-room-{clean_phone[-6:] if len(clean_phone) >= 6 else 'default'}"

    # Initialize call_session and active workflow
    call_id, workflow_id = await create_call(
        conn=conn,
        actor_id=actor_id,
        resident_id=resident_id,
        property_id=property_id,
        livekit_room=room,
    )

    return resident_id, call_id, workflow_id


async def record_sip_disconnect(
    conn: asyncpg.Connection,
    call_id: UUID,
) -> None:
    """Mark call_session as DISCONNECTED upon SIP or WebRTC media termination.

    Invariant 12: Closing media does not close durable work. Active workflows,
    reconciliation, and repair obligations remain active and asynchronous.
    """
    if not conn.is_in_transaction():
        raise RuntimeError(
            "record_sip_disconnect must be executed within an active transaction block"
        )

    updated_id = await conn.fetchval(
        """
        UPDATE call_sessions
        SET status = 'DISCONNECTED',
            ended_at = clock_timestamp(),
            updated_at = clock_timestamp()
        WHERE id = $1
        RETURNING id;
        """,
        call_id,
    )
    if not updated_id:
        raise ProblemDetailError(
            status=404,
            type_="https://mira.agent/problems/session-not-found",
            title="Call Session Not Found",
            detail=f"Call session {call_id} does not exist",
            instance=f"/v1/telephony/sip-disconnect/{call_id}",
            trace_id="trace-sip-disconnect",
        )


async def accept_intent_revision(
    conn: asyncpg.Connection,
    workflow_id: UUID,
    expected_intent_revision: int,
    intent_type: str,
    parameters: dict[str, Any],
    change_category: str = "PARAMETER_CORRECTION",
    source_utterance_id: UUID | None = None,
    trace_id: str = "trace-default",
) -> int:
    """Accept intent revision inside a PostgreSQL transaction.

    Enforces Invariant 1 (accepted intent is durable) and Rule 00.1 (lock workflows FOR UPDATE).
    """
    if not conn.is_in_transaction():
        raise RuntimeError(
            "accept_intent_revision must be executed within an active transaction block"
        )

    # 1. Acquire row lock on workflow
    workflow_row = await conn.fetchrow(
        """
        SELECT current_revision, version
        FROM workflows
        WHERE id = $1
        FOR UPDATE;
        """,
        workflow_id,
    )

    if not workflow_row:
        raise ValueError(f"Workflow {workflow_id} not found")

    current_revision: int = workflow_row["current_revision"]

    # 2. Concurrency verification: expected_revision must match current_revision
    if expected_intent_revision != current_revision:
        raise StaleIntentRevisionConflict(
            instance=f"/v1/workflows/{workflow_id}/revisions",
            trace_id=trace_id,
            expected_revision=expected_intent_revision,
            current_revision=current_revision,
        )

    new_revision = current_revision + 1

    # 3. Insert new monotonic IntentRevision
    await conn.execute(
        """
        INSERT INTO intent_revisions (
            workflow_id, revision_no, intent_type, change_category, parameters, source_utterance_id
        )
        VALUES ($1, $2, $3, $4, $5, $6);
        """,
        workflow_id,
        new_revision,
        intent_type,
        change_category,
        json.dumps(parameters),
        source_utterance_id,
    )

    # 4. Advance workflow aggregate
    await conn.execute(
        """
        UPDATE workflows
        SET current_revision = $1, version = version + 1, updated_at = clock_timestamp()
        WHERE id = $2;
        """,
        new_revision,
        workflow_id,
    )

    # 5. Cancel pre-dispatch operations for older revisions
    await conn.execute(
        """
        UPDATE operations
        SET processing_phase = 'TERMINAL',
            applicability = 'SUPERSEDED',
            speech_eligibility = 'BLOCKED',
            updated_at = clock_timestamp()
        WHERE workflow_id = $1
          AND intent_revision < $2
          AND processing_phase IN ('DRAFT', 'READY');
        """,
        workflow_id,
        new_revision,
    )

    # 6. Mark dispatched/in-flight operations superseded & schedule reconciliation
    await conn.execute(
        """
        UPDATE operations
        SET applicability = 'SUPERSEDED',
            reconciliation_required = true,
            updated_at = clock_timestamp()
        WHERE workflow_id = $1
          AND intent_revision < $2
          AND processing_phase NOT IN ('DRAFT', 'READY', 'TERMINAL');
        """,
        workflow_id,
        new_revision,
    )

    # 7. Invalidate unpublished older claim permits
    await conn.execute(
        """
        UPDATE claim_permits
        SET state = 'INVALIDATED',
            invalidated_at = clock_timestamp()
        WHERE workflow_id = $1
          AND intent_revision < $2
          AND state IN ('AUTHORIZED', 'QUEUED', 'PUBLISHED');
        """,
        workflow_id,
        new_revision,
    )

    # 7b. Invalidate superseded verification receipts
    await conn.execute(
        """
        UPDATE verification_receipts
        SET invalidated_at = clock_timestamp()
        WHERE workflow_id = $1
          AND intent_revision < $2
          AND invalidated_at IS NULL;
        """,
        workflow_id,
        new_revision,
    )

    # 8. Append monotonic workflow_event + outbox entry
    seq: int = await conn.fetchval(
        """
        SELECT COALESCE(MAX(workflow_sequence), 0) + 1
        FROM workflow_events
        WHERE workflow_id = $1;
        """,
        workflow_id,
    )

    event_id: UUID = await conn.fetchval(
        """
        INSERT INTO workflow_events (
            workflow_id, workflow_sequence, event_type, intent_revision, payload
        )
        VALUES ($1, $2, 'INTENT_REVISION_ACCEPTED', $3, $4)
        RETURNING id;
        """,
        workflow_id,
        seq,
        new_revision,
        json.dumps({"intent_type": intent_type, "parameters": parameters}),
    )

    await conn.execute(
        """
        INSERT INTO outbox (event_id, destination)
        VALUES ($1, $2);
        """,
        event_id,
        OutboxDestination.INTERNAL_TIMELINE.value,
    )

    return new_revision


async def prepare_operation(
    conn: asyncpg.Connection,
    workflow_id: UUID,
    intent_revision: int,
    idempotency_key: str,
    request_hash: str,
    operation_type: str,
) -> UUID:
    """Create or retrieve a stable logical operation.

    Enforces Invariant 2 (stable logical operation identity).
    """
    if not conn.is_in_transaction():
        raise RuntimeError("prepare_operation must be executed within an active transaction block")

    existing = await conn.fetchrow(
        """
        SELECT id, request_hash
        FROM operations
        WHERE idempotency_key = $1;
        """,
        idempotency_key,
    )

    if existing:
        if existing["request_hash"] != request_hash:
            raise IdempotencyConflict(
                instance=f"/v1/operations/{existing['id']}",
                trace_id="trace-default",
                idempotency_key=idempotency_key,
            )
        op_id: UUID = existing["id"]
        return op_id

    created_id: UUID = await conn.fetchval(
        """
        INSERT INTO operations (
            workflow_id, intent_revision, idempotency_key, request_hash, operation_type,
            processing_phase, effect_knowledge, applicability, speech_eligibility, lock_version
        )
        VALUES ($1, $2, $3, $4, $5, 'READY', 'NOT_ATTEMPTED', 'CURRENT', 'BLOCKED', 1)
        RETURNING id;
        """,
        workflow_id,
        intent_revision,
        idempotency_key,
        request_hash,
        operation_type,
    )
    return created_id


async def commit_local_appointment(
    conn: asyncpg.Connection,
    workflow_id: UUID,
    operation_id: UUID,
    appointment_id: UUID,
    expected_resource_version: int,
    new_start: datetime,
    new_end: datetime,
    iana_timezone: str = "Asia/Karachi",
    trace_id: str = "trace-default",
) -> dict[str, Any]:
    """Execute local appointment update with strict deterministic lock ordering.

    Lock Order (Rule 00.1): workflows -> operations -> appointments.
    """
    if not conn.is_in_transaction():
        raise RuntimeError(
            "commit_local_appointment must be executed within an active transaction block"
        )

    # 1. Lock workflow
    wf_row = await conn.fetchrow(
        "SELECT current_revision FROM workflows WHERE id = $1 FOR UPDATE;",
        workflow_id,
    )
    if not wf_row:
        raise ValueError(f"Workflow {workflow_id} not found")

    # 2. Lock operation
    op_row = await conn.fetchrow(
        "SELECT intent_revision, processing_phase, applicability FROM operations WHERE id = $1 FOR UPDATE;",
        operation_id,
    )
    if not op_row:
        raise ValueError(f"Operation {operation_id} not found")

    # Invariant: operation's revision must equal current workflow revision
    if wf_row["current_revision"] != op_row["intent_revision"]:
        raise StaleIntentRevisionConflict(
            instance=f"/v1/operations/{operation_id}",
            trace_id=trace_id,
            expected_revision=op_row["intent_revision"],
            current_revision=wf_row["current_revision"],
        )

    # Invariant: superseded or terminal operations must never be resurrected
    if op_row["applicability"] != "CURRENT":
        raise StaleIntentRevisionConflict(
            instance=f"/v1/operations/{operation_id}",
            trace_id=trace_id,
            expected_revision=op_row["intent_revision"],
            current_revision=wf_row["current_revision"],
        )
    if op_row["processing_phase"] == "TERMINAL":
        raise RuntimeError(f"Operation {operation_id} is already in TERMINAL phase")

    # 3. Lock appointment domain resource
    apt_row = await conn.fetchrow(
        "SELECT lock_version, slot_start, slot_end, status FROM appointments WHERE id = $1 FOR UPDATE;",
        appointment_id,
    )
    if not apt_row:
        raise ValueError(f"Appointment {appointment_id} not found")

    current_lock_version: int = apt_row["lock_version"]
    if current_lock_version != expected_resource_version:
        raise StaleResourceVersionConflict(
            instance=f"/v1/appointments/{appointment_id}",
            trace_id=trace_id,
            expected_version=expected_resource_version,
            current_version=current_lock_version,
        )

    before_state = {
        "slot_start": apt_row["slot_start"].isoformat(),
        "slot_end": apt_row["slot_end"].isoformat(),
        "status": apt_row["status"],
        "lock_version": current_lock_version,
    }

    # 4. Mutate appointment with optimistic version increment
    new_lock_version: int = await conn.fetchval(
        """
        UPDATE appointments
        SET slot_start = $1,
            slot_end = $2,
            iana_timezone = $3,
            status = 'CONFIRMED',
            lock_version = lock_version + 1,
            updated_at = clock_timestamp()
        WHERE id = $4
        RETURNING lock_version;
        """,
        new_start,
        new_end,
        iana_timezone,
        appointment_id,
    )

    after_state = {
        "slot_start": new_start.isoformat(),
        "slot_end": new_end.isoformat(),
        "status": "CONFIRMED",
        "lock_version": new_lock_version,
    }

    # 5. Append effect_ledger record
    await conn.execute(
        """
        INSERT INTO effect_ledger (
            workflow_id, operation_id, entity_type, entity_id, effect_action, before_state, after_state
        )
        VALUES ($1, $2, 'APPOINTMENT', $3, 'MODIFIED', $4, $5);
        """,
        workflow_id,
        operation_id,
        appointment_id,
        json.dumps(before_state),
        json.dumps(after_state),
    )

    # 6. Update operation dimensions: TERMINAL, PRESENT, CURRENT, CLAIM_PERMITTED
    await conn.execute(
        """
        UPDATE operations
        SET processing_phase = 'TERMINAL',
            effect_knowledge = 'PRESENT',
            applicability = 'CURRENT',
            speech_eligibility = 'CLAIM_PERMITTED',
            updated_at = clock_timestamp()
        WHERE id = $1;
        """,
        operation_id,
    )

    # 7. Append workflow_event + outbox
    seq: int = await conn.fetchval(
        """
        SELECT COALESCE(MAX(workflow_sequence), 0) + 1
        FROM workflow_events
        WHERE workflow_id = $1;
        """,
        workflow_id,
    )

    event_id: UUID = await conn.fetchval(
        """
        INSERT INTO workflow_events (
            workflow_id, workflow_sequence, event_type, intent_revision, operation_id, payload
        )
        VALUES ($1, $2, 'APPOINTMENT_COMMITTED', $3, $4, $5)
        RETURNING id;
        """,
        workflow_id,
        seq,
        op_row["intent_revision"],
        operation_id,
        json.dumps(after_state),
    )

    await conn.execute(
        "INSERT INTO outbox (event_id, destination) VALUES ($1, $2);",
        event_id,
        OutboxDestination.INTERNAL_TIMELINE.value,
    )

    return {
        "appointment_id": str(appointment_id),
        "previous_version": current_lock_version,
        "new_version": new_lock_version,
        "before_state": before_state,
        "after_state": after_state,
    }
