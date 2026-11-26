"""Real PostgreSQL integration tests for Phase 1 invariants and execution rules.

Tests run against PostgreSQL on localhost:15432/mira_db.
"""

import asyncio
from datetime import UTC, datetime
from uuid import UUID, uuid4

import asyncpg
import pytest
from api_controller.commands import (
    accept_intent_revision,
    commit_local_appointment,
    create_call,
    prepare_operation,
)
from api_controller.errors import (
    StaleIntentRevisionConflict,
    StaleResourceVersionConflict,
)

from database.seeds.fixtures import seed_deterministic_fixtures

DB_URL = "postgresql://mira_user:mira_password@localhost:15432/mira_db"


@pytest.fixture
async def pg_conn() -> asyncpg.Connection:
    conn = await asyncpg.connect(DB_URL)
    # Clean tables for test isolation
    await conn.execute(
        """
        TRUNCATE appointments, call_sessions, workflows, operations,
                 verification_receipts, handoffs, evaluation_runs CASCADE;
        """
    )
    await seed_deterministic_fixtures(conn)
    yield conn
    await conn.close()


@pytest.mark.asyncio
async def test_all_30_tables_exist(pg_conn: asyncpg.Connection) -> None:
    """Verify that all 30 authoritative tables are created in PostgreSQL."""
    rows = await pg_conn.fetch(
        """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'public'
          AND table_name != 'alembic_version'
        ORDER BY table_name;
        """
    )
    table_names = [r["table_name"] for r in rows]
    assert len(table_names) >= 30, (
        f"Expected at least 30 tables, got {len(table_names)}: {table_names}"
    )


@pytest.mark.asyncio
async def test_concurrent_revision_acceptance_serializes_and_rejects_stale(
    pg_conn: asyncpg.Connection,
) -> None:
    """Invariant 1 & Rule 00.1: Concurrent intent revisions serialize cleanly.

    Exactly one wins revision 2, competitor receives RFC 9457 409 Conflict.
    """
    seeds = await seed_deterministic_fixtures(pg_conn)
    async with pg_conn.transaction():
        call_id, wf_id = await create_call(
            pg_conn,
            seeds["actor_resident_id"],
            seeds["resident_id"],
            seeds["property_id"],
            "room-concurrency-test",
        )

        # Initial revision 1
        rev1 = await accept_intent_revision(
            pg_conn,
            workflow_id=wf_id,
            expected_intent_revision=0,
            intent_type="BOOK_APPOINTMENT",
            parameters={"slot_start": "2026-09-24T15:00:00+05:00"},
            change_category="INITIAL",
        )
    assert rev1 == 1

    # Open two separate connections to simulate concurrent competing requests
    conn1 = await asyncpg.connect(DB_URL)
    conn2 = await asyncpg.connect(DB_URL)

    async def try_accept(conn: asyncpg.Connection, slot: str) -> int:
        async with conn.transaction():
            return await accept_intent_revision(
                conn,
                workflow_id=wf_id,
                expected_intent_revision=1,  # Both race expecting revision 1
                intent_type="RESCHEDULE_APPOINTMENT",
                parameters={"slot_start": slot},
                change_category="PARAMETER_CORRECTION",
            )

    results = await asyncio.gather(
        try_accept(conn1, "2026-09-24T16:00:00+05:00"),
        try_accept(conn2, "2026-09-24T17:00:00+05:00"),
        return_exceptions=True,
    )

    await conn1.close()
    await conn2.close()

    successes = [r for r in results if isinstance(r, int)]
    conflicts = [r for r in results if isinstance(r, StaleIntentRevisionConflict)]

    assert len(successes) == 1, f"Expected exactly 1 success, got {results}"
    assert successes[0] == 2
    assert len(conflicts) == 1, f"Expected exactly 1 conflict, got {results}"
    assert conflicts[0].status == 409
    assert conflicts[0].current_revision == 2


