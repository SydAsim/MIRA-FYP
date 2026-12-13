"""Integration tests for Phase 9: LiveKit Gemini Live API & SIP Telephony Extensions.

Tests:
1. E.164 phone normalization for US, Peshawar (091), and Pakistani mobile (03xx).
2. Safe participant attribute extraction with WebRTC fallbacks.
3. Inbound SIP caller auto-resolution and session initialization in PostgreSQL.
4. Media disconnection isolation (closing media does NOT close durable work - Invariant 12).
5. Gemini Live tool proposals converting strictly to CandidateIntent (Invariant 11).
6. Gemini Live ClaimPermit enforcement and barge-in repair triggers (Invariants 6, 7 & 8).
"""

from __future__ import annotations

import asyncio
import json
import os
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import asyncpg
import httpx
import pytest
from api_controller.commands import record_sip_disconnect, resolve_or_create_sip_caller
from api_controller.main import app
from domain.phone_number import normalize_e164_phone
from durable_worker.engine import DurableWorkerEngine
from fastapi.testclient import TestClient
from protocol import InterruptionType
from provider_adapters.simulator_client import SimulatorHTTPAdapter
from provider_simulator.main import app as simulator_app
from provider_simulator.main import barriers, faults
from provider_simulator.schema import init_simulator_db
from voice_worker.adapters.gemini_live import (
    MIRA_GEMINI_LIVE_SYSTEM_INSTRUCTION,
    GeminiLiveVoiceAdapter,
)
from voice_worker.livekit import extract_participant_context
from voice_worker.sip import extract_sip_participant_context

DB_URL = os.getenv(
    "DATABASE_URL", "postgresql://mira_user:mira_password@localhost:15432/mira_db"
).replace("+asyncpg", "")
SIM_DB_URL = os.getenv(
    "SIMULATOR_DATABASE_URL",
    "postgresql://simulator_user:simulator_password@localhost:5433/simulator_db",
).replace("+asyncpg", "")


def test_e164_phone_normalization() -> None:
    """Verifies E.164 normalization for US, Peshawar landline, and Pakistani mobile."""
    # US numbers
    assert normalize_e164_phone("+14155551234") == "+14155551234"
    assert normalize_e164_phone("14155551234") == "+14155551234"
    assert normalize_e164_phone("(415) 555-1234", default_country="US") == "+14155551234"
    assert normalize_e164_phone("4155551234", default_country="US") == "+14155551234"

    # Peshawar Landline (091...)
    assert normalize_e164_phone("0915271234") == "+92915271234"
    assert normalize_e164_phone("091-527-1234") == "+92915271234"
    assert normalize_e164_phone("915271234") == "+92915271234"
    assert normalize_e164_phone("+92915271234") == "+92915271234"

    # Pakistani Mobile (03xx...)
    assert normalize_e164_phone("03001234567") == "+923001234567"
    assert normalize_e164_phone("0300-123-4567") == "+923001234567"
    assert normalize_e164_phone("3001234567") == "+923001234567"
    assert normalize_e164_phone("+923001234567") == "+923001234567"

    # Edge cases
    assert normalize_e164_phone(None) is None
    assert normalize_e164_phone("") is None
    assert normalize_e164_phone("   ") is None


def test_safe_participant_attributes_extraction() -> None:
    """Verifies safe participant extraction for WebRTC and SIP sessions."""
    # 1. Full SIP participant
    sip_attrs = {
        "sip.phoneNumber": "0915279999",
        "sip.trunkPhoneNumber": "+14155559999",
        "sip.callID": "sip-call-abc-123",
        "call_session_id": "session-123",
    }
    ctx = extract_sip_participant_context("sip_user", sip_attrs)
    assert ctx.is_sip is True
    assert ctx.normalized_caller_phone == "+92915279999"
    assert ctx.normalized_dialed_trunk == "+14155559999"
    assert ctx.sip_call_id == "sip-call-abc-123"

    # 2. WebRTC browser participant (zero SIP attributes)
    webrtc_ctx = extract_sip_participant_context("browser_user", {})
    assert webrtc_ctx.is_sip is False
    assert webrtc_ctx.raw_caller_phone is None
    assert webrtc_ctx.normalized_caller_phone is None
    assert webrtc_ctx.dialed_trunk is None

    # 3. Compatibility helper
    compat_ctx = extract_participant_context("browser_user_compat", None)
    assert compat_ctx.is_sip is False
    assert compat_ctx.caller_phone is None


