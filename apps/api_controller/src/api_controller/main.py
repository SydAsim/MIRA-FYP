"""FastAPI Controller entry point, command routes, and RFC 9457 error handling."""

import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

import asyncpg
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from observability.logging import get_logger, setup_logging

from .commands import accept_intent_revision, create_call
from .errors import ProblemDetailError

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
    property_id = UUID(req["property_id"])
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


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("API_CONTROLLER_PORT", "8000"))
    uvicorn.run("api_controller.main:app", host="0.0.0.0", port=port, reload=False)