@pytest.mark.asyncio
async def test_overlapping_active_appointments_rejected_by_gist_exclusion(
    pg_conn: asyncpg.Connection,
) -> None:
    """Rule 00.5: PostgreSQL GiST exclusion constraint prevents overlapping active slots."""
    seeds = await seed_deterministic_fixtures(pg_conn)
    contractor_id = seeds["contractor_id"]
    ticket_id = seeds["ticket_id"]
    resident_id = seeds["resident_id"]

    slot1_start = datetime(2026, 9, 24, 15, 0, tzinfo=UTC)
    slot1_end = datetime(2026, 9, 24, 15, 30, tzinfo=UTC)

    # Insert first active appointment (HELD)
    apt1_id: UUID = await pg_conn.fetchval(
        """
        INSERT INTO appointments (ticket_id, resident_id, contractor_id, slot_start, slot_end, status)
        VALUES ($1, $2, $3, $4, $5, 'HELD')
        RETURNING id;
        """,
        ticket_id,
        resident_id,
        contractor_id,
        slot1_start,
        slot1_end,
    )

    # Overlapping slot for same contractor (15:15 - 15:45)
    overlap_start = datetime(2026, 9, 24, 15, 15, tzinfo=UTC)
    overlap_end = datetime(2026, 9, 24, 15, 45, tzinfo=UTC)

    # Must fail with PostgreSQL ExclusionViolationError (23P01)
    with pytest.raises(asyncpg.exceptions.ExclusionViolationError):
        await pg_conn.execute(
            """
            INSERT INTO appointments (ticket_id, resident_id, contractor_id, slot_start, slot_end, status)
            VALUES ($1, $2, $3, $4, $5, 'CONFIRMED');
            """,
            ticket_id,
            resident_id,
            contractor_id,
            overlap_start,
            overlap_end,
        )

    # Cancel first appointment -> slot is freed
    await pg_conn.execute(
        "UPDATE appointments SET status = 'CANCELLED' WHERE id = $1;",
        apt1_id,
    )

    # Now overlapping slot must succeed
    apt2_id = await pg_conn.fetchval(
        """
        INSERT INTO appointments (ticket_id, resident_id, contractor_id, slot_start, slot_end, status)
        VALUES ($1, $2, $3, $4, $5, 'CONFIRMED')
        RETURNING id;
        """,
        ticket_id,
        resident_id,
        contractor_id,
        overlap_start,
        overlap_end,
    )
    assert apt2_id is not None


@pytest.mark.asyncio
async def test_accept_revision_2_marks_uncommitted_revision_1_terminal_superseded(
    pg_conn: asyncpg.Connection,
) -> None:
    """Accepting revision 2 cancels pre-dispatch revision 1 operations and marks in-flight superseded."""
    seeds = await seed_deterministic_fixtures(pg_conn)
    async with pg_conn.transaction():
        _, wf_id = await create_call(
            pg_conn,
            seeds["actor_resident_id"],
            seeds["resident_id"],
            seeds["property_id"],
            "room-lifecycle-test",
        )

        # Rev 1 accepted
        await accept_intent_revision(
            pg_conn,
            workflow_id=wf_id,
            expected_intent_revision=0,
            intent_type="BOOK_APPOINTMENT",
            parameters={"slot_start": "2026-09-24T15:00:00+05:00"},
        )

        # Op 1: Pre-dispatch (READY)
        op1_id = await prepare_operation(
            pg_conn,
            workflow_id=wf_id,
            intent_revision=1,
            idempotency_key=f"idemp-{uuid4()}",
            request_hash="hash-op1",
            operation_type="CREATE_APPOINTMENT",
        )

        # Op 2: In-flight (DISPATCH_RECORDED)
        op2_id = await prepare_operation(
            pg_conn,
            workflow_id=wf_id,
            intent_revision=1,
            idempotency_key=f"idemp-{uuid4()}",
            request_hash="hash-op2",
            operation_type="CREATE_APPOINTMENT",
        )
        await pg_conn.execute(
            "UPDATE operations SET processing_phase = 'DISPATCH_RECORDED' WHERE id = $1;",
            op2_id,
        )

        # Now accept revision 2
        await accept_intent_revision(
            pg_conn,
            workflow_id=wf_id,
            expected_intent_revision=1,
            intent_type="RESCHEDULE_APPOINTMENT",
            parameters={"slot_start": "2026-09-24T16:00:00+05:00"},
        )

    # Verify Op 1 transitioned to TERMINAL, SUPERSEDED, BLOCKED
    row1 = await pg_conn.fetchrow(
        "SELECT processing_phase, applicability, speech_eligibility FROM operations WHERE id = $1;",
        op1_id,
    )
    assert row1["processing_phase"] == "TERMINAL"
    assert row1["applicability"] == "SUPERSEDED"
    assert row1["speech_eligibility"] == "BLOCKED"

    # Verify Op 2 marked SUPERSEDED and reconciliation_required = true
    row2 = await pg_conn.fetchrow(
        "SELECT processing_phase, applicability, reconciliation_required FROM operations WHERE id = $1;",
        op2_id,
    )
    assert row2["processing_phase"] == "DISPATCH_RECORDED"
    assert row2["applicability"] == "SUPERSEDED"
    assert row2["reconciliation_required"] is True


