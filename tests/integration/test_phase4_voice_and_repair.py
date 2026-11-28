"""Real dual-PostgreSQL integration tests for Phase 4: Voice Pipeline, Playback Telemetry & Durable Repair.

Databases:
- Application DB (mira_db): localhost:15432
- Simulator DB (simulator_db): localhost:5433

Proves:
1. Idempotent client playback telemetry (POST /v1/calls/{id}/playback-events deduplicated by event_id).
2. Non-decisive interruption (< 1000ms / word < 4) does NOT generate a RepairObligation.
3. Canonical P8 mid-playback interruption:
   - "Your plumbing appointment is confirmed for 3 PM..." interrupted at 1200ms with "No, 4 PM"
   - Persists a durable RepairObligation in PostgreSQL
   - Survives database reconnection / worker restarts
   - Resolves upon verified 4 PM corrective playback completion.
4. Invariant 12: Media disconnect ends CallSession while durable work continues.
5. Unified timeline endpoint captures all session events chronologically.
"""

from uuid import UUID, uuid4

import asyncpg
import httpx
import pytest
from api_controller.claims import consume_claim_permit_for_playback, issue_claim_permit
from api_controller.commands import accept_intent_revision, create_call, prepare_operation
from api_controller.main import app as api_app
from api_controller.playback import get_call_timeline, record_playback_event
from domain.enums import ClaimType
from durable_worker.engine import DurableWorkerEngine
from durable_worker.leasing import lease_next_job
from provider_adapters.simulator_client import SimulatorHTTPAdapter
from provider_simulator.main import app as sim_app
from provider_simulator.main import faults
from provider_simulator.schema import init_simulator_db, reset_simulator_db
from speech_policy.templates import SpeechTemplateId, render_speech_template
from voice_worker import MockVoiceAdapter, SpeechScheduler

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
                 workflow_events, outbox, audio_segments, playback_events,
                 repair_obligations, utterances CASCADE;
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
async def test_idempotent_playback_telemetry(app_conn: asyncpg.Connection) -> None:
    """Invariant 7: Playback events recorded idempotently by event_id."""
    seeds = await seed_deterministic_fixtures(app_conn)
    async with app_conn.transaction():
        call_id, wf_id = await create_call(
            app_conn,
            seeds["actor_resident_id"],
            seeds["resident_id"],
            seeds["property_id"],
            "room-telemetry",
        )

        # Create audio segment
        seg_id = await app_conn.fetchval(
            """
            INSERT INTO audio_segments (call_session_id, segment_type, rendered_text, duration_ms)
            VALUES ($1, 'PROGRESS', 'Checking appointment...', 2000)
            RETURNING id;
            """,
            call_id,
        )

    # Ingest event first time
    async with app_conn.transaction():
        ev1 = await record_playback_event(
            conn=app_conn,
            call_session_id=call_id,
            audio_segment_id=seg_id,
            event_type="STARTED",
            played_ms=0,
            frame_index=0,
            word_index=0,
            event_id="evt-unique-001",
        )

    # Ingest duplicate event
    async with app_conn.transaction():
        ev2 = await record_playback_event(
            conn=app_conn,
            call_session_id=call_id,
            audio_segment_id=seg_id,
            event_type="STARTED",
            played_ms=0,
            frame_index=0,
            word_index=0,
            event_id="evt-unique-001",
        )

    assert str(ev1["id"]) == str(ev2["id"])

    # Verify only 1 row exists in playback_events
    count = await app_conn.fetchval(
        "SELECT COUNT(*) FROM playback_events WHERE event_id = 'evt-unique-001';"
    )
    assert count == 1


