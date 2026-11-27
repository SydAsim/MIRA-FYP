"""FastAPI Controller entry point, command routes, and RFC 9457 error handling."""

import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any
from uuid import UUID

import asyncpg
from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from observability.logging import get_logger, setup_logging

from .commands import (
    accept_intent_revision,
    create_call,
    record_sip_disconnect,
    resolve_or_create_sip_caller,
)
from .errors import ProblemDetailError
from .playback import get_call_timeline, record_playback_event
from .views import (
    acknowledge_handoff,
    cancel_appointment_optimistic,
    create_evaluation_run,
    create_note,
    get_appointment_detail,
    get_call_summary,
    get_evaluation_run_detail,
    get_operation_attempts,
    get_operation_receipt,
    get_public_config,
    get_resident_detail,
    get_workflow_events,
    list_appointments,
    list_calls,
    list_evaluation_runs,
    list_maintenance_tickets,
    list_notes,
    list_residents,
    reschedule_appointment_optimistic,
    resolve_handoff,
)

logger = get_logger("api_controller")

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://mira_user:mira_password@localhost:15432/mira_db",
).replace("+asyncpg", "")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, Any]:
    setup_logging(log_level=os.getenv("LOG_LEVEL", "INFO"))
    logger.info("api_controller_starting", port=int(os.getenv("API_CONTROLLER_PORT", "8000")))
    yield
    logger.info("api_controller_stopping")


app = FastAPI(
    title="Commit-Aware Voice Agent - API Controller",
    version="0.1.0",
    lifespan=lifespan,
)


@app.exception_handler(ProblemDetailError)
async def problem_detail_handler(request: Request, exc: ProblemDetailError) -> JSONResponse:
    """Format RFC 9457 compliant error responses."""
    return JSONResponse(
        status_code=exc.status,
        content=exc.to_dict(),
        headers={"Content-Type": "application/problem+json"},
    )


async def get_db_conn() -> AsyncGenerator[asyncpg.Connection, None]:
    conn = await asyncpg.connect(DATABASE_URL)
    try:
        yield conn
    finally:
        await conn.close()


@app.get("/healthz")
async def healthz() -> JSONResponse:
    """Service health check endpoint."""
    return JSONResponse(
        status_code=200,
        content={
            "status": "ok",
            "service": "api_controller",
            "version": "0.1.0",
        },
    )


# ---------------------------------------------------------------------------
# Calls & Workflows Endpoints
# ---------------------------------------------------------------------------


