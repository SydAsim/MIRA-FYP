"""Real dual-PostgreSQL integration tests for Phase 3: VerificationReceipts & ClaimPermits.

Databases:
- Application DB (mira_db): localhost:15432
- Simulator DB (simulator_db): localhost:5433
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import asyncpg
import httpx
import pytest
from api_controller.claims import (
    PermitDeniedError,
    consume_claim_permit_for_playback,
    issue_claim_permit,
)
from api_controller.commands import (
    accept_intent_revision,
    create_call,
    prepare_operation,
)
from domain.enums import ClaimType
from durable_worker.engine import DurableWorkerEngine
from durable_worker.leasing import lease_next_job
from provider_adapters.simulator_client import SimulatorHTTPAdapter
from provider_simulator.main import app as sim_app
from provider_simulator.main import faults
from provider_simulator.schema import init_simulator_db, reset_simulator_db
from speech_policy.templates import SpeechTemplateId

from database.seeds.fixtures import seed_deterministic_fixtures

APP_DB_URL = "postgresql://mira_user:mira_password@localhost:15432/mira_db"
SIM_DB_URL = "postgresql://simulator_user:simulator_password@localhost:5433/simulator_db"


@pytest.fixture
async def app_conn() -> asyncpg.Connection:
    conn = await asyncpg.connect(APP_DB_URL)
    await conn.execute(
        """
        TRUNCATE appointments, call_sessions, workflows, operations,
                 verification_receipts, evidence_items, claims, claim_permits,
                 handoffs, evaluation_runs, reconciliation_jobs, effect_ledger,
                 workflow_events, outbox CASCADE;
        """
    )
    await seed_deterministic_fixtures(conn)
    yield conn
    await conn.close()


@pytest.fixture
async def sim_conn() -> asyncpg.Connection:
    conn = await asyncpg.connect(SIM_DB_URL)
    await init_simulator_db(conn)
    await reset_simulator_db(conn)
    faults.reset()
    yield conn
    await conn.close()


@pytest.mark.asyncio
async def test_http_200_without_verification_receipt_cannot_issue_permit(
    app_conn: asyncpg.Connection,
) -> None:
    """Invariant 6: Raw tool HTTP 200 without a SATISFIED VerificationReceipt cannot issue a permit."""
    seeds = await seed_deterministic_fixtures(app_conn)
    async with app_conn.transaction():
        _, wf_id = await create_call(
            app_conn,
            seeds["actor_resident_id"],
            seeds["resident_id"],
            seeds["property_id"],
            "room-no-receipt",
        )
        await accept_intent_revision(
            app_conn,
            workflow_id=wf_id,
            expected_intent_revision=0,
            intent_type="BOOK_APPOINTMENT",
            parameters={"slot_start": "2026-09-24T15:00:00+05:00"},
            change_category="INITIAL",
        )
        op_id = await prepare_operation(
            app_conn,
            workflow_id=wf_id,
            intent_revision=1,
            idempotency_key=f"idemp-{uuid4()}",
            request_hash="hash-200-no-rec",
            operation_type="CREATE_APPOINTMENT",
        )
        # Simulate raw HTTP 200 without VerificationReceipt
        await app_conn.execute(
            """
            UPDATE operations
            SET processing_phase = 'RESPONSE_RECEIVED', effect_knowledge = 'PRESENT'
            WHERE id = $1;
            """,
            op_id,
        )

    # Attempting to issue a ClaimPermit without a valid receipt must fail
    with pytest.raises(PermitDeniedError, match="not found"):
        async with app_conn.transaction():
            await issue_claim_permit(
                app_conn,
                workflow_id=wf_id,
                receipt_id=uuid4(),
                claim_type=ClaimType.APPOINTMENT_CONFIRMATION,
                template_id=SpeechTemplateId.SATISFIED_V1,
                allowed_variables={
                    "service_type": "plumbing",
                    "local_time": "3:00 PM",
                    "local_date": "2026-09-24",
                    "iana_timezone": "Asia/Karachi",
                },
                current_resource_version=1,
            )


@pytest.mark.asyncio
async def test_revision_1_receipt_cannot_authorize_revision_2_and_accept_invalidates(
    app_conn: asyncpg.Connection,
) -> None:
    """Invariant 5 & 6: Revision 1 SATISFIED receipt cannot authorize Revision 2 speech."""
    seeds = await seed_deterministic_fixtures(app_conn)
    async with app_conn.transaction():
        _, wf_id = await create_call(
            app_conn,
            seeds["actor_resident_id"],
            seeds["resident_id"],
            seeds["property_id"],
            "room-rev-invalidation",
        )
        await accept_intent_revision(
            app_conn,
            workflow_id=wf_id,
            expected_intent_revision=0,
            intent_type="BOOK_APPOINTMENT",
            parameters={"slot_start": "2026-09-24T15:00:00+05:00"},
            change_category="INITIAL",
        )
        op_id = await prepare_operation(
            app_conn,
            workflow_id=wf_id,
            intent_revision=1,
            idempotency_key=f"idemp-{uuid4()}",
            request_hash="hash-rev1",
            operation_type="CREATE_APPOINTMENT",
        )
        now = datetime.now(UTC)
        rec_id: UUID = await app_conn.fetchval(
            """
            INSERT INTO verification_receipts (
                workflow_id, operation_id, intent_revision, result,
                observed_resource_version, evidence_source, valid_from, valid_until
            )
            VALUES ($1, $2, 1, 'SATISFIED', 1, 'PROVIDER_API', $3, $4)
            RETURNING id;
            """,
            wf_id,
            op_id,
            now,
            now + timedelta(seconds=300),
        )
        permit_id = await issue_claim_permit(
            app_conn,
            workflow_id=wf_id,
            receipt_id=rec_id,
            claim_type=ClaimType.APPOINTMENT_CONFIRMATION,
            template_id=SpeechTemplateId.SATISFIED_V1,
            allowed_variables={
                "service_type": "plumbing",
                "local_time": "3:00 PM",
                "local_date": "2026-09-24",
                "iana_timezone": "Asia/Karachi",
            },
            current_resource_version=1,
        )

    # Caller advances workflow to Revision 2 -> must atomically invalidate rev1 receipt & permit
    async with app_conn.transaction():
        await accept_intent_revision(
            app_conn,
            workflow_id=wf_id,
            expected_intent_revision=1,
            intent_type="RESCHEDULE_APPOINTMENT",
            parameters={"slot_start": "2026-09-24T16:00:00+05:00"},
            change_category="PARAMETER_CORRECTION",
        )

    rec_inv = await app_conn.fetchval(
        "SELECT invalidated_at FROM verification_receipts WHERE id = $1;",
        rec_id,
    )
    assert rec_inv is not None

    permit_state = await app_conn.fetchval(
        "SELECT state FROM claim_permits WHERE id = $1;",
        permit_id,
    )
    assert permit_state == "INVALIDATED"

    # Attempting to consume the invalidated revision 1 permit must fail
    with pytest.raises(PermitDeniedError, match="invalidated"):
        async with app_conn.transaction():
            await consume_claim_permit_for_playback(
                app_conn, permit_id=permit_id, current_resource_version=1
            )

    # Attempting to issue a new revision 2 permit using the revision 1 receipt must fail
    with pytest.raises(PermitDeniedError, match="invalidated"):
        async with app_conn.transaction():
            await issue_claim_permit(
                app_conn,
                workflow_id=wf_id,
                receipt_id=rec_id,
                claim_type=ClaimType.APPOINTMENT_CONFIRMATION,
                template_id=SpeechTemplateId.SATISFIED_V1,
                allowed_variables={
                    "service_type": "plumbing",
                    "local_time": "4:00 PM",
                    "local_date": "2026-09-24",
                    "iana_timezone": "Asia/Karachi",
                },
                current_resource_version=1,
            )


@pytest.mark.asyncio
async def test_single_use_claim_permit_blocks_second_playback(
    app_conn: asyncpg.Connection,
) -> None:
    """Invariant 6: Single-use ClaimPermit transitions AUTHORIZED -> CONSUMED and blocks reuse."""
    seeds = await seed_deterministic_fixtures(app_conn)
    async with app_conn.transaction():
        _, wf_id = await create_call(
            app_conn,
            seeds["actor_resident_id"],
            seeds["resident_id"],
            seeds["property_id"],
            "room-single-use",
        )
        await accept_intent_revision(
            app_conn,
            workflow_id=wf_id,
            expected_intent_revision=0,
            intent_type="BOOK_APPOINTMENT",
            parameters={"slot_start": "2026-09-24T15:00:00+05:00"},
            change_category="INITIAL",
        )
        op_id = await prepare_operation(
            app_conn,
            workflow_id=wf_id,
            intent_revision=1,
            idempotency_key=f"idemp-{uuid4()}",
            request_hash="hash-single",
            operation_type="CREATE_APPOINTMENT",
        )
        now = datetime.now(UTC)
        rec_id: UUID = await app_conn.fetchval(
            """
            INSERT INTO verification_receipts (
                workflow_id, operation_id, intent_revision, result,
                observed_resource_version, evidence_source, valid_from, valid_until
            )
            VALUES ($1, $2, 1, 'SATISFIED', 1, 'PROVIDER_API', $3, $4)
            RETURNING id;
            """,
            wf_id,
            op_id,
            now,
            now + timedelta(seconds=300),
        )
        permit_id = await issue_claim_permit(
            app_conn,
            workflow_id=wf_id,
            receipt_id=rec_id,
            claim_type=ClaimType.APPOINTMENT_CONFIRMATION,
            template_id=SpeechTemplateId.SATISFIED_V1,
            allowed_variables={
                "service_type": "plumbing",
                "local_time": "3:00 PM",
                "local_date": "2026-09-24",
                "iana_timezone": "Asia/Karachi",
            },
            current_resource_version=1,
        )

    # First consumption succeeds
    async with app_conn.transaction():
        rendered = await consume_claim_permit_for_playback(
            app_conn, permit_id=permit_id, current_resource_version=1
        )
    assert (
        rendered
        == "Your plumbing appointment is confirmed for 3:00 PM on 2026-09-24 in Asia/Karachi."
    )

    # Second consumption must fail (single-use)
    with pytest.raises(PermitDeniedError, match="already been consumed"):
        async with app_conn.transaction():
            await consume_claim_permit_for_playback(
                app_conn, permit_id=permit_id, current_resource_version=1
            )


@pytest.mark.asyncio
async def test_canonical_hidden_commit_trace_issues_rev2_permit_and_renders_4pm_template(
    app_conn: asyncpg.Connection,
    sim_conn: asyncpg.Connection,
) -> None:
    """Decisive trace: 3 PM hidden-commit -> 4 PM correction -> verified receipt -> rev 2 ClaimPermit."""
    transport = httpx.ASGITransport(app=sim_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        adapter = SimulatorHTTPAdapter(base_url="http://testserver", client=client)
        engine = DurableWorkerEngine(provider_adapter=adapter)

        seeds = await seed_deterministic_fixtures(app_conn)
        async with app_conn.transaction():
            _, wf_id = await create_call(
                app_conn,
                seeds["actor_resident_id"],
                seeds["resident_id"],
                seeds["property_id"],
                "room-phase3-trace",
            )
            await accept_intent_revision(
                app_conn,
                workflow_id=wf_id,
                expected_intent_revision=0,
                intent_type="BOOK_APPOINTMENT",
                parameters={
                    "slot_start": "2026-09-24T15:00:00+05:00",
                    "slot_end": "2026-09-24T15:30:00+05:00",
                    "contractor_id": str(seeds["contractor_id"]),
                },
                change_category="INITIAL",
            )
            op_a_id = await prepare_operation(
                app_conn,
                workflow_id=wf_id,
                intent_revision=1,
                idempotency_key=f"idemp-3pm-{uuid4()}",
                request_hash="hash-3pm",
                operation_type="CREATE_APPOINTMENT",
            )
            await app_conn.execute(
                """
                INSERT INTO reconciliation_jobs (job_type, workflow_id, operation_id, status)
                VALUES ('DISPATCH_OPERATION', $1, $2, 'PENDING');
                """,
                wf_id,
                op_a_id,
            )

        # Drop response at P3 after simulator commits 3 PM
        faults.set_fault("P3", "DROP_RESPONSE")
        job1 = await lease_next_job(app_conn, lease_owner="worker-1")
        assert job1 is not None
        await engine.execute_job(app_conn, job1)

        # Caller corrects to 4 PM -> Revision 2
        async with app_conn.transaction():
            await accept_intent_revision(
                app_conn,
                workflow_id=wf_id,
                expected_intent_revision=1,
                intent_type="RESCHEDULE_APPOINTMENT",
                parameters={
                    "slot_start": "2026-09-24T16:00:00+05:00",
                    "slot_end": "2026-09-24T16:30:00+05:00",
                    "contractor_id": str(seeds["contractor_id"]),
                },
                change_category="PARAMETER_CORRECTION",
            )

        faults.clear_fault("P3")

        # Drain worker queue: RECONCILE_OPERATION -> DISPATCH_OPERATION (rev2) -> VERIFY_OPERATION -> AUTHORIZE_CLAIM
        executed_types: list[str] = []
        while True:
            job = await lease_next_job(app_conn, lease_owner="worker-1")
            if job is None:
                break
            executed_types.append(job["job_type"])
            await engine.execute_job(app_conn, job)

        assert executed_types == [
            "RECONCILE_OPERATION",
            "DISPATCH_OPERATION",
            "VERIFY_OPERATION",
            "AUTHORIZE_CLAIM",
        ]

        # Verify VerificationReceipt(SATISFIED) & EvidenceItem exist for revision 2
        rec_row = await app_conn.fetchrow(
            "SELECT id, result, intent_revision, observed_resource_version FROM verification_receipts WHERE workflow_id = $1;",
            wf_id,
        )
        assert rec_row is not None
        assert rec_row["result"] == "SATISFIED"
        assert rec_row["intent_revision"] == 2

        ev_count = await app_conn.fetchval(
            "SELECT COUNT(*) FROM evidence_items WHERE receipt_id = $1;",
            rec_row["id"],
        )
        assert ev_count == 1

        # Verify ClaimPermit issued for revision 2 and consumes into deterministic 4 PM template
        permit_id = await app_conn.fetchval(
            "SELECT id FROM claim_permits WHERE workflow_id = $1 AND intent_revision = 2;",
            wf_id,
        )
        assert permit_id is not None

        async with app_conn.transaction():
            spoken_text = await consume_claim_permit_for_playback(
                app_conn,
                permit_id=permit_id,
                current_resource_version=rec_row["observed_resource_version"],
            )

        assert (
            spoken_text
            == "The earlier 3:00 PM booking was cancelled and the 4:00 PM appointment is confirmed."
        )


@pytest.mark.asyncio
async def test_retried_authorize_claim_job_does_not_issue_duplicate_permit(
    app_conn: asyncpg.Connection,
) -> None:
    """H-01: Retrying AUTHORIZE_CLAIM after lease expiry must not issue a second ClaimPermit."""
    transport = httpx.ASGITransport(app=sim_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        adapter = SimulatorHTTPAdapter(base_url="http://testserver", client=client)
        engine = DurableWorkerEngine(provider_adapter=adapter)

        seeds = await seed_deterministic_fixtures(app_conn)
        async with app_conn.transaction():
            _, wf_id = await create_call(
                app_conn,
                seeds["actor_resident_id"],
                seeds["resident_id"],
                seeds["property_id"],
                "room-h01-idemp",
            )
            await accept_intent_revision(
                app_conn,
                workflow_id=wf_id,
                expected_intent_revision=0,
                intent_type="BOOK_APPOINTMENT",
                parameters={"slot_start": "2026-09-24T15:00:00+05:00"},
                change_category="INITIAL",
            )
            op_id = await prepare_operation(
                app_conn,
                workflow_id=wf_id,
                intent_revision=1,
                idempotency_key=f"idemp-{uuid4()}",
                request_hash="hash-h01",
                operation_type="CREATE_APPOINTMENT",
            )
            now = datetime.now(UTC)
            await app_conn.execute(
                """
                INSERT INTO verification_receipts (
                    workflow_id, operation_id, intent_revision, result,
                    observed_resource_version, evidence_source, valid_from, valid_until
                )
                VALUES ($1, $2, 1, 'SATISFIED', 1, 'PROVIDER_API', $3, $4);
                """,
                wf_id,
                op_id,
                now,
                now + timedelta(seconds=300),
            )

        # Enqueue two AUTHORIZE_CLAIM jobs simulating a crash-retry after commit
        for _ in range(2):
            await app_conn.execute(
                """
                INSERT INTO reconciliation_jobs (job_type, workflow_id, operation_id, status)
                VALUES ('AUTHORIZE_CLAIM', $1, $2, 'PENDING');
                """,
                wf_id,
                op_id,
            )

        for worker_name in ("worker-1", "worker-2"):
            job = await lease_next_job(app_conn, lease_owner=worker_name)
            assert job is not None
            await engine.execute_job(app_conn, job)

        permit_count = await app_conn.fetchval(
            "SELECT COUNT(*) FROM claim_permits WHERE workflow_id = $1;",
            wf_id,
        )
        assert permit_count == 1


@pytest.mark.asyncio
async def test_bumped_resource_version_blocks_authorize_claim_and_playback(
    app_conn: asyncpg.Connection,
) -> None:
    """H-02 & L-01: A bumped resource lock_version invalidates stale receipt permit issuance."""
    transport = httpx.ASGITransport(app=sim_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        adapter = SimulatorHTTPAdapter(base_url="http://testserver", client=client)
        engine = DurableWorkerEngine(provider_adapter=adapter)

        seeds = await seed_deterministic_fixtures(app_conn)
        async with app_conn.transaction():
            _, wf_id = await create_call(
                app_conn,
                seeds["actor_resident_id"],
                seeds["resident_id"],
                seeds["property_id"],
                "room-h02-version",
            )
            await accept_intent_revision(
                app_conn,
                workflow_id=wf_id,
                expected_intent_revision=0,
                intent_type="BOOK_APPOINTMENT",
                parameters={"slot_start": "2026-09-24T15:00:00+05:00"},
                change_category="INITIAL",
            )
            op_id = await prepare_operation(
                app_conn,
                workflow_id=wf_id,
                intent_revision=1,
                idempotency_key=f"idemp-{uuid4()}",
                request_hash="hash-h02",
                operation_type="CREATE_APPOINTMENT",
            )
            # Create appointment at lock_version = 2 while receipt observed version 1
            await app_conn.execute(
                """
                INSERT INTO appointments (ticket_id, resident_id, contractor_id, slot_start, slot_end, status, lock_version)
                VALUES ($1, $2, $3, $4, $5, 'CONFIRMED', 2);
                """,
                seeds["ticket_id"],
                seeds["resident_id"],
                seeds["contractor_id"],
                datetime(2026, 9, 24, 15, 0, tzinfo=UTC),
                datetime(2026, 9, 24, 15, 30, tzinfo=UTC),
            )
            now = datetime.now(UTC)
            await app_conn.execute(
                """
                INSERT INTO verification_receipts (
                    workflow_id, operation_id, intent_revision, result,
                    observed_resource_version, evidence_source, valid_from, valid_until
                )
                VALUES ($1, $2, 1, 'SATISFIED', 1, 'PROVIDER_API', $3, $4);
                """,
                wf_id,
                op_id,
                now,
                now + timedelta(seconds=300),
            )

        await app_conn.execute(
            """
            INSERT INTO reconciliation_jobs (job_type, workflow_id, operation_id, status)
            VALUES ('AUTHORIZE_CLAIM', $1, $2, 'PENDING');
            """,
            wf_id,
            op_id,
        )

        job = await lease_next_job(app_conn, lease_owner="worker-h02")
        assert job is not None
        await engine.execute_job(app_conn, job)

        # Permit issuance must be denied because observed_resource_version (1) != lock_version (2)
        permit_count = await app_conn.fetchval(
            "SELECT COUNT(*) FROM claim_permits WHERE workflow_id = $1;",
            wf_id,
        )
        assert permit_count == 0
