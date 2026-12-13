"""Transactional command handlers enforcing deterministic lock order and invariants.

Deterministic Lock Order (Rule 00.1):
workflows -> operations -> domain resource (appointments/tickets) -> claim_permits
"""

import hashlib
import json
from datetime import datetime
from typing import Any
from uuid import UUID

import asyncpg
from domain import OutboxDestination
from domain.appointment_time import normalize_residential_service_type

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

        resident_id = await conn.fetchval(
            """
            INSERT INTO residents (actor_id, first_name, last_name, phone, unit_number, access_instructions)
            VALUES ($1, 'Unknown', 'Caller', $2, '', 'Gate access via phone verification')
            RETURNING id;
            """,
            actor_id,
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


async def get_reception_context(conn: asyncpg.Connection, call_id: UUID) -> dict[str, Any]:
    """Return only the caller's own profile and active appointments for the live call."""
    row = await conn.fetchrow(
        """
        SELECT cs.resident_id, r.first_name, r.last_name, r.unit_number
        FROM call_sessions cs
        JOIN residents r ON r.id = cs.resident_id
        WHERE cs.id = $1;
        """,
        call_id,
    )
    if not row:
        raise ProblemDetailError(
            status=404,
            type_="https://mira.agent/problems/not-found",
            title="Call Session Not Found",
            detail=f"Call session {call_id} not found",
            instance=f"/v1/calls/{call_id}",
            trace_id="trace-reception-context",
        )

    first_name = str(row["first_name"]).strip()
    last_name = str(row["last_name"]).strip()
    unit_number = str(row["unit_number"]).strip()
    profile_complete = (
        first_name.lower() not in {"", "unknown", "inbound"}
        and last_name.lower() not in {"", "caller"}
        and bool(unit_number)
        and not unit_number.upper().startswith("SIP-")
    )
    appointments = await conn.fetch(
        """
        SELECT a.id, a.slot_start, a.slot_end, a.status, a.iana_timezone,
               a.provider_booking_id, a.lock_version, t.category AS service_type
        FROM appointments a
        JOIN maintenance_tickets t ON t.id = a.ticket_id
        WHERE a.resident_id = $1
          AND a.status = 'CONFIRMED'
          AND a.slot_end > clock_timestamp()
        ORDER BY a.slot_start, a.id;
        """,
        row["resident_id"],
    )
    resident = {
        "name": f"{first_name} {last_name}".strip(),
        "unit": unit_number,
        "unit_number": unit_number,
        "profile_complete": profile_complete,
    }
    return {
        "resident": resident,
        "resident_profile": resident,
        "is_new": not profile_complete,
        "active_appointments": [
            {
                "id": str(appointment["id"]),
                "provider_booking_id": (
                    str(appointment["provider_booking_id"])
                    if appointment["provider_booking_id"]
                    else None
                ),
                "service_type": appointment["service_type"],
                "slot_start": appointment["slot_start"].isoformat(),
                "slot_end": appointment["slot_end"].isoformat(),
                "iana_timezone": appointment["iana_timezone"],
                "status": appointment["status"],
                "lock_version": appointment["lock_version"],
            }
            for appointment in appointments
        ],
    }


async def update_resident_profile_for_call(
    conn: asyncpg.Connection,
    call_id: UUID,
    full_name: str,
    unit_number: str,
) -> dict[str, Any]:
    """Update profile fields only through the resident bound to this active call."""
    if not conn.is_in_transaction():
        raise RuntimeError(
            "update_resident_profile_for_call must run inside an active transaction block"
        )
    parts = full_name.strip().split()
    normalized_name = " ".join(parts)
    unit = unit_number.strip()
    last_name = " ".join(parts[1:])
    if (
        len(parts) < 2
        or len(parts[0]) > 128
        or len(last_name) > 128
        or len(normalized_name) > 255
        or not unit
        or len(unit) > 64
    ):
        raise ValueError("A full name and valid unit number are required")

    session = await conn.fetchrow(
        "SELECT resident_id FROM call_sessions WHERE id = $1 AND status = 'ACTIVE' FOR UPDATE;",
        call_id,
    )
    if not session:
        raise ProblemDetailError(
            status=404,
            type_="https://mira.agent/problems/not-found",
            title="Active Call Session Not Found",
            detail=f"Active call session {call_id} not found",
            instance=f"/v1/calls/{call_id}/resident-profile",
            trace_id="trace-resident-profile",
        )

    first_name = parts[0]
    await conn.execute(
        """
        UPDATE residents
        SET first_name = $1, last_name = $2, unit_number = $3,
            updated_at = clock_timestamp()
        WHERE id = $4;
        """,
        first_name,
        last_name,
        unit,
        session["resident_id"],
    )
    return {
        "name": f"{first_name} {last_name}",
        "unit_number": unit,
        "profile_complete": True,
    }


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

    # In-flight external effects must be reconciled before a replacement is dispatched.
    await conn.execute(
        """
        INSERT INTO reconciliation_jobs (job_type, workflow_id, operation_id, status)
        SELECT 'RECONCILE_OPERATION', $1, o.id, 'PENDING'
        FROM operations o
        WHERE o.workflow_id = $1
          AND o.intent_revision < $2
          AND o.processing_phase NOT IN ('DRAFT', 'READY', 'TERMINAL')
          AND NOT EXISTS (
              SELECT 1
              FROM reconciliation_jobs j
              WHERE j.operation_id = o.id
                AND j.job_type = 'RECONCILE_OPERATION'
                AND j.status IN ('PENDING', 'RUNNING')
          );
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
    target_appointment_id: UUID | None = None,
    processing_phase: str = "READY",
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
            processing_phase, effect_knowledge, applicability, speech_eligibility,
            lock_version, target_appointment_id
        )
        VALUES ($1, $2, $3, $4, $5, $6, 'NOT_ATTEMPTED', 'CURRENT', 'BLOCKED', 1, $7)
        RETURNING id;
        """,
        workflow_id,
        intent_revision,
        idempotency_key,
        request_hash,
        operation_type,
        processing_phase,
        target_appointment_id,
    )
    return created_id


async def accept_live_intent_revision(
    conn: asyncpg.Connection,
    workflow_id: UUID,
    expected_intent_revision: int,
    intent_type: str,
    parameters: dict[str, Any],
    change_category: str,
    speech_language: str = "ENGLISH",
) -> tuple[int, UUID | None]:
    """Atomically accept a live intent and enqueue its durable operation or reconciliation."""
    if not conn.is_in_transaction():
        raise RuntimeError(
            "accept_live_intent_revision must run inside an active transaction block"
        )

    workflow = await conn.fetchrow(
        """
        SELECT w.resident_id, w.current_revision, cs.property_id
        FROM workflows w
        JOIN call_sessions cs ON cs.id = w.call_session_id
        WHERE w.id = $1
        FOR UPDATE OF w;
        """,
        workflow_id,
    )
    if not workflow:
        raise ValueError(f"Workflow {workflow_id} not found")

    if intent_type not in {
        "BOOK_APPOINTMENT",
        "RESCHEDULE_APPOINTMENT",
        "CANCEL_APPOINTMENT",
    }:
        revision = await accept_intent_revision(
            conn,
            workflow_id=workflow_id,
            expected_intent_revision=expected_intent_revision,
            intent_type=intent_type,
            parameters=parameters,
            change_category=change_category,
        )
        return revision, None

    if speech_language not in {"ENGLISH", "URDU", "ROMAN_URDU", "PASHTO"}:
        speech_language = "ENGLISH"

    existing_active_operation = await conn.fetchrow(
        """
        SELECT id, intent_revision, processing_phase
        FROM operations
        WHERE workflow_id = $1
          AND intent_revision <= $2
          AND processing_phase NOT IN ('DRAFT', 'READY', 'TERMINAL')
        ORDER BY intent_revision DESC
        LIMIT 1;
        """,
        workflow_id,
        workflow["current_revision"],
    )
    waiting_for_reconciliation = existing_active_operation is not None
    target_appointment: Any = None

    if intent_type in {"RESCHEDULE_APPOINTMENT", "CANCEL_APPOINTMENT"} and not (
        waiting_for_reconciliation
    ):
        candidates = await conn.fetch(
            """
            SELECT a.id, a.lock_version, a.provider_booking_id, a.slot_start,
                   a.slot_end, t.category AS service_type
            FROM appointments a
            JOIN maintenance_tickets t ON t.id = a.ticket_id
            WHERE a.resident_id = $1
              AND a.status = 'CONFIRMED'
              AND a.provider_booking_id IS NOT NULL
              AND a.slot_end > clock_timestamp()
              AND NOT EXISTS (
                  SELECT 1 FROM operations o
                  WHERE o.target_appointment_id = a.id
                    AND o.processing_phase <> 'TERMINAL'
              )
            ORDER BY a.created_at, a.id;
            """,
            workflow["resident_id"],
        )
        requested_target_id = parameters.get("target_appointment_id")
        requested_service_type = parameters.get("service_type")
        normalized_service_type: str | None = None
        if requested_service_type:
            try:
                normalized_service_type = normalize_residential_service_type(
                    str(requested_service_type)
                )
            except ValueError as exc:
                raise ProblemDetailError(
                    status=422,
                    type_="https://mira.agent/problems/invalid-maintenance-category",
                    title="Invalid appointment service",
                    detail="The selected appointment service is not supported.",
                    instance=f"/v1/workflows/{workflow_id}/revisions",
                    trace_id="trace-live-intent",
                ) from exc

        if requested_target_id:
            try:
                target_uuid = UUID(str(requested_target_id))
            except ValueError as exc:
                raise ProblemDetailError(
                    status=422,
                    type_="https://mira.agent/problems/invalid-appointment-target",
                    title="Invalid appointment target",
                    detail="The selected appointment is not valid.",
                    instance=f"/v1/workflows/{workflow_id}/revisions",
                    trace_id="trace-live-intent",
                ) from exc
            selected = [candidate for candidate in candidates if candidate["id"] == target_uuid]
        elif normalized_service_type:
            selected = [
                candidate
                for candidate in candidates
                if candidate["service_type"] == normalized_service_type
            ]
        else:
            selected = candidates if len(candidates) == 1 else []

        if len(selected) != 1:
            raise ProblemDetailError(
                status=409,
                type_="https://mira.agent/problems/appointment-target-ambiguous",
                title="A unique active appointment target is required",
                detail=(
                    "Select one current appointment owned by this resident before "
                    "rescheduling or cancellation."
                ),
                instance=f"/v1/workflows/{workflow_id}/revisions",
                trace_id="trace-live-intent",
            )
        target_appointment = selected[0]

        requested_provider_id = parameters.get("provider_booking_id")
        if requested_provider_id and str(target_appointment["provider_booking_id"]) != str(
            requested_provider_id
        ):
            raise ProblemDetailError(
                status=409,
                type_="https://mira.agent/problems/appointment-target-changed",
                title="Appointment selection changed",
                detail="The provider booking no longer matches the selected appointment.",
                instance=f"/v1/workflows/{workflow_id}/revisions",
                trace_id="trace-live-intent",
            )
        requested_version = parameters.get("expected_resource_version")
        if requested_version is not None:
            try:
                parsed_version = int(requested_version)
            except (TypeError, ValueError) as exc:
                raise ProblemDetailError(
                    status=422,
                    type_="https://mira.agent/problems/invalid-resource-version",
                    title="Invalid appointment version",
                    detail="The selected appointment version is not valid.",
                    instance=f"/v1/workflows/{workflow_id}/revisions",
                    trace_id="trace-live-intent",
                ) from exc
            if parsed_version != target_appointment["lock_version"]:
                raise StaleResourceVersionConflict(
                    instance=f"/v1/workflows/{workflow_id}/revisions",
                    trace_id="trace-live-intent",
                    expected_version=parsed_version,
                    current_version=target_appointment["lock_version"],
                )
        if (
            normalized_service_type
            and target_appointment["service_type"] != normalized_service_type
        ):
            raise ProblemDetailError(
                status=409,
                type_="https://mira.agent/problems/appointment-target-mismatch",
                title="Appointment selection changed",
                detail="The selected service does not match the current appointment.",
                instance=f"/v1/workflows/{workflow_id}/revisions",
                trace_id="trace-live-intent",
            )

    revision_parameters = dict(parameters)
    revision_parameters["speech_language"] = speech_language
    category: str | None = None
    if intent_type == "BOOK_APPOINTMENT":
        try:
            category = normalize_residential_service_type(
                str(
                    revision_parameters.get(
                        "category", revision_parameters.get("maintenance_issue", "PLUMBING")
                    )
                )
            )
        except ValueError as exc:
            raise ProblemDetailError(
                status=422,
                type_="https://mira.agent/problems/invalid-maintenance-category",
                title="Invalid maintenance category",
                detail="The requested maintenance category is not supported.",
                instance=f"/v1/workflows/{workflow_id}/revisions",
                trace_id="trace-live-intent",
            ) from exc
        revision_parameters["category"] = category
    if target_appointment:
        revision_parameters["target_appointment_id"] = str(target_appointment["id"])
        revision_parameters["expected_resource_version"] = target_appointment["lock_version"]
        revision_parameters["prior_slot_start"] = target_appointment["slot_start"].isoformat()
        revision_parameters["prior_slot_end"] = target_appointment["slot_end"].isoformat()

    revision = await accept_intent_revision(
        conn,
        workflow_id=workflow_id,
        expected_intent_revision=expected_intent_revision,
        intent_type=intent_type,
        parameters=revision_parameters,
        change_category=change_category,
    )

    if waiting_for_reconciliation:
        operation_type = (
            "CANCEL_APPOINTMENT" if intent_type == "CANCEL_APPOINTMENT" else "CREATE_APPOINTMENT"
        )
        ready_phase = "DRAFT"
        target_id = None
    elif intent_type == "BOOK_APPOINTMENT":
        operation_type = "CREATE_APPOINTMENT"
        ready_phase = "READY"
        target_id = None
    elif intent_type == "RESCHEDULE_APPOINTMENT":
        operation_type = "RESCHEDULE_APPOINTMENT"
        ready_phase = "READY"
        target_id = target_appointment["id"]
    else:
        operation_type = "CANCEL_APPOINTMENT"
        ready_phase = "READY"
        target_id = target_appointment["id"]

    semantic_request = {
        "operation_type": operation_type,
        "parameters": revision_parameters,
        "target_appointment_id": str(target_id) if target_id else None,
    }
    request_hash = hashlib.sha256(
        json.dumps(semantic_request, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    idempotency_key = f"op-{workflow_id}-rev{revision}-{operation_type.lower()}"

    operation_id = await prepare_operation(
        conn,
        workflow_id=workflow_id,
        intent_revision=revision,
        idempotency_key=idempotency_key,
        request_hash=request_hash,
        operation_type=operation_type,
        target_appointment_id=target_id,
        processing_phase=ready_phase,
    )

    if target_appointment:
        locked_target = await conn.fetchrow(
            """
            SELECT resident_id, status, lock_version, provider_booking_id
            FROM appointments
            WHERE id = $1
            FOR UPDATE;
            """,
            target_id,
        )
        if (
            not locked_target
            or locked_target["resident_id"] != workflow["resident_id"]
            or locked_target["status"] != "CONFIRMED"
            or locked_target["lock_version"] != target_appointment["lock_version"]
            or locked_target["provider_booking_id"] != target_appointment["provider_booking_id"]
        ):
            raise ProblemDetailError(
                status=409,
                type_="https://mira.agent/problems/stale-appointment",
                title="Appointment changed",
                detail="The active appointment changed while the request was being accepted.",
                instance=f"/v1/workflows/{workflow_id}/revisions",
                trace_id="trace-live-intent",
            )

    if operation_type == "CREATE_APPOINTMENT":
        if category is None:
            raise RuntimeError("Booking operation is missing a validated service category")
        ticket_id: UUID = await conn.fetchval(
            """
            INSERT INTO maintenance_tickets (
                resident_id, property_id, category, priority, title, description, status
            )
            VALUES ($1, $2, $3, 'STANDARD', $4, $5, 'OPEN')
            RETURNING id;
            """,
            workflow["resident_id"],
            workflow["property_id"],
            category,
            f"{category.title()} maintenance appointment",
            str(
                revision_parameters.get(
                    "maintenance_issue",
                    "Appointment requested through the MIRA voice assistant.",
                )
            ),
        )
        revision_parameters["ticket_id"] = str(ticket_id)
        await conn.execute(
            "UPDATE intent_revisions SET parameters = $1 WHERE workflow_id = $2 AND revision_no = $3;",
            json.dumps(revision_parameters),
            workflow_id,
            revision,
        )

    if ready_phase == "READY":
        await conn.execute(
            """
            INSERT INTO reconciliation_jobs (job_type, workflow_id, operation_id, status)
            VALUES ('DISPATCH_OPERATION', $1, $2, 'PENDING');
            """,
            workflow_id,
            operation_id,
        )

    event_id: UUID = await conn.fetchval(
        """
        INSERT INTO workflow_events (
            workflow_id, workflow_sequence, event_type, intent_revision, operation_id, payload
        )
        VALUES (
            $1,
            (SELECT COALESCE(MAX(workflow_sequence), 0) + 1
             FROM workflow_events WHERE workflow_id = $1),
            'OPERATION_QUEUED',
            $2,
            $3,
            $4
        )
        RETURNING id;
        """,
        workflow_id,
        revision,
        operation_id,
        json.dumps(
            {
                "operation_type": operation_type,
                "waiting_for_reconciliation": waiting_for_reconciliation,
            }
        ),
    )
    await conn.execute(
        "INSERT INTO outbox (event_id, destination) VALUES ($1, $2);",
        event_id,
        OutboxDestination.INTERNAL_TIMELINE.value,
    )

    return revision, operation_id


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