@app.post("/v1/calls")
async def handle_create_call(
    req: dict[str, Any],
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> JSONResponse:
    """Initialize a call session and active workflow aggregate."""
    actor_id = UUID(req["actor_id"])
    resident_id = UUID(req["resident_id"])
    property_id = UUID(req.get("property_id") or "00000000-0000-0000-0000-000000000003")
    livekit_room = req.get("livekit_room", "room-demo")

    async with conn.transaction():
        call_id, workflow_id = await create_call(
            conn, actor_id, resident_id, property_id, livekit_room
        )

    return JSONResponse(
        status_code=201,
        content={
            "call_id": str(call_id),
            "workflow_id": str(workflow_id),
            "status": "ACTIVE",
        },
    )


@app.get("/v1/workflows/{workflow_id}")
async def get_workflow(
    workflow_id: str,
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> JSONResponse:
    """Fetch workflow state and committed revisions."""
    wf_row = await conn.fetchrow(
        "SELECT * FROM workflows WHERE id = $1;",
        UUID(workflow_id),
    )
    if not wf_row:
        raise HTTPException(status_code=404, detail="Workflow not found")

    rev_rows = await conn.fetch(
        "SELECT * FROM intent_revisions WHERE workflow_id = $1 ORDER BY revision_no ASC;",
        UUID(workflow_id),
    )

    return JSONResponse(
        status_code=200,
        content={
            "id": str(wf_row["id"]),
            "current_revision": wf_row["current_revision"],
            "version": wf_row["version"],
            "status": wf_row["status"],
            "revisions": [
                {
                    "revision_no": r["revision_no"],
                    "intent_type": r["intent_type"],
                    "change_category": r["change_category"],
                    "parameters": r["parameters"],
                }
                for r in rev_rows
            ],
        },
    )


@app.post("/v1/workflows/{workflow_id}/revisions")
async def handle_accept_revision(
    workflow_id: str,
    req: dict[str, Any],
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> JSONResponse:
    """Commit a candidate intent revision inside a PostgreSQL transaction."""
    expected_revision = req.get("expected_intent_revision", 0)
    intent_type = req.get("intent_type", "BOOK_APPOINTMENT")
    parameters = req.get("parameters", {})
    change_category = req.get("change_category", "PARAMETER_CORRECTION")
    trace_id = req.get("trace_id", "trace-default")

    async with conn.transaction():
        new_revision = await accept_intent_revision(
            conn,
            workflow_id=UUID(workflow_id),
            expected_intent_revision=expected_revision,
            intent_type=intent_type,
            parameters=parameters,
            change_category=change_category,
            trace_id=trace_id,
        )

    return JSONResponse(
        status_code=200,
        content={
            "workflow_id": workflow_id,
            "revision_no": new_revision,
            "status": "ACCEPTED",
        },
    )


# ---------------------------------------------------------------------------
# Operations & Reconciliation Endpoints
# ---------------------------------------------------------------------------


@app.get("/v1/operations/{operation_id}")
async def get_operation(
    operation_id: str,
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> JSONResponse:
    """Fetch operation and its 4 orthogonal state dimensions."""
    row = await conn.fetchrow(
        "SELECT * FROM operations WHERE id = $1;",
        UUID(operation_id),
    )
    if not row:
        raise HTTPException(status_code=404, detail="Operation not found")

    return JSONResponse(
        status_code=200,
        content={
            "id": str(row["id"]),
            "workflow_id": str(row["workflow_id"]),
            "intent_revision": row["intent_revision"],
            "idempotency_key": row["idempotency_key"],
            "operation_type": row["operation_type"],
            "processing_phase": row["processing_phase"],
            "effect_knowledge": row["effect_knowledge"],
            "applicability": row["applicability"],
            "speech_eligibility": row["speech_eligibility"],
            "reconciliation_required": row["reconciliation_required"],
        },
    )


@app.post("/internal/operations/{operation_id}/reconcile")
async def trigger_reconciliation(
    operation_id: str,
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> JSONResponse:
    """Enqueue manual reconciliation job for an operation."""
    row = await conn.fetchrow(
        "SELECT workflow_id FROM operations WHERE id = $1;",
        UUID(operation_id),
    )
    if not row:
        raise HTTPException(status_code=404, detail="Operation not found")

    job_id = await conn.fetchval(
        """
        INSERT INTO reconciliation_jobs (job_type, workflow_id, operation_id, status)
        VALUES ('RECONCILE_OPERATION', $1, $2, 'PENDING')
        RETURNING id;
        """,
        row["workflow_id"],
        UUID(operation_id),
    )

    return JSONResponse(
        status_code=202,
        content={"reconciliation_job_id": str(job_id), "status": "QUEUED"},
    )


@app.get("/v1/handoffs")
async def list_handoffs(
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> list[dict[str, Any]]:
    """List unresolved human handoff escalations."""
    rows = await conn.fetch("SELECT * FROM handoffs ORDER BY created_at DESC LIMIT 50;")
    return [
        {
            "id": str(r["id"]),
            "workflow_id": str(r["workflow_id"]),
            "reason": r["reason"],
            "status": r["status"],
            "priority": r["priority"],
            "created_at": r["created_at"].isoformat(),
        }
        for r in rows
    ]


# ---------------------------------------------------------------------------
# Audio Segments & Playback Exposure (Phase 4)
# ---------------------------------------------------------------------------


@app.post("/v1/calls/{call_id}/audio-segments")
async def create_audio_segment(
    call_id: str,
    req: dict[str, Any],
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> JSONResponse:
    """Record a synthesized audio segment buffer."""
    claim_permit_id = UUID(req["claim_permit_id"]) if req.get("claim_permit_id") else None
    segment_type = req.get("segment_type", "DECISIVE_OUTCOME")
    rendered_text = req.get("rendered_text", "")
    duration_ms = int(req.get("duration_ms", 0))

    # H-01: Invariant 6 - Decisive and repair speech requires an authorized ClaimPermit
    if segment_type in ("DECISIVE_OUTCOME", "REPAIR"):
        if not claim_permit_id:
            raise HTTPException(
                status_code=422,
                detail=f"Segment type '{segment_type}' requires an authorized claim_permit_id (Invariant 6)",
            )
        permit_row = await conn.fetchrow(
            """
            SELECT cp.id, cp.state, cp.workflow_id
            FROM claim_permits cp
            JOIN workflows w ON cp.workflow_id = w.id
            WHERE cp.id = $1 AND w.call_session_id = $2;
            """,
            claim_permit_id,
            UUID(call_id),
        )
        if not permit_row:
            raise HTTPException(
                status_code=422,
                detail="Claim permit not found or does not belong to this call's workflow",
            )

    async with conn.transaction():
        row = await conn.fetchrow(
            """
            INSERT INTO audio_segments (
                id, call_session_id, claim_permit_id, segment_type,
                rendered_text, duration_ms
            ) VALUES (
                gen_random_uuid(), $1, $2, $3, $4, $5
            ) RETURNING id, call_session_id, claim_permit_id, segment_type,
                        rendered_text, duration_ms, created_at;
            """,
            UUID(call_id),
            claim_permit_id,
            segment_type,
            rendered_text,
            duration_ms,
        )

    return JSONResponse(
        status_code=201,
        content={
            "id": str(row["id"]),
            "call_session_id": str(row["call_session_id"]),
            "claim_permit_id": str(row["claim_permit_id"]) if row["claim_permit_id"] else None,
            "segment_type": row["segment_type"],
            "rendered_text": row["rendered_text"],
            "duration_ms": row["duration_ms"],
        },
    )


@app.post("/v1/calls/{call_id}/playback-events")
async def handle_playback_event(
    call_id: str,
    req: dict[str, Any],
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> JSONResponse:
    """Idempotently ingest client playback exposure telemetry."""
    audio_segment_id = UUID(req["audio_segment_id"])
    event_type = req["event_type"]
    played_ms = int(req.get("played_ms", 0))
    frame_index = int(req["frame_index"]) if req.get("frame_index") is not None else None
    word_index = int(req["word_index"]) if req.get("word_index") is not None else None
    event_id = req.get("event_id")

    try:
        async with conn.transaction():
            res = await record_playback_event(
                conn=conn,
                call_session_id=UUID(call_id),
                audio_segment_id=audio_segment_id,
                event_type=event_type,
                played_ms=played_ms,
                frame_index=frame_index,
                word_index=word_index,
                event_id=event_id,
            )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return JSONResponse(
        status_code=200,
        content={
            "id": str(res["id"]),
            "call_session_id": str(res["call_session_id"]),
            "audio_segment_id": str(res["audio_segment_id"]),
            "event_type": res["event_type"],
            "played_ms": res["played_ms"],
            "frame_index": res["frame_index"],
            "word_index": res["word_index"],
            "event_id": res["event_id"],
        },
    )


@app.get("/v1/calls/{call_id}/timeline")
async def handle_get_timeline(
    call_id: str,
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> list[dict[str, Any]]:
    """Retrieve chronological call session timeline."""
    async with conn.transaction():
        return await get_call_timeline(conn, UUID(call_id))


@app.websocket("/v1/calls/{call_id}/timeline")
async def handle_ws_timeline(
    websocket: WebSocket,
    call_id: str,
) -> None:
    """WebSocket timeline event streaming for live call monitoring."""
    await websocket.accept()
    conn = await asyncpg.connect(DATABASE_URL)
    try:
        # Send initial timeline snapshot
        timeline = await get_call_timeline(conn, UUID(call_id))
        # M-02: Close DB connection immediately; never hold DB connections across WebSocket receive loops
        await conn.close()
        await websocket.send_json({"type": "SNAPSHOT", "events": timeline})
        # Keep open for live updates or ping/pong
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        logger.info("websocket_timeline_disconnected", call_id=call_id)
    finally:
        if not conn.is_closed():
            await conn.close()


# ---------------------------------------------------------------------------
# Phase 5 UI Read & Mutation Endpoints
# ---------------------------------------------------------------------------


@app.get("/v1/public/config")
async def handle_get_public_config(
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> dict[str, Any]:
    return await get_public_config(conn)


@app.get("/v1/calls")
async def handle_list_calls(
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> list[dict[str, Any]]:
    return await list_calls(conn)


@app.get("/v1/calls/{call_id}/summary")
async def handle_get_call_summary(
    call_id: str,
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> dict[str, Any]:
    return await get_call_summary(conn, UUID(call_id))


@app.get("/v1/workflows/{workflow_id}/events")
async def handle_get_workflow_events(
    workflow_id: str,
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> list[dict[str, Any]]:
    return await get_workflow_events(conn, UUID(workflow_id))


@app.get("/v1/operations/{operation_id}/attempts")
async def handle_get_operation_attempts(
    operation_id: str,
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> list[dict[str, Any]]:
    return await get_operation_attempts(conn, UUID(operation_id))


@app.get("/v1/operations/{operation_id}/receipt")
async def handle_get_operation_receipt(
    operation_id: str,
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> dict[str, Any] | None:
    return await get_operation_receipt(conn, UUID(operation_id))


@app.get("/v1/residents")
async def handle_list_residents(
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> list[dict[str, Any]]:
    return await list_residents(conn)


@app.get("/v1/residents/{resident_id}")
async def handle_get_resident_detail(
    resident_id: str,
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> dict[str, Any]:
    return await get_resident_detail(conn, UUID(resident_id))


@app.get("/v1/appointments")
async def handle_list_appointments(
    status: str | None = None,
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> list[dict[str, Any]]:
    return await list_appointments(conn, status=status)


@app.get("/v1/appointments/{appointment_id}")
async def handle_get_appointment_detail(
    appointment_id: str,
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> dict[str, Any]:
    return await get_appointment_detail(conn, UUID(appointment_id))


@app.post("/v1/appointments/{appointment_id}/reschedule")
async def handle_reschedule_appointment(
    appointment_id: str,
    req: dict[str, Any],
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> dict[str, Any]:
    expected_version = int(req["expected_resource_version"])
    raw_start = req.get("new_slot_start") or req.get("slot_start")
    raw_end = req.get("new_slot_end") or req.get("slot_end")
    if not raw_start or not raw_end:
        raise HTTPException(status_code=422, detail="Missing new_slot_start or new_slot_end")
    new_slot_start = datetime.fromisoformat(raw_start)
    new_slot_end = datetime.fromisoformat(raw_end)
    async with conn.transaction():
        return await reschedule_appointment_optimistic(
            conn=conn,
            appointment_id=UUID(appointment_id),
            expected_resource_version=expected_version,
            new_slot_start=new_slot_start,
            new_slot_end=new_slot_end,
        )


@app.post("/v1/appointments/{appointment_id}/cancel")
async def handle_cancel_appointment(
    appointment_id: str,
    req: dict[str, Any],
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> dict[str, Any]:
    expected_version = int(req["expected_resource_version"])
    async with conn.transaction():
        return await cancel_appointment_optimistic(
            conn=conn,
            appointment_id=UUID(appointment_id),
            expected_resource_version=expected_version,
        )


@app.get("/v1/maintenance-tickets")
async def handle_list_maintenance_tickets(
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> list[dict[str, Any]]:
    return await list_maintenance_tickets(conn)


@app.get("/v1/notes")
async def handle_list_notes(
    resident_id: str | None = None,
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> list[dict[str, Any]]:
    rid = UUID(resident_id) if resident_id else None
    return await list_notes(conn, resident_id=rid)


@app.post("/v1/notes")
async def handle_create_note(
    req: dict[str, Any],
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> JSONResponse:
    resident_id = UUID(req["resident_id"])
    category = req["category"]
    provenance = req.get("provenance", "HUMAN")
    content = req["content"]
    utterance_span = req.get("utterance_span")
    async with conn.transaction():
        res = await create_note(
            conn=conn,
            resident_id=resident_id,
            category=category,
            provenance=provenance,
            content=content,
            utterance_span=utterance_span,
        )
    return JSONResponse(status_code=201, content=res)


@app.post("/v1/handoffs/{handoff_id}/acknowledge")
async def handle_acknowledge_handoff(
    handoff_id: str,
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> dict[str, Any]:
    async with conn.transaction():
        return await acknowledge_handoff(conn, UUID(handoff_id))


@app.post("/v1/handoffs/{handoff_id}/resolve")
async def handle_resolve_handoff(
    handoff_id: str,
    req: dict[str, Any] | None = None,
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> dict[str, Any]:
    notes = (req or {}).get("notes")
    async with conn.transaction():
        return await resolve_handoff(conn, UUID(handoff_id), notes=notes)


@app.get("/v1/evaluation/runs")
async def handle_list_evaluation_runs(
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> list[dict[str, Any]]:
    return await list_evaluation_runs(conn)


@app.post("/v1/evaluation/runs")
async def handle_create_evaluation_run(
    req: dict[str, Any],
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> JSONResponse:
    system_arm = req.get("system_arm", "P2")
    seed = int(req.get("seed", 42))
    manifest_hash = req.get("manifest_hash", "frozen-v1")
    async with conn.transaction():
        res = await create_evaluation_run(
            conn=conn,
            system_arm=system_arm,
            seed=seed,
            manifest_hash=manifest_hash,
        )
    return JSONResponse(status_code=201, content=res)


@app.get("/v1/evaluation/runs/{run_id}")
async def handle_get_evaluation_run(
    run_id: str,
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> dict[str, Any]:
    return await get_evaluation_run_detail(conn, UUID(run_id))


# ---------------------------------------------------------------------------
# Telephony SIP Inbound & Media Lifecycle Endpoints
# ---------------------------------------------------------------------------


@app.post("/v1/telephony/sip-inbound")
async def handle_sip_inbound(
    req: dict[str, Any],
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> JSONResponse:
    """S17/Telephony: Inbound SIP participant auto-resolution and session init."""
    from voice_worker.sip import normalize_e164_phone

    raw_phone = req.get("caller_phone") or req.get("sip.phoneNumber")
    if not raw_phone:
        raise ProblemDetailError(
            status=400,
            type_="https://mira.agent/problems/invalid-phone",
            title="Invalid Phone Number",
            detail="caller_phone is required for SIP inbound session",
            instance="/v1/telephony/sip-inbound",
            trace_id="trace-sip-inbound",
        )

    default_country = str(req.get("default_country", "PK"))
    norm_phone = normalize_e164_phone(str(raw_phone), default_country=default_country) or str(
        raw_phone
    )
    dialed_trunk = req.get("dialed_trunk") or req.get("sip.trunkPhoneNumber")
    room = req.get("livekit_room") or f"sip-{norm_phone.replace('+', '')}"

    async with conn.transaction():
        resident_id, call_id, workflow_id = await resolve_or_create_sip_caller(
            conn=conn,
            caller_phone=norm_phone,
            dialed_trunk=dialed_trunk,
            livekit_room=room,
        )

    return JSONResponse(
        status_code=201,
        content={
            "resident_id": str(resident_id),
            "call_session_id": str(call_id),
            "workflow_id": str(workflow_id),
            "normalized_caller_phone": norm_phone,
            "livekit_room": room,
            "status": "ACTIVE",
        },
    )


@app.post("/v1/telephony/sip-disconnect")
async def handle_sip_disconnect(
    req: dict[str, Any],
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> JSONResponse:
    """S17/Telephony: Record media disconnection without closing active durable workflows (Invariant 12)."""
    call_session_id_str = req.get("call_session_id")
    if not call_session_id_str:
        raise ProblemDetailError(
            status=400,
            type_="https://mira.agent/problems/invalid-session",
            title="Invalid Call Session ID",
            detail="call_session_id is required",
            instance="/v1/telephony/sip-disconnect",
            trace_id="trace-sip-disconnect",
        )

    call_id = UUID(str(call_session_id_str))
    async with conn.transaction():
        await record_sip_disconnect(conn=conn, call_id=call_id)

    return JSONResponse(
        status_code=200,
        content={
            "call_session_id": str(call_id),
            "status": "DISCONNECTED",
            "media_active": False,
            "durable_workflows_retained": True,
        },
    )


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("API_CONTROLLER_PORT", "8000"))
    uvicorn.run("api_controller.main:app", host="0.0.0.0", port=port, reload=False)
