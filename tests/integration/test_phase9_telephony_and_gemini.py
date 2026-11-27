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
import os
from uuid import UUID, uuid4

import asyncpg
import pytest
from api_controller.commands import resolve_or_create_sip_caller
from api_controller.main import app
from fastapi.testclient import TestClient
from protocol import InterruptionType
from voice_worker.adapters.gemini_live import GeminiLiveVoiceAdapter
from voice_worker.livekit import extract_participant_context
from voice_worker.sip import (
    extract_sip_participant_context,
    normalize_e164_phone,
)

DB_URL = os.getenv(
    "DATABASE_URL", "postgresql://mira_user:mira_password@localhost:15432/mira_db"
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

    finally:
        await conn.close()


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
    proposal = adapter.on_gemini_tool_call(
        tool_name="schedule_appointment",
        arguments={
            "slot_start": "2026-11-27T15:00:00Z",
            "slot_end": "2026-11-27T16:00:00Z",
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
        },
    )
    assert rev_resp.status_code == 200
    rev_data = rev_resp.json()
    assert rev_data["revision_no"] == 1
    assert rev_data["status"] == "ACCEPTED"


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