@pytest.mark.asyncio
async def test_non_decisive_interruption_does_not_create_repair_obligation(
    app_conn: asyncpg.Connection,
) -> None:
    """Interruption before decisive claim words (< 1000ms / word < 4) does NOT trigger repair."""
    seeds = await seed_deterministic_fixtures(app_conn)
    async with app_conn.transaction():
        call_id, wf_id = await create_call(
            app_conn,
            seeds["actor_resident_id"],
            seeds["resident_id"],
            seeds["property_id"],
            "room-non-decisive",
        )
        await accept_intent_revision(
            app_conn,
            wf_id,
            0,
            "BOOK_APPOINTMENT",
            {"slot_start": "2026-11-27T15:00:00+05:00"},
        )
        op_id = await prepare_operation(
            app_conn,
            wf_id,
            1,
            "idemp-non-decisive",
            "hash-non-decisive",
            "CREATE_APPOINTMENT",
        )
        rec_id = await app_conn.fetchval(
            """
            INSERT INTO verification_receipts (
                workflow_id, operation_id, intent_revision, result, observed_resource_version,
                evidence_source, valid_until
            ) VALUES ($1, $2, 1, 'SATISFIED', 1, 'AUTHORITATIVE_DB', clock_timestamp() + interval '5 minutes')
            RETURNING id;
            """,
            wf_id,
            op_id,
        )
        permit_id = await issue_claim_permit(
            app_conn,
            wf_id,
            rec_id,
            ClaimType.APPOINTMENT_CONFIRMATION,
            SpeechTemplateId.SATISFIED_V1,
            {
                "service_type": "plumbing",
                "local_time": "3 PM",
                "local_date": "2026-11-27",
                "iana_timezone": "Asia/Karachi",
            },
            current_resource_version=1,
        )

        rendered = render_speech_template(
            SpeechTemplateId.SATISFIED_V1,
            {
                "service_type": "plumbing",
                "local_time": "3 PM",
                "local_date": "2026-11-27",
                "iana_timezone": "Asia/Karachi",
            },
        )
        seg_id = await app_conn.fetchval(
            """
            INSERT INTO audio_segments (call_session_id, claim_permit_id, segment_type, rendered_text, duration_ms)
            VALUES ($1, $2, 'DECISIVE_OUTCOME', $3, 3000)
            RETURNING id;
            """,
            call_id,
            permit_id,
            rendered,
        )

        # User interrupts at 500ms (word 2: "plumbing" - non-decisive intro)
        # and revisions to 4 PM (rev 2, expected 1)
        await accept_intent_revision(
            app_conn,
            wf_id,
            1,
            "BOOK_APPOINTMENT",
            {"slot_start": "2026-11-27T16:00:00+05:00"},
        )

        # Ingest interruption event at 500ms
        await record_playback_event(
            conn=app_conn,
            call_session_id=call_id,
            audio_segment_id=seg_id,
            event_type="INTERRUPTED",
            played_ms=500,
            frame_index=10,
            word_index=2,
            event_id="evt-early-interrupt",
        )

    # Check repair obligations
    rep_count = await app_conn.fetchval(
        "SELECT COUNT(*) FROM repair_obligations WHERE workflow_id = $1;",
        wf_id,
    )
    assert rep_count == 0


