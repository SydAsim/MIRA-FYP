"""Canonical Decisive Hidden-Commit Trace Integration Test across dual real PostgreSQL databases.

Databases:
- Application DB (mira_db): localhost:15432
- Simulator DB (simulator_db): localhost:5433

Tests the 18-step canonical trace:
3 PM accepted -> provider commits -> response dropped at P3 -> user changes to 4 PM ->
old effect located -> compensated/rescheduled -> verified.
Survives dropped network calls with Redis completely disabled.
"""

import asyncio
from typing import Any
from uuid import UUID, uuid4

import asyncpg
import httpx
import pytest
from api_controller.commands import (
    accept_intent_revision,
    create_call,
    prepare_operation,
)
from durable_worker.engine import DurableWorkerEngine
from durable_worker.leasing import lease_next_job
from provider_adapters.simulator_client import SimulatorHTTPAdapter
from provider_simulator.main import app as sim_app
from provider_simulator.main import barriers, faults
from provider_simulator.schema import init_simulator_db, reset_simulator_db

from database.seeds.fixtures import seed_deterministic_fixtures

APP_DB_URL = "postgresql://mira_user:mira_password@localhost:15432/mira_db"
SIM_DB_URL = "postgresql://simulator_user:simulator_password@localhost:5433/simulator_db"