@pytest.mark.asyncio
async def test_reschedule_preserves_full_auditable_history(
    pg_conn: asyncpg.Connection,
) -> None:
    """A 3 PM -> 4 PM local reschedule preserves complete auditable history."""
    seeds = await seed_deterministic_fixtures(pg_conn)
    async with pg_conn.transaction():
        _, wf_id = await create_call(
            pg_conn,
            seeds["actor_resident_id"],
            seeds["resident_id"],
            seeds["property_id"],
            "room-reschedule-test",
        )

        # 1. Revision 1 (3 PM)
        await accept_intent_revision(
            pg_conn,
            workflow_id=wf_id,
            expected_intent_revision=0,
            intent_type="BOOK_APPOINTMENT",
            parameters={"slot_start": "2026-09-24T15:00:00+05:00"},
        )

        # Initial appointment at 3 PM
        start_3pm = datetime(2026, 9, 24, 15, 0, tzinfo=UTC)
        end_3pm = datetime(2026, 9, 24, 15, 30, tzinfo=UTC)
        apt_id: UUID = await pg_conn.fetchval(
            """
            INSERT INTO appointments (ticket_id, resident_id, contractor_id, slot_start, slot_end, status, lock_version)
            VALUES ($1, $2, $3, $4, $5, 'CONFIRMED', 1)
            RETURNING id;
            """,
            seeds["ticket_id"],
            seeds["resident_id"],
            seeds["contractor_id"],
            start_3pm,
            end_3pm,
        )

        # 2. Caller modifies intent to 4 PM -> Revision 2
        await accept_intent_revision(
            pg_conn,
            workflow_id=wf_id,
            expected_intent_revision=1,
            intent_type="RESCHEDULE_APPOINTMENT",
            parameters={"slot_start": "2026-09-24T16:00:00+05:00"},
        )

        # 3. Prepare Operation under Revision 2
        op2_id = await prepare_operation(
            pg_conn,
            workflow_id=wf_id,
            intent_revision=2,
            idempotency_key=f"idemp-{uuid4()}",
            request_hash="hash-reschedule-4pm",
            operation_type="RESCHEDULE_APPOINTMENT",
        )

    # 4. Commit Local Appointment to 4 PM
    start_4pm = datetime(2026, 9, 24, 16, 0, tzinfo=UTC)
    end_4pm = datetime(2026, 9, 24, 16, 30, tzinfo=UTC)

    # Test stale version rejection: expected_resource_version=99 fails with 409
    with pytest.raises(StaleResourceVersionConflict) as exc_info:
        async with pg_conn.transaction():
            await commit_local_appointment(
                pg_conn,
                workflow_id=wf_id,
                operation_id=op2_id,
                appointment_id=apt_id,
                expected_resource_version=99,
                new_start=start_4pm,
                new_end=end_4pm,
            )
    assert exc_info.value.status == 409
    assert exc_info.value.current_version == 1

    # Commit with correct version 1
    async with pg_conn.transaction():
        commit_res = await commit_local_appointment(
            pg_conn,
            workflow_id=wf_id,
            operation_id=op2_id,
            appointment_id=apt_id,
            expected_resource_version=1,
            new_start=start_4pm,
            new_end=end_4pm,
        )
    assert commit_res["new_version"] == 2

    # Verify auditable history:
    # a. intent_revisions has rev 1 and rev 2
    revisions = await pg_conn.fetch(
        "SELECT revision_no, intent_type FROM intent_revisions WHERE workflow_id = $1 ORDER BY revision_no;",
        wf_id,
    )
    assert len(revisions) == 2
    assert revisions[0]["revision_no"] == 1
    assert revisions[1]["revision_no"] == 2

    # b. effect_ledger recorded before (3 PM) and after (4 PM)
    effects = await pg_conn.fetch(
        "SELECT entity_type, effect_action, before_state, after_state FROM effect_ledger WHERE workflow_id = $1;",
        wf_id,
    )
    assert len(effects) == 1
    assert effects[0]["effect_action"] == "MODIFIED"

    # c. workflow_events preserves monotonic causal sequence
    events = await pg_conn.fetch(
        "SELECT workflow_sequence, event_type FROM workflow_events WHERE workflow_id = $1 ORDER BY workflow_sequence;",
        wf_id,
    )
    assert len(events) == 3
    assert events[0]["workflow_sequence"] == 1
    assert events[0]["event_type"] == "INTENT_REVISION_ACCEPTED"
    assert events[1]["workflow_sequence"] == 2
    assert events[1]["event_type"] == "INTENT_REVISION_ACCEPTED"
    assert events[2]["workflow_sequence"] == 3
    assert events[2]["event_type"] == "APPOINTMENT_COMMITTED"


