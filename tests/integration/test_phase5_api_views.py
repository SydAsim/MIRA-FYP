"""Real dual-PostgreSQL integration tests for Phase 5 API View endpoints.

Databases:
- Application DB (mira_db): localhost:15432
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import asyncpg
import pytest
from api_controller.commands import create_call
from api_controller.errors import ProblemDetailError
from api_controller.views import (
    acknowledge_handoff,
    create_note,
    get_call_summary,
    get_public_config,
    get_resident_detail,
    list_residents,
    reschedule_appointment_optimistic,
    resolve_handoff,
)

from database.seeds.fixtures import seed_deterministic_fixtures

APP_DB_URL = "postgresql://mira_user:mira_password@localhost:15432/mira_db"


@pytest.fixture
async def app_conn() -> asyncpg.Connection:
    conn = await asyncpg.connect(APP_DB_URL)
    await conn.execute(
        """
        TRUNCATE appointments, call_sessions, workflows, operations,
                 verification_receipts, evidence_items, claims, claim_permits,
                 handoffs, evaluation_runs, reconciliation_jobs, effect_ledger,
                 workflow_events, outbox, audio_segments, playback_events,
                 repair_obligations, resident_notes, utterances CASCADE;
        """
    )
    await seed_deterministic_fixtures(conn)
    yield conn
    await conn.close()


@pytest.mark.asyncio
async def test_get_public_config(app_conn: asyncpg.Connection) -> None:
    """Config returns PostgreSQL 16 and seeds without medical/allergy fields."""
    config = await get_public_config(app_conn)
    assert config["database"] == "PostgreSQL 16"
    assert config["experiment_mode"] is False
    assert config["default_timezone"] == "Asia/Karachi"
    assert config["seeds"]["default_resident_id"] is not None


@pytest.mark.asyncio
async def test_residents_and_notes_profile(app_conn: asyncpg.Connection) -> None:
    """Residents directory and profile contain zero medical/allergy fields."""
    residents = await list_residents(app_conn)
    assert len(residents) >= 1
    res_id = UUID(residents[0]["id"])

    # Create scoped note
    async with app_conn.transaction():
        note = await create_note(
            conn=app_conn,
            resident_id=res_id,
            category="access_instruction",
            provenance="CALL_EXTRACTED",
            content="Call buzzer 4B on arrival",
            utterance_span="buzzer is 4b",
        )
    assert note["category"] == "access_instruction"

    detail = await get_resident_detail(app_conn, res_id)
    assert "medical" not in detail
    assert "allergy" not in detail
    assert "access_instructions" in detail
    assert len(detail["notes"]) >= 1


@pytest.mark.asyncio
async def test_optimistic_appointment_reschedule_and_conflict(
    app_conn: asyncpg.Connection,
) -> None:
    """Rule 01.4: 409 Conflict rejection when expected_resource_version is stale."""
    seeds = await seed_deterministic_fixtures(app_conn)
    res_id = seeds["resident_id"]

    # Insert test appointment with lock_version = 1
    now = datetime.now(UTC)
    async with app_conn.transaction():
        ticket_id = await app_conn.fetchval(
            "SELECT id FROM maintenance_tickets WHERE resident_id = $1 LIMIT 1;",
            res_id,
        )
        contractor_id = UUID("00000000-0000-0000-0000-000000000099")
        appt_id = await app_conn.fetchval(
            """
            INSERT INTO appointments (
                ticket_id, resident_id, contractor_id, slot_start, slot_end, status, lock_version
            ) VALUES ($1, $2, $3, $4, $5, 'CONFIRMED', 1)
            RETURNING id;
            """,
            ticket_id,
            res_id,
            contractor_id,
            now + timedelta(days=1),
            now + timedelta(days=1, minutes=30),
        )

    # 1. Successful reschedule with expected_resource_version = 1
    new_start = now + timedelta(days=2)
    new_end = now + timedelta(days=2, minutes=30)
    async with app_conn.transaction():
        res = await reschedule_appointment_optimistic(
            conn=app_conn,
            appointment_id=appt_id,
            expected_resource_version=1,
            new_slot_start=new_start,
            new_slot_end=new_end,
        )
    assert res["lock_version"] == 2

    # 2. Conflicting reschedule with stale expected_resource_version = 1 -> must raise 409
    with pytest.raises(ProblemDetailError) as exc_info:
        async with app_conn.transaction():
            await reschedule_appointment_optimistic(
                conn=app_conn,
                appointment_id=appt_id,
                expected_resource_version=1,
                new_slot_start=new_start + timedelta(hours=1),
                new_slot_end=new_end + timedelta(hours=1),
            )
    assert exc_info.value.status == 409
    assert "resource version" in exc_info.value.title.lower()

    # 3. Create a second appointment with the same contractor and attempt to reschedule to an overlapping slot -> must catch ExclusionViolation and raise 409
    ticket_id = await app_conn.fetchval(
        "SELECT id FROM maintenance_tickets ORDER BY created_at ASC LIMIT 1;"
    )
    appt2_id = await app_conn.fetchval(
        """
        INSERT INTO appointments (resident_id, ticket_id, contractor_id, slot_start, slot_end, iana_timezone, status, lock_version)
        VALUES ($1, $2, $3, $4, $5, 'Asia/Karachi', 'CONFIRMED', 1)
        RETURNING id;
        """,
        seeds["resident_id"],
        ticket_id,
        contractor_id,
        new_start + timedelta(hours=5),
        new_end + timedelta(hours=5),
    )
    with pytest.raises(ProblemDetailError) as exc_conflict:
        async with app_conn.transaction():
            await reschedule_appointment_optimistic(
                conn=app_conn,
                appointment_id=appt2_id,
                expected_resource_version=1,
                new_slot_start=new_start,  # Conflicts with appt_id!
                new_slot_end=new_end,
            )
    assert exc_conflict.value.status == 409
    assert "conflict" in exc_conflict.value.title.lower()


@pytest.mark.asyncio
async def test_call_summary_and_handoff_lifecycle(
    app_conn: asyncpg.Connection,
) -> None:
    """S03: Call outcome summary and handoff escalation actions."""
    seeds = await seed_deterministic_fixtures(app_conn)
    async with app_conn.transaction():
        call_id, wf_id = await create_call(
            app_conn,
            seeds["actor_resident_id"],
            seeds["resident_id"],
            seeds["property_id"],
            "room-summary-test",
        )
        # Summary before outcome
        s1 = await get_call_summary(app_conn, call_id)
        assert s1["outcome_variant"] == "UNRESOLVED_RECOVERING"

        # Create handoff escalation
        handoff_id = await app_conn.fetchval(
            """
            INSERT INTO handoffs (workflow_id, call_session_id, reason, priority, status)
            VALUES ($1, $2, 'Contractor slot full', 'URGENT', 'PENDING')
            RETURNING id;
            """,
            wf_id,
            call_id,
        )

    # Summary after handoff
    s2 = await get_call_summary(app_conn, call_id)
    assert s2["outcome_variant"] == "HANDOFF_CREATED"

    # Acknowledge and resolve handoff
    async with app_conn.transaction():
        ack = await acknowledge_handoff(app_conn, handoff_id)
        assert ack["status"] == "ACKNOWLEDGED"

        res = await resolve_handoff(app_conn, handoff_id)
        assert res["status"] == "RESOLVED"