@pytest.mark.asyncio
async def test_api_controller_sip_inbound_and_auto_resolution() -> None:
    """Verifies PostgreSQL resident resolution and call_session initialization."""
    client = TestClient(app)
    test_phone = "+92915278888"

    # 1. First inbound call: creates synthetic resident and call_session
    resp = client.post(
        "/v1/telephony/sip-inbound",
        json={
            "caller_phone": "0915278888",
            "dialed_trunk": "+14155550000",
            "livekit_room": "sip-test-room-1",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    resident_id = data["resident_id"]
    call_id = data["call_session_id"]
    call_ids = [call_id]
    workflow_id = data["workflow_id"]
    assert data["normalized_caller_phone"] == test_phone
    assert data["status"] == "ACTIVE"

    # Verify directly in PostgreSQL
    conn = await asyncpg.connect(DB_URL)
    try:
        r_row = await conn.fetchrow(
            "SELECT id, phone, unit_number FROM residents WHERE id = $1;",
            UUID(resident_id),
        )
        assert r_row is not None
        assert r_row["phone"] == test_phone

        cs_row = await conn.fetchrow(
            "SELECT id, status, livekit_room FROM call_sessions WHERE id = $1;",
            UUID(call_id),
        )
        assert cs_row is not None
        assert cs_row["status"] == "ACTIVE"

        wf_row = await conn.fetchrow(
            "SELECT id, status FROM workflows WHERE id = $1;",
            UUID(workflow_id),
        )
        assert wf_row is not None
        assert wf_row["status"] == "ACTIVE"

        # 2. Second inbound call from the same phone: reuses existing resident
        resp2 = client.post(
            "/v1/telephony/sip-inbound",
            json={"caller_phone": test_phone},
        )
        assert resp2.status_code == 201
        data2 = resp2.json()
        assert data2["resident_id"] == resident_id  # Same resident reused
        assert data2["call_session_id"] != call_id  # New distinct call session
        call_ids.append(data2["call_session_id"])

    finally:
        await conn.close()
        for session_id in call_ids:
            disconnect = client.post(
                "/v1/telephony/sip-disconnect",
                json={"call_session_id": session_id},
            )
            assert disconnect.status_code == 200


@pytest.mark.asyncio
async def test_sip_disconnect_preserves_durable_workflows() -> None:
    """Verifies Invariant 12: Media disconnection does NOT close active durable workflows."""
    client = TestClient(app)

    # Inbound call
    resp = client.post(
        "/v1/telephony/sip-inbound",
        json={"caller_phone": "+923001239999"},
    )
    assert resp.status_code == 201
    call_id = resp.json()["call_session_id"]
    workflow_id = resp.json()["workflow_id"]

    # Disconnect media leg
    disc_resp = client.post(
        "/v1/telephony/sip-disconnect",
        json={"call_session_id": call_id},
    )
    assert disc_resp.status_code == 200
    disc_data = disc_resp.json()
    assert disc_data["status"] == "DISCONNECTED"
    assert disc_data["durable_workflows_retained"] is True

    # Verify PostgreSQL state: call_session is DISCONNECTED, but workflow is still ACTIVE
    conn = await asyncpg.connect(DB_URL)
    try:
        cs = await conn.fetchrow(
            "SELECT status, ended_at FROM call_sessions WHERE id = $1;",
            UUID(call_id),
        )
        assert cs["status"] == "DISCONNECTED"
        assert cs["ended_at"] is not None

        wf = await conn.fetchrow(
            "SELECT status FROM workflows WHERE id = $1;",
            UUID(workflow_id),
        )
        # Invariant 12 enforced: workflow is NOT aborted or closed by media disconnect
        assert wf["status"] == "ACTIVE"
    finally:
        await conn.close()


def test_gemini_live_tool_proposal_routing() -> None:
    """Verifies Invariant 11: Gemini tool calls map strictly to CandidateIntent proposals."""
    adapter = GeminiLiveVoiceAdapter(model_name="gemini-3.8-live")

    workflow_id = str(uuid4())
    proposal = adapter.on_gemini_tool_call(
        tool_name="schedule_appointment",
        arguments={
            "slot_start": "2026-11-27T16:00:00Z",
            "slot_end": "2026-11-27T17:00:00Z",
        },
        workflow_id=workflow_id,
        observed_revision=1,
        turn_id="turn-gemini-1",
    )

    assert proposal.workflow_id == workflow_id
    assert proposal.intent == "BOOK_APPOINTMENT"
    assert proposal.arguments["slot_start"] == "2026-11-27T16:00:00Z"
    assert proposal.confidence == 1.0

    # Multilingual interruption classification
    assert adapter.classify_interruption("theek hai") == InterruptionType.BACKCHANNEL
    assert adapter.classify_interruption("جی ٹھیک ہے") == InterruptionType.BACKCHANNEL
    assert (
        adapter.classify_interruption("ruko, 4 baje karo") == InterruptionType.CONFLICTING_REVISION
    )
    assert adapter.classify_interruption("نہیں چار بجے") == InterruptionType.CONFLICTING_REVISION


def test_gemini_live_switches_language_without_confirmation_loops() -> None:
    adapter = GeminiLiveVoiceAdapter()
    assert adapter.detect_language("Can you book my appointment?") == "ENGLISH"
    assert adapter.detect_language("جی، کل تین بجے") == "URDU"
    assert adapter.detect_language("Ji, mujhe kal appointment chahiye") == "ROMAN_URDU"
    assert adapter.detect_language("زه غواړم د ډاکټر سره وخت واخلم") == "PASHTO"
    assert (
        adapter.detect_language(
            "Za ghwaram saba appointment wakram",
            preferred_language="ENGLISH",
        )
        == "PASHTO"
    )
    assert (
        adapter.detect_language("زه غواړم سبا وخت واخلم", preferred_language="PASHTO") == "PASHTO"
    )
    assert adapter.classify_interruption("نه، بله ورځ") == InterruptionType.CONFLICTING_REVISION
    assert "Do not ask the caller to confirm a clear request again" in " ".join(
        MIRA_GEMINI_LIVE_SYSTEM_INSTRUCTION.split()
    )


@pytest.mark.asyncio
async def test_gemini_live_claim_permit_enforcement_and_barge_in() -> None:
    """Verifies Invariant 6 (Permit Gating) and Invariant 7/8 (Barge-in telemetry)."""
    adapter = GeminiLiveVoiceAdapter()
    call_id = str(uuid4())

    # 1. Decisive speech without ClaimPermit must be rejected (Invariant 6)
    with pytest.raises(PermissionError, match="Invariant 6 Violation"):
        await adapter.synthesize(
            text="Your appointment is confirmed for 4:00 PM.",
            call_session_id=call_id,
            segment_type="DECISIVE_OUTCOME",
            claim_permit_id=None,
        )

    # 2. Decisive speech with valid ClaimPermit succeeds
    permit_id = str(uuid4())
    segment = await adapter.synthesize(
        text="Your appointment is confirmed for 4:00 PM.",
        call_session_id=call_id,
        segment_type="DECISIVE_OUTCOME",
        claim_permit_id=permit_id,
    )
    assert segment.claim_permit_id == permit_id
    assert segment.segment_type == "DECISIVE_OUTCOME"

    # 3. Barge-in interruption telemetry construction
    barge_in_event = adapter.build_barge_in_telemetry_event(
        call_session_id=call_id,
        audio_segment_id=segment.audio_segment_id,
        played_ms=1200,
        frame_index=60,
        word_index=5,
    )
    assert barge_in_event["event_type"] == "INTERRUPTED"
    assert barge_in_event["played_ms"] == 1200
    assert barge_in_event["word_index"] == 5


@pytest.mark.asyncio
async def test_concurrent_sip_inbound_advisory_lock_serializes_to_single_resident() -> None:
    """Verifies H-01: Concurrent SIP calls for the same phone number resolve to a single resident_id."""
    test_phone = f"+92300{uuid4().int % 10000000:07d}"

    conn1 = await asyncpg.connect(DB_URL)
    conn2 = await asyncpg.connect(DB_URL)
    results: tuple[tuple[UUID, UUID, UUID], tuple[UUID, UUID, UUID]] | None = None
    try:

        async def call_inbound(conn: asyncpg.Connection) -> tuple[UUID, UUID, UUID]:
            async with conn.transaction():
                return await resolve_or_create_sip_caller(
                    conn=conn,
                    caller_phone=test_phone,
                    dialed_trunk="+14155550000",
                )

        results = await asyncio.gather(call_inbound(conn1), call_inbound(conn2))
        res1, res2 = results[0], results[1]

        # Both concurrent calls MUST resolve to the exact same resident
        assert res1[0] == res2[0]
        # But each has its own distinct call session
        assert res1[1] != res2[1]

        # Verify exactly one resident exists in DB for this phone
        count = await conn1.fetchval(
            "SELECT COUNT(*) FROM residents WHERE phone = $1;",
            test_phone,
        )
        assert count == 1
    finally:
        if results is not None:
            for _, call_id, _ in results:
                async with conn1.transaction():
                    await record_sip_disconnect(conn1, call_id)
        await conn1.close()
        await conn2.close()


@pytest.mark.asyncio
async def test_gemini_live_proposal_persists_to_postgresql_intent_revisions() -> None:
    """Verifies H-02: Gemini Live tool proposal (BOOK_APPOINTMENT) commits cleanly without constraint violation."""
    client = TestClient(app)

    # 1. Create a call and workflow
    inbound_resp = client.post(
        "/v1/telephony/sip-inbound",
        json={"caller_phone": "+923007654321"},
    )
    assert inbound_resp.status_code == 201
    workflow_id = inbound_resp.json()["workflow_id"]

    # 2. Extract tool call proposal via GeminiLiveVoiceAdapter
    adapter = GeminiLiveVoiceAdapter()
    slot_start = datetime.now(UTC) + timedelta(days=2)
    slot_end = slot_start + timedelta(hours=1)
    proposal = adapter.on_gemini_tool_call(
        tool_name="schedule_appointment",
        arguments={
            "slot_start": slot_start.isoformat(),
            "slot_end": slot_end.isoformat(),
            "preferred_date": slot_start.date().isoformat(),
            "preferred_time": slot_start.strftime("%H:%M"),
            "category": "PLUMBING",
            "maintenance_issue": "plumber",
        },
        workflow_id=workflow_id,
        observed_revision=0,
        turn_id="turn-proposal-1",
    )
    assert proposal.intent == "BOOK_APPOINTMENT"

    # 3. Commit revision to PostgreSQL - must NOT fail check constraint
    rev_resp = client.post(
        f"/v1/workflows/{workflow_id}/revisions",
        json={
            "expected_intent_revision": 0,
            "intent_type": proposal.intent,
            "parameters": proposal.arguments,
            "change_category": "INITIAL",
            "speech_language": "PASHTO",
        },
    )
    assert rev_resp.status_code == 200
    rev_data = rev_resp.json()
    assert rev_data["revision_no"] == 1
    assert rev_data["status"] == "ACCEPTED"
    conn = await asyncpg.connect(DB_URL)
    try:
        language = await conn.fetchval(
            """
            SELECT parameters->>'speech_language'
            FROM intent_revisions
            WHERE workflow_id = $1 AND revision_no = 1;
            """,
            UUID(workflow_id),
        )
        assert language == "PASHTO"
    finally:
        await conn.close()
    disconnect = client.post(
        "/v1/telephony/sip-disconnect",
        json={"call_session_id": inbound_resp.json()["call_session_id"]},
    )
    assert disconnect.status_code == 200


@pytest.mark.asyncio
async def test_live_rental_intake_to_provider_receipt_and_claim_permit() -> None:
    """Runs unknown-caller intake through provider truth, receipt, and single-use permit."""
    app_conn = await asyncpg.connect(DB_URL)
    sim_conn = await asyncpg.connect(SIM_DB_URL)
    call_id: str | None = None
    second_call_id: str | None = None
    call_ids: list[str] = []
    resident_id: str | None = None
    workflow_id: str | None = None
    workflow_ids: list[str] = []
    simulator_client: httpx.AsyncClient | None = None
    engine: DurableWorkerEngine | None = None
    try:
        await init_simulator_db(sim_conn)
        barriers.reset()
        faults.reset()
        client = TestClient(app)
        caller_phone = f"+92315{uuid4().int % 10_000_000:07d}"
        inbound = client.post(
            "/v1/telephony/sip-inbound",
            json={"caller_phone": caller_phone},
        )
        assert inbound.status_code == 201
        inbound_data = inbound.json()
        call_id = inbound_data["call_session_id"]
        call_ids.append(call_id)
        resident_id = inbound_data["resident_id"]
        workflow_id = inbound_data["workflow_id"]
        workflow_ids.append(workflow_id)
        assert inbound_data["resident_profile"]["profile_complete"] is False
        assert inbound_data["resident"]["name"] == "Unknown Caller"
        assert inbound_data["resident"]["unit"] == ""
        assert inbound_data["is_new"] is True
        assert inbound_data["active_appointments"] == []

        missing_profile = client.put(
            f"/v1/calls/{call_id}/resident-profile",
            json={"full_name": "", "unit_number": ""},
        )
        assert missing_profile.status_code == 200
        assert missing_profile.json()["status"] == "NEEDS_INTAKE"

        profile = client.put(
            f"/v1/calls/{call_id}/resident-profile",
            json={"full_name": "Amina Khan", "unit_number": "4B"},
        )
        assert profile.status_code == 200
        assert profile.json()["status"] == "SAVED"
        resident_profile = await app_conn.fetchrow(
            "SELECT first_name, last_name, unit_number FROM residents WHERE id = $1;",
            UUID(resident_id),
        )
        assert resident_profile is not None
        assert resident_profile["first_name"] == "Amina"
        assert resident_profile["last_name"] == "Khan"
        assert resident_profile["unit_number"] == "4B"

        accepted = client.post(
            f"/v1/workflows/{workflow_id}/revisions",
            json={
                "expected_intent_revision": 0,
                "intent_type": "BOOK_APPOINTMENT",
                "change_category": "INITIAL",
                "parameters": {
                    "slot_start": "tomorrow at 3pm",
                    "preferred_date": "tomorrow",
                    "preferred_time": "3pm",
                    "category": "plumber",
                    "maintenance_issue": "plumber",
                    "contractor_id": str(uuid4()),
                    "iana_timezone": "Asia/Karachi",
                },
            },
        )
        assert accepted.status_code == 200
        accepted_data = accepted.json()
        assert accepted_data["status"] == "ACCEPTED"

        operation_id = UUID(accepted_data["operation_id"])
        workflow_uuid = UUID(workflow_id)
        worker_running = False
        try:
            async with httpx.AsyncClient() as health_client:
                worker_health = await health_client.get(
                    "http://127.0.0.1:8002/healthz",
                    timeout=1.0,
                )
                worker_running = (
                    worker_health.status_code == 200
                    and worker_health.json().get("worker_loop") == "running"
                )
        except httpx.HTTPError:
            worker_running = False

        if worker_running:
            deadline = asyncio.get_running_loop().time() + 15.0
            resolution: dict[str, Any] = {}
            while asyncio.get_running_loop().time() < deadline:
                resolution_response = client.get(f"/v1/operations/{operation_id}/resolution")
                assert resolution_response.status_code == 200
                resolution = resolution_response.json()
                if resolution.get("claim_permit"):
                    break
                if resolution.get("processing_phase") == "TERMINAL":
                    break
                await asyncio.sleep(0.05)
            assert resolution.get("claim_permit"), resolution
        else:
            transport = httpx.ASGITransport(app=simulator_app)
            simulator_client = httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
            )
            engine = DurableWorkerEngine(
                provider_adapter=SimulatorHTTPAdapter(
                    base_url="http://testserver",
                    client=simulator_client,
                )
            )
            await engine._handle_dispatch(app_conn, workflow_uuid, operation_id)
            await engine._handle_verify(app_conn, workflow_uuid, operation_id)

        receipt_result = await app_conn.fetchrow(
            """
            SELECT vr.result, ei.observed_state
            FROM verification_receipts vr
            JOIN evidence_items ei ON ei.receipt_id = vr.id
            WHERE vr.operation_id = $1;
            """,
            operation_id,
        )
        assert receipt_result is not None
        assert receipt_result["result"] == "SATISFIED", receipt_result["observed_state"]
        if not worker_running:
            assert engine is not None
            await engine._handle_authorize_claim(app_conn, workflow_uuid, operation_id)

        persisted = await app_conn.fetchrow(
            """
            SELECT a.resident_id, a.provider_booking_id, a.status, t.category
            FROM appointments a
            JOIN maintenance_tickets t ON t.id = a.ticket_id
            WHERE a.resident_id = $1 AND a.status = 'CONFIRMED';
            """,
            UUID(resident_id),
        )
        assert persisted is not None
        assert persisted["status"] == "CONFIRMED"
        assert persisted["category"] == "PLUMBING"
        assert persisted["provider_booking_id"] is not None
        provider_booking = await sim_conn.fetchrow(
            """
            SELECT service_type, resident_id, provider_booking_id
            FROM simulator_appointments
            WHERE resident_id = $1;
            """,
            UUID(resident_id),
        )
        assert provider_booking is not None
        assert provider_booking["service_type"] == "PLUMBING"
        assert provider_booking["provider_booking_id"] == persisted["provider_booking_id"]

        receipt = await app_conn.fetchrow(
            "SELECT result FROM verification_receipts WHERE operation_id = $1;",
            operation_id,
        )
        permit_id = await app_conn.fetchval(
            """
            SELECT id FROM claim_permits
            WHERE workflow_id = $1 AND state = 'AUTHORIZED';
            """,
            workflow_uuid,
        )
        assert receipt is not None and receipt["result"] == "SATISFIED"
        assert permit_id is not None

        listed = client.get(f"/v1/calls/{call_id}/appointments")
        assert listed.status_code == 200
        assert len(listed.json()["appointments"]) == 1
        published = client.post(f"/v1/calls/{call_id}/claim-permits/{permit_id}/publish")
        assert published.status_code == 200, published.text
        assert published.json()["claim_permit_id"] == str(permit_id)
        permit_state = await app_conn.fetchval(
            "SELECT state FROM claim_permits WHERE id = $1;",
            permit_id,
        )
        assert permit_state == "CONSUMED"

        original_appointment = await app_conn.fetchrow(
            """
            SELECT a.id, a.provider_booking_id, a.slot_start, a.lock_version,
                   a.iana_timezone, t.category AS service_type
            FROM appointments a
            JOIN maintenance_tickets t ON t.id = a.ticket_id
            WHERE a.resident_id = $1 AND a.status = 'CONFIRMED'
              AND t.category = 'PLUMBING';
            """,
            UUID(resident_id),
        )
        assert original_appointment is not None
        original_version = original_appointment["lock_version"]
        local_date = (
            original_appointment["slot_start"]
            .astimezone(ZoneInfo(original_appointment["iana_timezone"]))
            .date()
        )

        additional_start = original_appointment["slot_start"] + timedelta(days=1)
        additional_end = additional_start + timedelta(minutes=30)
        additional_booking = client.post(
            f"/v1/workflows/{workflow_id}/revisions",
            json={
                "expected_intent_revision": 1,
                "intent_type": "BOOK_APPOINTMENT",
                "change_category": "ADDITIVE_COMPATIBLE",
                "parameters": {
                    "slot_start": additional_start.isoformat(),
                    "slot_end": additional_end.isoformat(),
                    "category": "ELECTRICAL",
                    "maintenance_issue": "electrical",
                    "iana_timezone": original_appointment["iana_timezone"],
                },
            },
        )
        assert additional_booking.status_code == 200, additional_booking.text
        additional_operation_id = UUID(additional_booking.json()["operation_id"])
        if worker_running:
            additional_deadline = asyncio.get_running_loop().time() + 8.0
            additional_resolution: dict[str, Any] = {}
            while asyncio.get_running_loop().time() < additional_deadline:
                response = client.get(f"/v1/operations/{additional_operation_id}/resolution")
                assert response.status_code == 200
                additional_resolution = response.json()
                if additional_resolution.get("claim_permit"):
                    break
                await asyncio.sleep(0.1)
            assert additional_resolution.get("claim_permit"), additional_resolution
        else:
            assert engine is not None
            await engine._handle_dispatch(
                app_conn,
                workflow_uuid,
                additional_operation_id,
            )
            await engine._handle_verify(
                app_conn,
                workflow_uuid,
                additional_operation_id,
            )
            await engine._handle_authorize_claim(
                app_conn,
                workflow_uuid,
                additional_operation_id,
            )
        additional_permit = await app_conn.fetchval(
            """
            SELECT id FROM claim_permits
            WHERE workflow_id = $1 AND state = 'AUTHORIZED';
            """,
            workflow_uuid,
        )
        assert additional_permit is not None
        additional_publish = client.post(
            f"/v1/calls/{call_id}/claim-permits/{additional_permit}/publish"
        )
        assert additional_publish.status_code == 200, additional_publish.text
        assert (
            await app_conn.fetchval(
                "SELECT state FROM claim_permits WHERE id = $1;",
                additional_permit,
            )
            == "CONSUMED"
        )

        first_disconnect = client.post(
            "/v1/telephony/sip-disconnect",
            json={"call_session_id": call_id},
        )
        assert first_disconnect.status_code == 200
        second_inbound = client.post(
            "/v1/telephony/sip-inbound",
            json={"caller_phone": caller_phone},
        )
        assert second_inbound.status_code == 201, second_inbound.text
        second_inbound_data = second_inbound.json()
        second_call_id = second_inbound_data["call_session_id"]
        second_workflow_id = second_inbound_data["workflow_id"]
        call_ids.append(second_call_id)
        workflow_ids.append(second_workflow_id)
        assert second_inbound_data["resident_id"] == resident_id
        assert second_inbound_data["is_new"] is False
        assert second_inbound_data["active_appointments"]
        fresh_appointments_response = client.get(f"/v1/calls/{second_call_id}/appointments")
        assert fresh_appointments_response.status_code == 200
        fresh_appointments = fresh_appointments_response.json()["appointments"]
        assert len(fresh_appointments) == 2
        assert {appointment["service_type"] for appointment in fresh_appointments} == {
            "PLUMBING",
            "ELECTRICAL",
        }

        reschedule_workflow_uuid = UUID(second_workflow_id)
        invalid_selection = client.post(
            f"/v1/workflows/{second_workflow_id}/revisions",
            json={
                "expected_intent_revision": 0,
                "intent_type": "RESCHEDULE_APPOINTMENT",
                "change_category": "PARAMETER_CORRECTION",
                "parameters": {
                    "preferred_date": local_date.isoformat(),
                    "preferred_time": "4pm",
                    "slot_start": "4pm",
                    "iana_timezone": original_appointment["iana_timezone"],
                    "target_appointment_id": str(uuid4()),
                    "service_type": "PLUMBING",
                },
            },
        )
        assert invalid_selection.status_code == 409
        assert (
            await app_conn.fetchval(
                "SELECT count(*) FROM intent_revisions WHERE workflow_id = $1;",
                reschedule_workflow_uuid,
            )
            == 0
        )

        reschedule_started = asyncio.get_running_loop().time()
        reschedule = client.post(
            f"/v1/workflows/{second_workflow_id}/revisions",
            json={
                "expected_intent_revision": 0,
                "intent_type": "RESCHEDULE_APPOINTMENT",
                "change_category": "PARAMETER_CORRECTION",
                "parameters": {
                    "preferred_date": local_date.isoformat(),
                    "preferred_time": "4pm",
                    "slot_start": "4pm",
                    "iana_timezone": original_appointment["iana_timezone"],
                    "target_appointment_id": str(original_appointment["id"]),
                    "provider_booking_id": str(original_appointment["provider_booking_id"]),
                    "service_type": original_appointment["service_type"],
                    "expected_resource_version": original_version,
                },
            },
        )
        assert reschedule.status_code == 200, reschedule.text
        reschedule_operation_id = UUID(reschedule.json()["operation_id"])
        revision_parameters = await app_conn.fetchval(
            """
            SELECT parameters FROM intent_revisions
            WHERE workflow_id = $1 AND revision_no = 1;
            """,
            reschedule_workflow_uuid,
        )
        if isinstance(revision_parameters, str):
            revision_parameters = json.loads(revision_parameters)
        assert revision_parameters["target_appointment_id"] == str(original_appointment["id"])
        assert revision_parameters["expected_resource_version"] == original_version
        assert revision_parameters["provider_booking_id"] == str(
            original_appointment["provider_booking_id"]
        )
        assert revision_parameters["service_type"] == original_appointment["service_type"]
        assert revision_parameters["preferred_date"] == local_date.isoformat()

        if worker_running:
            reschedule_deadline = asyncio.get_running_loop().time() + 8.0
            reschedule_resolution: dict[str, Any] = {}
            while asyncio.get_running_loop().time() < reschedule_deadline:
                response = client.get(f"/v1/operations/{reschedule_operation_id}/resolution")
                assert response.status_code == 200
                reschedule_resolution = response.json()
                if reschedule_resolution.get("claim_permit"):
                    break
                await asyncio.sleep(0.1)
            assert reschedule_resolution.get("claim_permit"), reschedule_resolution
        else:
            assert engine is not None
            await engine._handle_dispatch(
                app_conn,
                reschedule_workflow_uuid,
                reschedule_operation_id,
            )
            await engine._handle_verify(
                app_conn,
                reschedule_workflow_uuid,
                reschedule_operation_id,
            )
            await engine._handle_authorize_claim(
                app_conn,
                reschedule_workflow_uuid,
                reschedule_operation_id,
            )

        reschedule_receipt = await app_conn.fetchval(
            "SELECT result FROM verification_receipts WHERE operation_id = $1;",
            reschedule_operation_id,
        )
        assert reschedule_receipt == "SATISFIED"
        reschedule_permit = await app_conn.fetchval(
            """
            SELECT id FROM claim_permits
            WHERE workflow_id = $1 AND state = 'AUTHORIZED';
            """,
            reschedule_workflow_uuid,
        )
        assert reschedule_permit is not None
        published_reschedule = client.post(
            f"/v1/calls/{second_call_id}/claim-permits/{reschedule_permit}/publish"
        )
        assert published_reschedule.status_code == 200, published_reschedule.text
        assert published_reschedule.json()["claim_permit_id"] == str(reschedule_permit)
        assert (
            await app_conn.fetchval(
                "SELECT state FROM claim_permits WHERE id = $1;",
                reschedule_permit,
            )
            == "CONSUMED"
        )
        reschedule_elapsed = asyncio.get_running_loop().time() - reschedule_started
        assert reschedule_elapsed < 2.0, f"ClaimPermit resolution took {reschedule_elapsed:.3f}s"

        updated_appointment = await app_conn.fetchrow(
            """
            SELECT a.id, a.provider_booking_id, a.slot_start, a.lock_version,
                   a.iana_timezone, t.category AS service_type
            FROM appointments a
            JOIN maintenance_tickets t ON t.id = a.ticket_id
            WHERE a.resident_id = $1 AND a.status = 'CONFIRMED'
              AND t.category = 'PLUMBING';
            """,
            UUID(resident_id),
        )
        assert updated_appointment is not None
        assert updated_appointment["id"] == original_appointment["id"]
        assert (
            updated_appointment["provider_booking_id"]
            == original_appointment["provider_booking_id"]
        )
        assert updated_appointment["service_type"] == original_appointment["service_type"]
        assert updated_appointment["lock_version"] > original_version
        updated_local_start = updated_appointment["slot_start"].astimezone(
            ZoneInfo(updated_appointment["iana_timezone"])
        )
        assert updated_local_start.date() == local_date
        assert updated_local_start.hour == 16
    finally:
        if simulator_client is not None:
            await simulator_client.aclose()
        if call_ids:
            call_uuids = [UUID(item) for item in call_ids]
            await app_conn.execute(
                """
                UPDATE call_sessions
                SET status = 'DISCONNECTED',
                    ended_at = COALESCE(ended_at, clock_timestamp())
                WHERE id = ANY($1::uuid[]);
                """,
                call_uuids,
            )
            active_calls = await app_conn.fetchval(
                "SELECT count(*) FROM call_sessions WHERE id = ANY($1::uuid[]) AND status = 'ACTIVE';",
                call_uuids,
            )
            assert active_calls == 0
        for test_workflow_id in workflow_ids:
            await app_conn.execute(
                "DELETE FROM workflows WHERE id = $1;",
                UUID(test_workflow_id),
            )
        if resident_id is not None:
            await app_conn.execute(
                "DELETE FROM appointments WHERE resident_id = $1;",
                UUID(resident_id),
            )
            await app_conn.execute(
                "DELETE FROM maintenance_tickets WHERE resident_id = $1;",
                UUID(resident_id),
            )
        if call_ids:
            await app_conn.execute(
                "DELETE FROM call_sessions WHERE id = ANY($1::uuid[]);",
                [UUID(item) for item in call_ids],
            )
        if resident_id is not None:
            await app_conn.execute("DELETE FROM residents WHERE id = $1;", UUID(resident_id))
        barriers.reset()
        faults.reset()
        await app_conn.close()
        await sim_conn.close()


def test_sip_disconnect_non_existent_call_returns_404_problem_details() -> None:
    """Verifies M-01: Disconnecting non-existent call session returns 404 Problem Details."""
    client = TestClient(app)
    missing_id = str(uuid4())

    resp = client.post(
        "/v1/telephony/sip-disconnect",
        json={"call_session_id": missing_id},
    )
    assert resp.status_code == 404
    assert resp.headers.get("content-type") == "application/problem+json"
    data = resp.json()
    assert data["status"] == 404
    assert data["title"] == "Call Session Not Found"
    assert missing_id in data["detail"]


def test_gemini_live_create_realtime_model_validation() -> None:
    """Verifies L-02: create_realtime_model validates GOOGLE_API_KEY environment variable."""
    adapter = GeminiLiveVoiceAdapter()

    # When GOOGLE_API_KEY is not set
    old_key = os.environ.pop("GOOGLE_API_KEY", None)
    try:
        with pytest.raises(ValueError, match="GOOGLE_API_KEY environment variable is required"):
            adapter.create_realtime_model()
    finally:
        if old_key is not None:
            os.environ["GOOGLE_API_KEY"] = old_key