@pytest.mark.asyncio
async def test_command_handlers_require_active_transaction(
    pg_conn: asyncpg.Connection,
) -> None:
    """H-01: Transactional command handlers fail fast if called outside an active transaction."""
    seeds = await seed_deterministic_fixtures(pg_conn)
    dummy_id = uuid4()
    now = datetime(2026, 9, 24, 16, 0, tzinfo=UTC)
    end = datetime(2026, 9, 24, 16, 30, tzinfo=UTC)

    with pytest.raises(RuntimeError, match="active transaction"):
        await create_call(
            pg_conn,
            seeds["actor_resident_id"],
            seeds["resident_id"],
            seeds["property_id"],
            "room-no-tx",
        )

    with pytest.raises(RuntimeError, match="active transaction"):
        await accept_intent_revision(
            pg_conn,
            workflow_id=dummy_id,
            expected_intent_revision=0,
            intent_type="BOOK_APPOINTMENT",
            parameters={},
        )

    with pytest.raises(RuntimeError, match="active transaction"):
        await prepare_operation(
            pg_conn,
            workflow_id=dummy_id,
            intent_revision=1,
            idempotency_key="no-tx-key",
            request_hash="no-tx-hash",
            operation_type="CREATE_APPOINTMENT",
        )

    with pytest.raises(RuntimeError, match="active transaction"):
        await commit_local_appointment(
            pg_conn,
            workflow_id=dummy_id,
            operation_id=dummy_id,
            appointment_id=dummy_id,
            expected_resource_version=1,
            new_start=now,
            new_end=end,
        )


@pytest.mark.asyncio
async def test_commit_local_appointment_rejects_superseded_and_terminal_operations(
    pg_conn: asyncpg.Connection,
) -> None:
    """H-02: Superseded or TERMINAL operations cannot be committed or resurrected."""
    seeds = await seed_deterministic_fixtures(pg_conn)
    async with pg_conn.transaction():
        _, wf_id = await create_call(
            pg_conn,
            seeds["actor_resident_id"],
            seeds["resident_id"],
            seeds["property_id"],
            "room-superseded-guard",
        )
        await accept_intent_revision(
            pg_conn,
            workflow_id=wf_id,
            expected_intent_revision=0,
            intent_type="BOOK_APPOINTMENT",
            parameters={"slot_start": "2026-09-24T15:00:00+05:00"},
        )
        op_superseded_id = await prepare_operation(
            pg_conn,
            workflow_id=wf_id,
            intent_revision=1,
            idempotency_key=f"idemp-{uuid4()}",
            request_hash="hash-sup",
            operation_type="RESCHEDULE_APPOINTMENT",
        )
        op_terminal_id = await prepare_operation(
            pg_conn,
            workflow_id=wf_id,
            intent_revision=1,
            idempotency_key=f"idemp-{uuid4()}",
            request_hash="hash-term",
            operation_type="RESCHEDULE_APPOINTMENT",
        )
        apt_id: UUID = await pg_conn.fetchval(
            """
            INSERT INTO appointments (ticket_id, resident_id, contractor_id, slot_start, slot_end, status, lock_version)
            VALUES ($1, $2, $3, $4, $5, 'CONFIRMED', 1)
            RETURNING id;
            """,
            seeds["ticket_id"],
            seeds["resident_id"],
            seeds["contractor_id"],
            datetime(2026, 9, 24, 15, 0, tzinfo=UTC),
            datetime(2026, 9, 24, 15, 30, tzinfo=UTC),
        )
        await pg_conn.execute(
            "UPDATE operations SET applicability = 'SUPERSEDED' WHERE id = $1;",
            op_superseded_id,
        )
        await pg_conn.execute(
            "UPDATE operations SET processing_phase = 'TERMINAL' WHERE id = $1;",
            op_terminal_id,
        )

    new_start = datetime(2026, 9, 24, 16, 0, tzinfo=UTC)
    new_end = datetime(2026, 9, 24, 16, 30, tzinfo=UTC)

    with pytest.raises(StaleIntentRevisionConflict) as exc_info:
        async with pg_conn.transaction():
            await commit_local_appointment(
                pg_conn,
                workflow_id=wf_id,
                operation_id=op_superseded_id,
                appointment_id=apt_id,
                expected_resource_version=1,
                new_start=new_start,
                new_end=new_end,
            )
    assert exc_info.value.status == 409

    with pytest.raises(RuntimeError, match="TERMINAL"):
        async with pg_conn.transaction():
            await commit_local_appointment(
                pg_conn,
                workflow_id=wf_id,
                operation_id=op_terminal_id,
                appointment_id=apt_id,
                expected_resource_version=1,
                new_start=new_start,
                new_end=new_end,
            )