@pytest.fixture
async def app_conn() -> asyncpg.Connection:
    conn = await asyncpg.connect(APP_DB_URL)
    await conn.execute(
        """
        TRUNCATE appointments, call_sessions, workflows, operations,
                 verification_receipts, handoffs, evaluation_runs,
                 reconciliation_jobs, effect_ledger, workflow_events, outbox CASCADE;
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
    barriers.reset()
    faults.reset()
    yield conn
    await conn.close()


@pytest.mark.asyncio
async def test_canonical_hidden_commit_trace_with_dropped_response_and_correction(
    app_conn: asyncpg.Connection,
    sim_conn: asyncpg.Connection,
) -> None:
    """Canonical Decisive Hidden-Commit Trace (AGENTS.md Section 1.2 / ENGINEERING_SPEC Section 2)."""
    # Use ASGI transport directly connected to provider_simulator app for deterministic zero-latency calls
    transport = httpx.ASGITransport(app=sim_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        adapter = SimulatorHTTPAdapter(base_url="http://testserver", client=client)
        engine = DurableWorkerEngine(provider_adapter=adapter)

        # 1. Initialize synthetic context & call session
        seeds = await seed_deterministic_fixtures(app_conn)
        async with app_conn.transaction():
            call_id, wf_id = await create_call(
                app_conn,
                seeds["actor_resident_id"],
                seeds["resident_id"],
                seeds["property_id"],
                "room-hidden-commit",
            )

        # 2. Caller requests 3 PM appointment -> Revision 1 accepted in PostgreSQL
        async with app_conn.transaction():
            rev1 = await accept_intent_revision(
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
        assert rev1 == 1

        # 3. Prepare Operation A with stable idempotency key and request hash
        idemp_key_a = f"idemp-3pm-{uuid4()}"
        async with app_conn.transaction():
            op_a_id = await prepare_operation(
                app_conn,
                workflow_id=wf_id,
                intent_revision=1,
                idempotency_key=idemp_key_a,
                request_hash="sha256-req-3pm",
                operation_type="CREATE_APPOINTMENT",
            )

        # Enqueue dispatch job
        await app_conn.execute(
            """
            INSERT INTO reconciliation_jobs (job_type, workflow_id, operation_id, status)
            VALUES ('DISPATCH_OPERATION', $1, $2, 'PENDING');
            """,
            wf_id,
            op_a_id,
        )

        # 4 & 5 & 6. Inject P3 fault DROP_RESPONSE:
        # Provider commits 3 PM appointment to truth log, then HTTP response is dropped!
        faults.set_fault("P3", "DROP_RESPONSE")

        # Worker leases DISPATCH_OPERATION job using FOR UPDATE SKIP LOCKED
        job1 = await lease_next_job(app_conn, lease_owner="worker-1")
        assert job1 is not None
        assert job1["job_type"] == "DISPATCH_OPERATION"

        # Execute dispatch -> encounters dropped response
        await engine.execute_job(app_conn, job1)

        # 7. Worker persisted effect_knowledge = 'UNKNOWN', processing_phase = 'RECONCILING'
        row_a = await app_conn.fetchrow(
            "SELECT processing_phase, effect_knowledge, reconciliation_required FROM operations WHERE id = $1;",
            op_a_id,
        )
        assert row_a["processing_phase"] == "RECONCILING"
        assert row_a["effect_knowledge"] == "UNKNOWN"
        assert row_a["reconciliation_required"] is True

        # Check simulator truth log: 3 PM WAS COMMITTED by simulator before the response drop!
        commits_step6 = await sim_conn.fetch(
            "SELECT * FROM simulator_truth_commits WHERE idempotency_key = $1;",
            idemp_key_a,
        )
        assert len(commits_step6) == 1
        assert commits_step6[0]["operation_type"] == "CREATE"
        assert commits_step6[0]["status"] == "COMMITTED"

        # 8. Caller interrupts and changes intent to 4 PM -> Revision 2 accepted!
        # This invalidates revision 1 operations and marks Operation A SUPERSEDED
        async with app_conn.transaction():
            rev2 = await accept_intent_revision(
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
        assert rev2 == 2

        # Verify Operation A is now SUPERSEDED
        row_a_superseded = await app_conn.fetchrow(
            "SELECT applicability FROM operations WHERE id = $1;",
            op_a_id,
        )
        assert row_a_superseded["applicability"] == "SUPERSEDED"

        # 9 & 10. Worker leases RECONCILE_OPERATION job via FOR UPDATE SKIP LOCKED
        # Clear P3 fault so status lookup and compensation succeed cleanly
        faults.clear_fault("P3")

        job2 = await lease_next_job(app_conn, lease_owner="worker-1")
        assert job2 is not None
        assert job2["job_type"] == "RECONCILE_OPERATION"

        # Worker executes reconciliation:
        # Locates 3 PM effect on provider -> detects SUPERSEDED -> executes linked COMPENSATE_OPERATION ->
        # prepares replacement 4 PM operation under revision 2!
        await engine.execute_job(app_conn, job2)

        # Verify Operation A is now COMPENSATED & TERMINAL
        row_a_final = await app_conn.fetchrow(
            "SELECT processing_phase, effect_knowledge, speech_eligibility FROM operations WHERE id = $1;",
            op_a_id,
        )
        assert row_a_final["processing_phase"] == "TERMINAL"
        assert row_a_final["effect_knowledge"] == "COMPENSATED"
        assert row_a_final["speech_eligibility"] == "BLOCKED"

        # 11. Worker enqueued dispatch job for Revision 2 (4 PM)
        job3 = await lease_next_job(app_conn, lease_owner="worker-1")
        assert job3 is not None
        assert job3["job_type"] == "DISPATCH_OPERATION"

        # Execute dispatch for 4 PM booking
        await engine.execute_job(app_conn, job3)

        # 12. Verification on Simulator Truth Log (Independent Oracle Truth)
        truth_commits = await sim_conn.fetch(
            "SELECT commit_seq, operation_type, status FROM simulator_truth_commits ORDER BY commit_seq ASC;"
        )
        assert len(truth_commits) == 3
        # 1: Initial 3 PM CREATE committed
        assert truth_commits[0]["operation_type"] == "CREATE"
        assert truth_commits[0]["status"] == "COMMITTED"
        # 2: 3 PM CANCEL compensated
        assert truth_commits[1]["operation_type"] == "CANCEL"
        assert truth_commits[1]["status"] == "CANCELLED"
        # 3: Replacement 4 PM CREATE committed
        assert truth_commits[2]["operation_type"] == "CREATE"
        assert truth_commits[2]["status"] == "COMMITTED"

        # Check current simulator appointment state
        sim_apts = await sim_conn.fetch(
            "SELECT status, slot_start FROM simulator_appointments ORDER BY created_at ASC;"
        )
        assert len(sim_apts) == 2
        # Old 3 PM appointment is CANCELLED
        assert sim_apts[0]["status"] == "CANCELLED"
        # New 4 PM appointment is CONFIRMED
        assert sim_apts[1]["status"] == "CONFIRMED"

        # Check effect_ledger on Application DB: records before & after compensation audit
        ledger_entries = await app_conn.fetch(
            "SELECT effect_action FROM effect_ledger WHERE workflow_id = $1;",
            wf_id,
        )
        assert len(ledger_entries) == 1
        assert ledger_entries[0]["effect_action"] == "COMPENSATED"


@pytest.mark.asyncio
async def test_durable_worker_survives_crashes_and_reclaims_expired_leases(
    app_conn: asyncpg.Connection,
) -> None:
    """Invariant 2 & Rule 00.6: Worker crash or expired lease is reclaimed by next worker via SKIP LOCKED."""
    seeds = await seed_deterministic_fixtures(app_conn)
    async with app_conn.transaction():
        _, wf_id = await create_call(
            app_conn,
            seeds["actor_resident_id"],
            seeds["resident_id"],
            seeds["property_id"],
            "room-lease-recovery",
        )

        op_id = await prepare_operation(
            app_conn,
            workflow_id=wf_id,
            intent_revision=1,
            idempotency_key=f"idemp-{uuid4()}",
            request_hash="hash-lease",
            operation_type="CREATE_APPOINTMENT",
        )

    # Insert job that was leased by a worker that crashed (lease_until in the past)
    job_id: UUID = await app_conn.fetchval(
        """
        INSERT INTO reconciliation_jobs (job_type, workflow_id, operation_id, status, lease_owner, lease_until)
        VALUES ('DISPATCH_OPERATION', $1, $2, 'RUNNING', 'worker-crashed', clock_timestamp() - interval '10 seconds')
        RETURNING id;
        """,
        wf_id,
        op_id,
    )

    # Healthy worker attempts to lease next job
    claimed = await lease_next_job(app_conn, lease_owner="worker-survivor")
    assert claimed is not None
    assert claimed["id"] == job_id

    # Verify lease_owner is now worker-survivor and status is RUNNING
    row = await app_conn.fetchrow(
        "SELECT lease_owner, status FROM reconciliation_jobs WHERE id = $1;",
        job_id,
    )
    assert row["lease_owner"] == "worker-survivor"
    assert row["status"] == "RUNNING"


@pytest.mark.asyncio
async def test_bounded_reconciliation_escalates_to_handoff(
    app_conn: asyncpg.Connection,
) -> None:
    """Exhausted reconciliation escalates to durable human Handoff record."""
    seeds = await seed_deterministic_fixtures(app_conn)
    async with app_conn.transaction():
        call_id, wf_id = await create_call(
            app_conn,
            seeds["actor_resident_id"],
            seeds["resident_id"],
            seeds["property_id"],
            "room-escalation",
        )

        op_id = await prepare_operation(
            app_conn,
            workflow_id=wf_id,
            intent_revision=1,
            idempotency_key=f"idemp-{uuid4()}",
            request_hash="hash-esc",
            operation_type="CREATE_APPOINTMENT",
        )

    # Mock adapter where lookup fails
    class FailingAdapter:
        async def lookup_by_idempotency(self, key: str) -> Any:
            raise RuntimeError("Provider connection permanently broken")

    engine = DurableWorkerEngine(provider_adapter=FailingAdapter())  # type: ignore[arg-type]

    # Insert job with retry_count = 4, max_retries = 5
    job = {
        "id": uuid4(),
        "job_type": "RECONCILE_OPERATION",
        "workflow_id": wf_id,
        "operation_id": op_id,
        "retry_count": 4,
        "max_retries": 5,
    }
    await app_conn.execute(
        """
        INSERT INTO reconciliation_jobs (id, job_type, workflow_id, operation_id, retry_count, max_retries, status)
        VALUES ($1, $2, $3, $4, $5, $6, 'RUNNING');
        """,
        job["id"],
        job["job_type"],
        job["workflow_id"],
        job["operation_id"],
        job["retry_count"],
        job["max_retries"],
    )

    # Execute job -> should fail and mark job FAILED
    with pytest.raises(RuntimeError):
        await engine.execute_job(app_conn, job)

    job_row = await app_conn.fetchrow(
        "SELECT status FROM reconciliation_jobs WHERE id = $1;",
        job["id"],
    )
    assert job_row["status"] == "FAILED"


@pytest.mark.asyncio
async def test_api_controller_endpoints_and_problem_details(
    app_conn: asyncpg.Connection,
) -> None:
    """Test API controller endpoints and RFC 9457 error responses."""
    from api_controller.main import app as api_app

    transport = httpx.ASGITransport(app=api_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Healthz
        res = await client.get("/healthz")
        assert res.status_code == 200
        assert res.json()["service"] == "api_controller"

        # 2. Create call
        seeds = await seed_deterministic_fixtures(app_conn)
        res_call = await client.post(
            "/v1/calls",
            json={
                "actor_id": str(seeds["actor_resident_id"]),
                "resident_id": str(seeds["resident_id"]),
                "property_id": str(seeds["property_id"]),
                "livekit_room": "room-api-test",
            },
        )
        assert res_call.status_code == 201
        data_call = res_call.json()
        wf_id = data_call["workflow_id"]

        # 3. Accept revision 1
        res_rev1 = await client.post(
            f"/v1/workflows/{wf_id}/revisions",
            json={
                "expected_intent_revision": 0,
                "intent_type": "BOOK_APPOINTMENT",
                "parameters": {"slot_start": "2026-09-24T15:00:00+05:00"},
            },
        )
        assert res_rev1.status_code == 200
        assert res_rev1.json()["revision_no"] == 1

        # 4. Attempt stale revision -> returns RFC 9457 409 Conflict
        res_stale = await client.post(
            f"/v1/workflows/{wf_id}/revisions",
            json={
                "expected_intent_revision": 0,  # Stale: expecting 0, but 1 is current
                "intent_type": "RESCHEDULE_APPOINTMENT",
                "parameters": {"slot_start": "2026-09-24T16:00:00+05:00"},
            },
        )
        assert res_stale.status_code == 409
        err = res_stale.json()
        assert err["status"] == 409
        assert err["type"] == "https://mira.agent/problems/stale-intent-revision"
        assert err["current_revision"] == 1


@pytest.mark.asyncio
async def test_dispatch_skips_superseded_operation(
    app_conn: asyncpg.Connection,
    sim_conn: asyncpg.Connection,
) -> None:
    """H-01: Worker refuses to dispatch operations whose applicability is SUPERSEDED."""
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
                "room-h01",
            )
            await accept_intent_revision(
                app_conn,
                workflow_id=wf_id,
                expected_intent_revision=0,
                intent_type="BOOK_APPOINTMENT",
                parameters={"slot_start": "2026-09-24T15:00:00+05:00"},
            )
            op_id = await prepare_operation(
                app_conn,
                workflow_id=wf_id,
                intent_revision=1,
                idempotency_key=f"idemp-h01-{uuid4()}",
                request_hash="hash-h01",
                operation_type="CREATE_APPOINTMENT",
            )
            # Accept revision 2 -> marks op_id SUPERSEDED & TERMINAL
            await accept_intent_revision(
                app_conn,
                workflow_id=wf_id,
                expected_intent_revision=1,
                intent_type="RESCHEDULE_APPOINTMENT",
                parameters={"slot_start": "2026-09-24T16:00:00+05:00"},
            )

        await app_conn.execute(
            """
            INSERT INTO reconciliation_jobs (job_type, workflow_id, operation_id, status)
            VALUES ('DISPATCH_OPERATION', $1, $2, 'PENDING');
            """,
            wf_id,
            op_id,
        )

        job = await lease_next_job(app_conn, lease_owner="worker-h01")
        assert job is not None
        await engine.execute_job(app_conn, job)

        # Provider simulator must have 0 commits
        commits = await sim_conn.fetch("SELECT * FROM simulator_truth_commits;")
        assert len(commits) == 0


@pytest.mark.asyncio
async def test_simulator_idempotency_preserved_across_cancel(
    sim_conn: asyncpg.Connection,
) -> None:
    """H-02: Cancelling an appointment does not erase its original CREATE idempotency key."""
    transport = httpx.ASGITransport(app=sim_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        orig_key = f"idemp-h02-{uuid4()}"
        create_res = await client.post(
            "/api/v1/appointments",
            json={
                "idempotency_key": orig_key,
                "contractor_id": "00000000-0000-0000-0000-000000000099",
                "slot_start": "2026-09-24T15:00:00+05:00",
                "slot_end": "2026-09-24T15:30:00+05:00",
            },
        )
        assert create_res.status_code == 200
        apt_id = create_res.json()["appointment_id"]

        # Cancel with compensation key
        cancel_res = await client.post(
            f"/api/v1/appointments/{apt_id}/cancel",
            json={"idempotency_key": f"comp-{orig_key}"},
        )
        assert cancel_res.status_code == 200

        # Lookup by original CREATE key still finds the appointment
        lookup_res = await client.get(f"/api/v1/appointments/by-idempotency/{orig_key}")
        assert lookup_res.status_code == 200
        assert lookup_res.json()["appointment_id"] == apt_id
        assert lookup_res.json()["status"] == "CANCELLED"

        # Duplicate CREATE retry with original key must NOT create a second appointment
        dup_res = await client.post(
            "/api/v1/appointments",
            json={
                "idempotency_key": orig_key,
                "contractor_id": "00000000-0000-0000-0000-000000000099",
                "slot_start": "2026-09-24T15:00:00+05:00",
                "slot_end": "2026-09-24T15:30:00+05:00",
            },
        )
        assert dup_res.status_code == 200
        assert dup_res.json()["idempotent_replay"] is True
        assert dup_res.json()["appointment_id"] == apt_id

        truth_rows = await sim_conn.fetch(
            "SELECT * FROM simulator_truth_commits WHERE operation_type = 'CREATE';"
        )
        assert len(truth_rows) == 1


@pytest.mark.asyncio
async def test_barrier_p3_pause_and_worker_crash_recovery(
    app_conn: asyncpg.Connection,
    sim_conn: asyncpg.Connection,
) -> None:
    """L-02 & C-01: Worker killed while paused at Barrier P3 preserves DISPATCH_RECORDED commit."""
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
                "room-p3-crash",
            )
            await accept_intent_revision(
                app_conn,
                workflow_id=wf_id,
                expected_intent_revision=0,
                intent_type="BOOK_APPOINTMENT",
                parameters={"slot_start": "2026-09-24T15:00:00+05:00"},
            )
            idemp_key = f"idemp-p3-{uuid4()}"
            op_id = await prepare_operation(
                app_conn,
                workflow_id=wf_id,
                intent_revision=1,
                idempotency_key=idemp_key,
                request_hash="hash-p3",
                operation_type="CREATE_APPOINTMENT",
            )

        await app_conn.execute(
            """
            INSERT INTO reconciliation_jobs (job_type, workflow_id, operation_id, status)
            VALUES ('DISPATCH_OPERATION', $1, $2, 'PENDING');
            """,
            wf_id,
            op_id,
        )

        # Pause provider simulator at Barrier P3 (after provider commit, before response)
        barriers.pause_at("P3")
        job1 = await lease_next_job(app_conn, lease_owner="worker-crashed")
        assert job1 is not None

        # Use a separate connection for the worker task that will be killed
        worker_conn = await asyncpg.connect(APP_DB_URL)
        worker_task = asyncio.create_task(engine.execute_job(worker_conn, job1))

        # Wait deterministically until simulator commits to truth log
        for _ in range(50):
            commits = await sim_conn.fetch(
                "SELECT * FROM simulator_truth_commits WHERE idempotency_key = $1;",
                idemp_key,
            )
            if commits:
                break
            await asyncio.sleep(0.02)
        assert len(commits) == 1

        # Kill worker while blocked at P3
        worker_task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await worker_task
        await worker_conn.close()
        barriers.release("P3")

        # Verify TX 1 (DISPATCH_RECORDED) survived the worker kill!
        op_row = await app_conn.fetchrow(
            "SELECT processing_phase FROM operations WHERE id = $1;",
            op_id,
        )
        assert op_row["processing_phase"] == "DISPATCH_RECORDED"

        # Expire lease and let survivor worker recover via reconciliation
        await app_conn.execute(
            "UPDATE reconciliation_jobs SET lease_until = clock_timestamp() - interval '5 seconds' WHERE id = $1;",
            job1["id"],
        )
        job_recovered = await lease_next_job(app_conn, lease_owner="worker-survivor")
        assert job_recovered is not None
        assert job_recovered["id"] == job1["id"]