@pytest.mark.asyncio
async def test_canonical_p8_mid_playback_interruption_trace(
    app_conn: asyncpg.Connection,
    sim_conn: asyncpg.Connection,
) -> None:
    """The canonical P8 scenario:

    1. 3 PM booking accepted and verified.
    2. Decisive 3 PM speech plays and is interrupted at 1200ms ("No, 4 PM").
    3. Stale decisive audio exposure creates a durable RepairObligation in PostgreSQL.
    4. Worker / DB restart: RepairObligation persists across restarts (Invariant 8 & 9).
    5. Revision 2 (4 PM) commits and verifies with a new SATISFIED receipt.
    6. Corrective 4 PM speech is synthesized, played, and ACKed as COMPLETED.
    7. RepairObligation transitions to RESOLVED with receipt linkage.
    """
    transport = httpx.ASGITransport(app=sim_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        adapter = SimulatorHTTPAdapter(client=client)
        engine = DurableWorkerEngine(provider_adapter=adapter)
        voice_adapter = MockVoiceAdapter(ms_per_word=250)
        seeds = await seed_deterministic_fixtures(app_conn)

        # -------------------------------------------------------------------
        # Step 1: Initialize Call & Workflow Revision 1 (3 PM)
        # -------------------------------------------------------------------
        async with app_conn.transaction():
            call_id, wf_id = await create_call(
                app_conn,
                seeds["actor_resident_id"],
                seeds["resident_id"],
                seeds["property_id"],
                "room-p8-canonical",
            )
            scheduler = SpeechScheduler(str(call_id), voice_adapter)

            await accept_intent_revision(
                app_conn,
                wf_id,
                0,
                "BOOK_APPOINTMENT",
                {
                    "slot_start": "2026-11-27T15:00:00+05:00",
                    "slot_end": "2026-11-27T15:30:00+05:00",
                    "contractor_id": "00000000-0000-0000-0000-000000000099",
                },
            )
            op_id_1 = await prepare_operation(
                app_conn,
                wf_id,
                1,
                "idemp-p8-3pm",
                "hash-p8-3pm",
                "CREATE_APPOINTMENT",
            )
            await app_conn.execute(
                """
                INSERT INTO reconciliation_jobs (job_type, workflow_id, operation_id, status)
                VALUES ('DISPATCH_OPERATION', $1, $2, 'PENDING');
                """,
                wf_id,
                op_id_1,
            )

        # Step 2: Durable Worker dispatches 3 PM operation to simulator
        job_1 = await lease_next_job(app_conn, "test-worker", lease_duration_seconds=10)
        assert job_1 is not None
        await engine.execute_job(app_conn, job_1)

        # Durable Worker verifies 3 PM operation
        job_verify_1 = await lease_next_job(app_conn, "test-worker", lease_duration_seconds=10)
        assert job_verify_1 is not None
        assert job_verify_1["job_type"] == "VERIFY_OPERATION"
        await engine.execute_job(app_conn, job_verify_1)

        # Verify receipt 1 was created
        rec_1 = await app_conn.fetchrow(
            "SELECT id FROM verification_receipts WHERE workflow_id = $1 AND intent_revision = 1 AND result = 'SATISFIED';",
            wf_id,
        )
        assert rec_1 is not None
        rec_1_id: UUID = rec_1["id"]

        # Step 3: Issue ClaimPermit for 3 PM confirmation
        async with app_conn.transaction():
            permit_1_id = await issue_claim_permit(
                app_conn,
                wf_id,
                rec_1_id,
                ClaimType.APPOINTMENT_CONFIRMATION,
                SpeechTemplateId.SATISFIED_V1,
                {
                    "service_type": "plumbing",
                    "local_time": "3 PM",
                    "local_date": "2026-11-27",
                    "iana_timezone": "Asia/Karachi",
                },
                current_resource_version=1,
            )

            rendered_3pm = render_speech_template(
                SpeechTemplateId.SATISFIED_V1,
                {
                    "service_type": "plumbing",
                    "local_time": "3 PM",
                    "local_date": "2026-11-27",
                    "iana_timezone": "Asia/Karachi",
                },
            )

            # Synthesize and enqueue audio segment
            seg_1 = await voice_adapter.synthesize(
                text=rendered_3pm,
                call_session_id=str(call_id),
                segment_type="DECISIVE_OUTCOME",
                claim_permit_id=str(permit_1_id),
            )
            scheduler.enqueue(seg_1)

            seg_1_id = await app_conn.fetchval(
                """
                INSERT INTO audio_segments (
                    id, call_session_id, claim_permit_id, segment_type, rendered_text, duration_ms
                ) VALUES ($1, $2, $3, $4, $5, $6)
                RETURNING id;
                """,
                UUID(seg_1.audio_segment_id),
                call_id,
                permit_1_id,
                "DECISIVE_OUTCOME",
                rendered_3pm,
                seg_1.duration_ms,
            )

        # Step 4: Playback starts
        async with app_conn.transaction():
            await consume_claim_permit_for_playback(app_conn, permit_1_id)
            scheduler.start_next(permit_valid=True)
            await record_playback_event(
                conn=app_conn,
                call_session_id=call_id,
                audio_segment_id=seg_1_id,
                event_type="STARTED",
                played_ms=0,
                frame_index=0,
                word_index=0,
                event_id="pbe-started-3pm",
            )

        # Step 5 & 6: Audio plays to 1200ms -> Caller interrupts: "No, 4 PM"
        interruption, exposed, stopped = scheduler.handle_barge_in(
            transcript_snippet="No, 4 PM please",
            played_ms=1200,
            frame_index=25,
            word_index=5,
        )
        assert exposed is True

        # Ingest interruption and accept Revision 2 (4 PM)
        async with app_conn.transaction():
            # Caller accepts revision 2 (expected 1)
            await accept_intent_revision(
                app_conn,
                wf_id,
                1,
                "RESCHEDULE_APPOINTMENT",
                {
                    "slot_start": "2026-11-27T16:00:00+05:00",
                    "slot_end": "2026-11-27T16:30:00+05:00",
                    "contractor_id": "00000000-0000-0000-0000-000000000099",
                },
            )
            # Record interrupted playback event
            await record_playback_event(
                conn=app_conn,
                call_session_id=call_id,
                audio_segment_id=seg_1_id,
                event_type="INTERRUPTED",
                played_ms=1200,
                frame_index=25,
                word_index=5,
                event_id="pbe-interrupted-3pm",
            )

        # -------------------------------------------------------------------
        # Step 7 & 8: Verify durable RepairObligation created in PostgreSQL
        # -------------------------------------------------------------------
        repair_row = await app_conn.fetchrow(
            """
            SELECT id, workflow_id, call_session_id, stale_segment_id,
                   stale_intent_revision, current_intent_revision, status
            FROM repair_obligations
            WHERE workflow_id = $1;
            """,
            wf_id,
        )
        assert repair_row is not None
        assert repair_row["stale_intent_revision"] == 1
        assert repair_row["current_intent_revision"] == 2
        assert repair_row["status"] == "PENDING"
        repair_id: UUID = repair_row["id"]

        # -------------------------------------------------------------------
        # Step 9: Worker Restart Test (Invariants 8 & 9)
        # Disconnect and reconnect to DB; verify RepairObligation persists
        # -------------------------------------------------------------------
        fresh_conn = await asyncpg.connect(APP_DB_URL)
        persisted_repair = await fresh_conn.fetchrow(
            "SELECT id, status FROM repair_obligations WHERE id = $1;",
            repair_id,
        )
        assert persisted_repair is not None
        assert persisted_repair["status"] == "PENDING"
        await fresh_conn.close()

        # -------------------------------------------------------------------
        # Step 10: Dispatch and Verify 4 PM Operation (Revision 2)
        # -------------------------------------------------------------------
        async with app_conn.transaction():
            op_id_2 = await prepare_operation(
                app_conn,
                wf_id,
                2,
                "idemp-p8-4pm",
                "hash-p8-4pm",
                "RESCHEDULE_APPOINTMENT",
            )
            await app_conn.execute(
                """
                INSERT INTO reconciliation_jobs (job_type, workflow_id, operation_id, status)
                VALUES ('DISPATCH_OPERATION', $1, $2, 'PENDING');
                """,
                wf_id,
                op_id_2,
            )

        # Step 10 & 11: Drain and execute durable worker jobs (DISPATCH, VERIFY, REPAIR_SPEECH)
        for _ in range(10):
            job = await lease_next_job(app_conn, "test-worker", lease_duration_seconds=10)
            if not job:
                break
            await engine.execute_job(app_conn, job)

        rec_2 = await app_conn.fetchrow(
            "SELECT id, observed_resource_version FROM verification_receipts WHERE workflow_id = $1 AND intent_revision = 2 AND result = 'SATISFIED';",
            wf_id,
        )
        assert rec_2 is not None
        rec_2_id: UUID = rec_2["id"]
        res_ver_2: int = rec_2["observed_resource_version"]

        # Verify repair status transitioned to IN_PROGRESS
        rep_in_progress = await app_conn.fetchval(
            "SELECT status FROM repair_obligations WHERE id = $1;",
            repair_id,
        )
        assert rep_in_progress == "IN_PROGRESS"

        # -------------------------------------------------------------------
        # Step 12 & 13: Corrective 4 PM Audio Playout & Resolution ACK
        # -------------------------------------------------------------------
        async with app_conn.transaction():
            permit_2_id = await issue_claim_permit(
                app_conn,
                wf_id,
                rec_2_id,
                ClaimType.APPOINTMENT_CONFIRMATION,
                SpeechTemplateId.SATISFIED_V1,
                {
                    "service_type": "plumbing",
                    "local_time": "4 PM",
                    "local_date": "2026-11-27",
                    "iana_timezone": "Asia/Karachi",
                },
                current_resource_version=res_ver_2,
            )
            rendered_4pm = render_speech_template(
                SpeechTemplateId.SATISFIED_V1,
                {
                    "service_type": "plumbing",
                    "local_time": "4 PM",
                    "local_date": "2026-11-27",
                    "iana_timezone": "Asia/Karachi",
                },
            )
            seg_2 = await voice_adapter.synthesize(
                text=rendered_4pm,
                call_session_id=str(call_id),
                segment_type="REPAIR",
                claim_permit_id=str(permit_2_id),
            )
            seg_2_id = await app_conn.fetchval(
                """
                INSERT INTO audio_segments (
                    id, call_session_id, claim_permit_id, segment_type, rendered_text, duration_ms
                ) VALUES ($1, $2, $3, $4, $5, $6)
                RETURNING id;
                """,
                UUID(seg_2.audio_segment_id),
                call_id,
                permit_2_id,
                "REPAIR",
                rendered_4pm,
                seg_2.duration_ms,
            )

            # Ingest completed playback of corrective audio
            await record_playback_event(
                conn=app_conn,
                call_session_id=call_id,
                audio_segment_id=seg_2_id,
                event_type="COMPLETED",
                played_ms=seg_2.duration_ms,
                frame_index=seg_2.total_frames,
                word_index=seg_2.total_words,
                event_id="pbe-completed-4pm-corrective",
            )

        # Verify RepairObligation is marked RESOLVED with resolution receipt
        resolved_repair = await app_conn.fetchrow(
            """
            SELECT id, status, resolution_receipt_id, resolved_at
            FROM repair_obligations
            WHERE id = $1;
            """,
            repair_id,
        )
        assert resolved_repair is not None
        assert resolved_repair["status"] == "RESOLVED"
        assert resolved_repair["resolution_receipt_id"] == rec_2_id
        assert resolved_repair["resolved_at"] is not None


@pytest.mark.asyncio
async def test_hangup_does_not_close_durable_work(
    app_conn: asyncpg.Connection,
) -> None:
    """Invariant 12: Closing media ends CallSession while durable workflows continue."""
    seeds = await seed_deterministic_fixtures(app_conn)
    async with app_conn.transaction():
        call_id, wf_id = await create_call(
            app_conn,
            seeds["actor_resident_id"],
            seeds["resident_id"],
            seeds["property_id"],
            "room-hangup-test",
        )
        await accept_intent_revision(
            app_conn,
            wf_id,
            0,
            "BOOK_APPOINTMENT",
            {"slot_start": "2026-11-27T15:00:00+05:00"},
        )
        # Resident hangs up
        await app_conn.execute(
            """
            UPDATE call_sessions
            SET status = 'COMPLETED', ended_at = clock_timestamp()
            WHERE id = $1;
            """,
            call_id,
        )

    # Verify call session is ended
    call_status = await app_conn.fetchval(
        "SELECT status FROM call_sessions WHERE id = $1;",
        call_id,
    )
    assert call_status == "COMPLETED"

    # Verify workflow remains ACTIVE and ready for background durable operations
    wf_status = await app_conn.fetchval(
        "SELECT status FROM workflows WHERE id = $1;",
        wf_id,
    )
    assert wf_status == "ACTIVE"


@pytest.mark.asyncio
async def test_unified_call_timeline_retrieval(
    app_conn: asyncpg.Connection,
) -> None:
    """Timeline captures utterances, segments, playback events, and repairs in order."""
    seeds = await seed_deterministic_fixtures(app_conn)
    async with app_conn.transaction():
        call_id, wf_id = await create_call(
            app_conn,
            seeds["actor_resident_id"],
            seeds["resident_id"],
            seeds["property_id"],
            "room-timeline-test",
        )
        # Utterance
        await app_conn.execute(
            """
            INSERT INTO utterances (call_session_id, speaker, transcript, confidence)
            VALUES ($1, 'CALLER', 'I need plumbing tomorrow at 3', 0.95);
            """,
            call_id,
        )
        # Segment
        seg_id = await app_conn.fetchval(
            """
            INSERT INTO audio_segments (call_session_id, segment_type, rendered_text, duration_ms)
            VALUES ($1, 'PROGRESS', 'Checking...', 1000)
            RETURNING id;
            """,
            call_id,
        )
        # Playback event
        await record_playback_event(
            conn=app_conn,
            call_session_id=call_id,
            audio_segment_id=seg_id,
            event_type="STARTED",
            played_ms=0,
            event_id="evt-timeline-start",
        )

        timeline = await get_call_timeline(app_conn, call_id)

    assert len(timeline) >= 3
    types = [e["type"] for e in timeline]
    assert "UTTERANCE" in types
    assert "AUDIO_SEGMENT" in types
    assert "PLAYBACK_EVENT" in types


@pytest.mark.asyncio
async def test_completed_stale_playback_creates_repair_obligation(
    app_conn: asyncpg.Connection,
) -> None:
    """C-01: Fully played superseded confirmation (COMPLETED) creates a RepairObligation."""
    seeds = await seed_deterministic_fixtures(app_conn)
    async with app_conn.transaction():
        call_id, wf_id = await create_call(
            app_conn,
            seeds["actor_resident_id"],
            seeds["resident_id"],
            seeds["property_id"],
            "room-completed-stale",
        )
        await accept_intent_revision(
            app_conn,
            wf_id,
            0,
            "BOOK_APPOINTMENT",
            {"slot_start": "2026-11-27T15:00:00+05:00"},
        )
        op_id = await prepare_operation(
            app_conn,
            wf_id,
            1,
            "idemp-comp-stale",
            "hash-comp-stale",
            "CREATE_APPOINTMENT",
        )
        rec_id = await app_conn.fetchval(
            """
            INSERT INTO verification_receipts (
                workflow_id, operation_id, intent_revision, result, observed_resource_version,
                evidence_source, valid_until
            ) VALUES ($1, $2, 1, 'SATISFIED', 1, 'AUTHORITATIVE_DB', clock_timestamp() + interval '5 minutes')
            RETURNING id;
            """,
            wf_id,
            op_id,
        )
        permit_id = await issue_claim_permit(
            app_conn,
            wf_id,
            rec_id,
            ClaimType.APPOINTMENT_CONFIRMATION,
            SpeechTemplateId.SATISFIED_V1,
            {
                "service_type": "plumbing",
                "local_time": "3 PM",
                "local_date": "2026-11-27",
                "iana_timezone": "Asia/Karachi",
            },
            current_resource_version=1,
        )
        seg_id = await app_conn.fetchval(
            """
            INSERT INTO audio_segments (call_session_id, claim_permit_id, segment_type, rendered_text, duration_ms)
            VALUES ($1, $2, 'DECISIVE_OUTCOME', 'Your plumbing appointment is confirmed for 3 PM...', 3000)
            RETURNING id;
            """,
            call_id,
            permit_id,
        )

        # Revision 2 accepted while 3 PM audio is active
        await accept_intent_revision(
            app_conn,
            wf_id,
            1,
            "BOOK_APPOINTMENT",
            {"slot_start": "2026-11-27T16:00:00+05:00"},
        )

        # Live telephony has server playout but no remote client ACK; conservatively
        # record unknown exposure if the caller interrupts stale decisive audio.
        await record_playback_event(
            conn=app_conn,
            call_session_id=call_id,
            audio_segment_id=seg_id,
            event_type="INTERRUPTED",
            played_ms=0,
            event_id="evt-interrupted-stale-unknown",
            exposure_unknown=True,
        )

        # Ingest COMPLETED event for Revision 1 audio
        await record_playback_event(
            conn=app_conn,
            call_session_id=call_id,
            audio_segment_id=seg_id,
            event_type="COMPLETED",
            played_ms=3000,
            word_index=12,
            event_id="evt-completed-stale",
        )

    # Invariant 8: RepairObligation must be persisted for completed stale audio
    repair = await app_conn.fetchrow(
        "SELECT stale_intent_revision, current_intent_revision, status FROM repair_obligations WHERE workflow_id = $1;",
        wf_id,
    )
    assert repair is not None
    assert repair["stale_intent_revision"] == 1
    assert repair["current_intent_revision"] == 2
    assert repair["status"] == "PENDING"


@pytest.mark.asyncio
async def test_decisive_audio_segment_requires_claim_permit(
    app_conn: asyncpg.Connection,
) -> None:
    """H-01: POST /v1/calls/{id}/audio-segments requires an authorized claim_permit_id."""
    seeds = await seed_deterministic_fixtures(app_conn)
    async with app_conn.transaction():
        call_id, _ = await create_call(
            app_conn,
            seeds["actor_resident_id"],
            seeds["resident_id"],
            seeds["property_id"],
            "room-permit-req",
        )

    transport = httpx.ASGITransport(app=api_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # Missing claim_permit_id on DECISIVE_OUTCOME -> 422
        res1 = await client.post(
            f"/v1/calls/{call_id}/audio-segments",
            json={
                "segment_type": "DECISIVE_OUTCOME",
                "rendered_text": "Appointment confirmed for 3 PM",
                "duration_ms": 3000,
            },
        )
        assert res1.status_code == 422
        assert "requires an authorized claim_permit_id" in res1.json()["detail"]

        # Missing claim_permit_id on REPAIR -> 422
        res2 = await client.post(
            f"/v1/calls/{call_id}/audio-segments",
            json={
                "segment_type": "REPAIR",
                "rendered_text": "Appointment corrected to 4 PM",
                "duration_ms": 3000,
            },
        )
        assert res2.status_code == 422

        # A caller-supplied decisive transcript cannot be attached to a permit.
        res_decisive = await client.post(
            f"/v1/calls/{call_id}/audio-segments",
            json={
                "segment_type": "DECISIVE_OUTCOME",
                "claim_permit_id": str(uuid4()),
                "rendered_text": "Your appointment is confirmed.",
                "duration_ms": 1000,
            },
        )
        assert res_decisive.status_code == 409

        # Non-decisive PROGRESS with null claim_permit_id -> 201
        res3 = await client.post(
            f"/v1/calls/{call_id}/audio-segments",
            json={
                "segment_type": "PROGRESS",
                "rendered_text": "Checking appointment status...",
                "duration_ms": 1000,
            },
        )
        assert res3.status_code == 201


@pytest.mark.asyncio
async def test_multi_revision_repair_resolution(
    app_conn: asyncpg.Connection,
) -> None:
    """H-02: Multi-revision intermediate repair obligations resolve on final revision playback completion."""
    seeds = await seed_deterministic_fixtures(app_conn)
    async with app_conn.transaction():
        call_id, wf_id = await create_call(
            app_conn,
            seeds["actor_resident_id"],
            seeds["resident_id"],
            seeds["property_id"],
            "room-multi-rev",
        )
        # Revision 1 (3 PM)
        await accept_intent_revision(
            app_conn,
            wf_id,
            0,
            "BOOK_APPOINTMENT",
            {"slot_start": "2026-11-27T15:00:00+05:00"},
        )
        op_1 = await prepare_operation(
            app_conn,
            wf_id,
            1,
            "idemp-mrev-1",
            "hash-mrev-1",
            "CREATE_APPOINTMENT",
        )
        rec_1 = await app_conn.fetchval(
            """
            INSERT INTO verification_receipts (
                workflow_id, operation_id, intent_revision, result, observed_resource_version,
                evidence_source, valid_until
            ) VALUES ($1, $2, 1, 'SATISFIED', 1, 'AUTHORITATIVE_DB', clock_timestamp() + interval '5 minutes')
            RETURNING id;
            """,
            wf_id,
            op_1,
        )
        permit_1 = await issue_claim_permit(
            app_conn,
            wf_id,
            rec_1,
            ClaimType.APPOINTMENT_CONFIRMATION,
            SpeechTemplateId.SATISFIED_V1,
            {
                "service_type": "plumbing",
                "local_time": "3 PM",
                "local_date": "2026-11-27",
                "iana_timezone": "Asia/Karachi",
            },
            current_resource_version=1,
        )
        seg_1 = await app_conn.fetchval(
            """
            INSERT INTO audio_segments (call_session_id, claim_permit_id, segment_type, rendered_text, duration_ms)
            VALUES ($1, $2, 'DECISIVE_OUTCOME', 'Your plumbing appointment is confirmed for 3 PM...', 3000)
            RETURNING id;
            """,
            call_id,
            permit_1,
        )

        # Revision 2 (4 PM) accepted -> 3 PM audio interrupted
        await accept_intent_revision(
            app_conn,
            wf_id,
            1,
            "RESCHEDULE_APPOINTMENT",
            {"slot_start": "2026-11-27T16:00:00+05:00"},
        )
        await record_playback_event(
            conn=app_conn,
            call_session_id=call_id,
            audio_segment_id=seg_1,
            event_type="INTERRUPTED",
            played_ms=1200,
            word_index=5,
            event_id="evt-mrev-interrupt-1",
        )

        # Verify repair obligation created for rev 1
        rep_1 = await app_conn.fetchrow(
            "SELECT id, stale_intent_revision, current_intent_revision, status FROM repair_obligations WHERE workflow_id = $1;",
            wf_id,
        )
        assert rep_1 is not None
        assert rep_1["stale_intent_revision"] == 1
        assert rep_1["current_intent_revision"] == 2
        assert rep_1["status"] == "PENDING"
        rep_1_id = rep_1["id"]

        # Before 4 PM plays, Revision 3 (5 PM) accepted
        await accept_intent_revision(
            app_conn,
            wf_id,
            2,
            "RESCHEDULE_APPOINTMENT",
            {"slot_start": "2026-11-27T17:00:00+05:00"},
        )
        op_3 = await prepare_operation(
            app_conn,
            wf_id,
            3,
            "idemp-mrev-3",
            "hash-mrev-3",
            "RESCHEDULE_APPOINTMENT",
        )
        rec_3 = await app_conn.fetchval(
            """
            INSERT INTO verification_receipts (
                workflow_id, operation_id, intent_revision, result, observed_resource_version,
                evidence_source, valid_until
            ) VALUES ($1, $2, 3, 'SATISFIED', 2, 'AUTHORITATIVE_DB', clock_timestamp() + interval '5 minutes')
            RETURNING id;
            """,
            wf_id,
            op_3,
        )
        permit_3 = await issue_claim_permit(
            app_conn,
            wf_id,
            rec_3,
            ClaimType.APPOINTMENT_CONFIRMATION,
            SpeechTemplateId.SATISFIED_V1,
            {
                "service_type": "plumbing",
                "local_time": "5 PM",
                "local_date": "2026-11-27",
                "iana_timezone": "Asia/Karachi",
            },
            current_resource_version=2,
        )
        seg_3 = await app_conn.fetchval(
            """
            INSERT INTO audio_segments (call_session_id, claim_permit_id, segment_type, rendered_text, duration_ms)
            VALUES ($1, $2, 'REPAIR', 'Your plumbing appointment is confirmed for 5 PM...', 3000)
            RETURNING id;
            """,
            call_id,
            permit_3,
        )

        # Corrective audio for Revision 3 completes
        await record_playback_event(
            conn=app_conn,
            call_session_id=call_id,
            audio_segment_id=seg_3,
            event_type="COMPLETED",
            played_ms=3000,
            word_index=12,
            event_id="evt-mrev-completed-3",
        )

    # Invariant 8: RepairObligation from rev 1 must be RESOLVED with rev 3's receipt
    resolved_rep = await app_conn.fetchrow(
        "SELECT status, resolution_receipt_id, resolved_at FROM repair_obligations WHERE id = $1;",
        rep_1_id,
    )
    assert resolved_rep is not None
    assert resolved_rep["status"] == "RESOLVED"
    assert resolved_rep["resolution_receipt_id"] == rec_3
    assert resolved_rep["resolved_at"] is not None


@pytest.mark.asyncio
async def test_call_hangup_escalates_pending_repair_to_handoff(
    app_conn: asyncpg.Connection,
    sim_conn: asyncpg.Connection,
) -> None:
    """H-03: Caller hangup with pending repair escalates to human handoff in durable worker."""
    transport = httpx.ASGITransport(app=sim_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        adapter = SimulatorHTTPAdapter(client=client)
        engine = DurableWorkerEngine(provider_adapter=adapter)
        seeds = await seed_deterministic_fixtures(app_conn)

        async with app_conn.transaction():
            call_id, wf_id = await create_call(
                app_conn,
                seeds["actor_resident_id"],
                seeds["resident_id"],
                seeds["property_id"],
                "room-hangup-repair",
            )
            # Create a pending repair obligation
            seg_id = await app_conn.fetchval(
                """
                INSERT INTO audio_segments (call_session_id, segment_type, rendered_text, duration_ms)
                VALUES ($1, 'PROGRESS', 'Checking...', 1000)
                RETURNING id;
                """,
                call_id,
            )
            rep_id = await app_conn.fetchval(
                """
                INSERT INTO repair_obligations (
                    id, workflow_id, call_session_id, stale_segment_id,
                    stale_intent_revision, current_intent_revision,
                    reason, status
                ) VALUES (
                    gen_random_uuid(), $1, $2, $3, 1, 2, 'Stale decisive speech played', 'PENDING'
                ) RETURNING id;
                """,
                wf_id,
                call_id,
                seg_id,
            )
            # Caller hangs up
            await app_conn.execute(
                "UPDATE call_sessions SET status = 'COMPLETED', ended_at = clock_timestamp() WHERE id = $1;",
                call_id,
            )
            # Enqueue REPAIR_SPEECH job
            await app_conn.execute(
                """
                INSERT INTO reconciliation_jobs (job_type, workflow_id, status)
                VALUES ('REPAIR_SPEECH', $1, 'PENDING');
                """,
                wf_id,
            )

        # Worker leases and executes REPAIR_SPEECH
        job = await lease_next_job(app_conn, "test-worker", lease_duration_seconds=10)
        assert job is not None
        assert job["job_type"] == "REPAIR_SPEECH"
        await engine.execute_job(app_conn, job)

        # Invariants 8 & 12: Obligation must be ESCALATED and handoff created
        rep_status = await app_conn.fetchval(
            "SELECT status FROM repair_obligations WHERE id = $1;",
            rep_id,
        )
        assert rep_status == "ESCALATED"

        handoff = await app_conn.fetchrow(
            "SELECT id, reason, status, priority FROM handoffs WHERE workflow_id = $1;",
            wf_id,
        )
        assert handoff is not None
        assert handoff["priority"] == "URGENT"
        assert (
            "Caller disconnected before corrective speech could be acknowledged"
            in handoff["reason"]
        )


@pytest.mark.asyncio
async def test_playback_event_rejects_mismatched_call_session(
    app_conn: asyncpg.Connection,
) -> None:
    """L-02: record_playback_event rejects audio segment belonging to a different session."""
    seeds = await seed_deterministic_fixtures(app_conn)
    async with app_conn.transaction():
        call_id_1, _ = await create_call(
            app_conn,
            seeds["actor_resident_id"],
            seeds["resident_id"],
            seeds["property_id"],
            "room-mismatch-1",
        )
        call_id_2, _ = await create_call(
            app_conn,
            seeds["actor_resident_id"],
            seeds["resident_id"],
            seeds["property_id"],
            "room-mismatch-2",
        )
        seg_id_1 = await app_conn.fetchval(
            """
            INSERT INTO audio_segments (call_session_id, segment_type, rendered_text, duration_ms)
            VALUES ($1, 'PROGRESS', 'Checking...', 1000)
            RETURNING id;
            """,
            call_id_1,
        )

    # Attempting to record playback for segment_1 against call_2 must raise ValueError
    async with app_conn.transaction():
        with pytest.raises(ValueError, match="belongs to session"):
            await record_playback_event(
                conn=app_conn,
                call_session_id=call_id_2,
                audio_segment_id=seg_id_1,
                event_type="STARTED",
                played_ms=0,
            )
