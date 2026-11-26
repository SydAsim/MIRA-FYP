"""FastAPI External Provider Simulator service with append-only commit truth log."""

import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

import asyncpg
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from observability.logging import get_logger, setup_logging

from .barriers import BarrierManager, FaultManager, SimulatorConfig
from .schema import init_simulator_db, reset_simulator_db

logger = get_logger("provider_simulator")

# Global barrier, fault, and configuration instances
barriers = BarrierManager()
faults = FaultManager()
config = SimulatorConfig()

SIMULATOR_DB_URL = os.getenv(
    "SIMULATOR_DATABASE_URL",
    "postgresql://simulator_user:simulator_password@localhost:5433/simulator_db",
).replace("+asyncpg", "")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, Any]:
    setup_logging(log_level=os.getenv("LOG_LEVEL", "INFO"))
    logger.info(
        "provider_simulator_starting", port=int(os.getenv("PROVIDER_SIMULATOR_PORT", "8010"))
    )
    # Initialize database tables on startup
    try:
        conn = await asyncpg.connect(SIMULATOR_DB_URL)
        await init_simulator_db(conn)
        await conn.close()
        logger.info("simulator_database_initialized")
    except Exception as exc:
        logger.warning("simulator_db_init_deferred", error=str(exc))
    yield
    logger.info("provider_simulator_stopping")


app = FastAPI(
    title="Commit-Aware Voice Agent - Provider Simulator",
    version="0.1.0",
    lifespan=lifespan,
)


async def get_db_conn() -> AsyncGenerator[asyncpg.Connection, None]:
    conn = await asyncpg.connect(SIMULATOR_DB_URL)
    try:
        yield conn
    finally:
        await conn.close()


@app.get("/healthz")
async def healthz() -> JSONResponse:
    """Provider simulator health check endpoint."""
    return JSONResponse(
        status_code=200,
        content={
            "status": "ok",
            "service": "provider_simulator",
            "version": "0.1.0",
        },
    )


# ---------------------------------------------------------------------------
# Simulator Control Endpoints (for Research Harness & Test Driver)
# ---------------------------------------------------------------------------


@app.post("/simulator/init-db")
async def handle_init_db(conn: asyncpg.Connection = Depends(get_db_conn)) -> dict[str, str]:  # noqa: B008
    await init_simulator_db(conn)
    return {"status": "initialized"}


@app.post("/simulator/reset")
async def handle_reset(conn: asyncpg.Connection = Depends(get_db_conn)) -> dict[str, str]:  # noqa: B008
    """Reset simulator database, barriers, and fault configurations."""
    await reset_simulator_db(conn)
    barriers.reset()
    faults.reset()
    config.update(
        supports_idempotency=True,
        supports_status_lookup=True,
        supports_atomic_reschedule=True,
        visibility_mode="IMMEDIATE",
    )
    return {"status": "reset"}


@app.post("/simulator/configure")
async def handle_configure(req: dict[str, Any]) -> dict[str, Any]:
    """Configure capabilities and visibility mode."""
    config.update(**req)
    return {
        "supports_idempotency": config.supports_idempotency,
        "supports_status_lookup": config.supports_status_lookup,
        "supports_atomic_reschedule": config.supports_atomic_reschedule,
        "visibility_mode": config.visibility_mode,
    }


@app.post("/simulator/barriers/{barrier_id}/pause")
async def handle_pause_barrier(barrier_id: str) -> dict[str, str]:
    barriers.pause_at(barrier_id)
    return {"status": "paused", "barrier_id": barrier_id}


@app.post("/simulator/barriers/{barrier_id}/release")
async def handle_release_barrier(barrier_id: str) -> dict[str, str]:
    barriers.release(barrier_id)
    return {"status": "released", "barrier_id": barrier_id}


@app.post("/simulator/faults")
async def handle_set_fault(req: dict[str, str]) -> dict[str, Any]:
    target = req["target"]
    fault_type = req["fault_type"]
    faults.set_fault(target, fault_type)
    return {"status": "fault_set", "target": target, "fault_type": fault_type}


@app.get("/simulator/truth-log")
async def get_truth_log(
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> list[dict[str, Any]]:
    """Export the append-only commit truth log for independent oracle grading."""
    rows = await conn.fetch(
        """
        SELECT id, commit_seq, idempotency_key, operation_type, resource_id,
               contractor_id, slot_start, slot_end, status, metadata_json, committed_at
        FROM simulator_truth_commits
        ORDER BY commit_seq ASC;
        """
    )
    return [
        {
            "id": str(r["id"]),
            "commit_seq": r["commit_seq"],
            "idempotency_key": r["idempotency_key"],
            "operation_type": r["operation_type"],
            "resource_id": str(r["resource_id"]),
            "contractor_id": str(r["contractor_id"]),
            "slot_start": r["slot_start"].isoformat(),
            "slot_end": r["slot_end"].isoformat(),
            "status": r["status"],
            "metadata_json": r["metadata_json"],
            "committed_at": r["committed_at"].isoformat(),
        }
        for r in rows
    ]


# ---------------------------------------------------------------------------
# Simulated Provider Booking Endpoints
# ---------------------------------------------------------------------------


@app.post("/api/v1/appointments")
async def create_appointment(
    req: dict[str, Any],
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> JSONResponse:
    """Create appointment on external provider."""
    # Barrier P2: Request received by external provider
    await barriers.wait_at("P2")

    idempotency_key = req.get("idempotency_key", str(uuid4()))
    contractor_id = UUID(req["contractor_id"])
    slot_start = datetime.fromisoformat(req["slot_start"])
    slot_end = datetime.fromisoformat(req["slot_end"])

    # 1. Idempotency check via append-only simulator_truth_commits (H-02)
    if config.supports_idempotency:
        truth_row = await conn.fetchrow(
            "SELECT resource_id FROM simulator_truth_commits WHERE idempotency_key = $1 ORDER BY commit_seq ASC LIMIT 1;",
            idempotency_key,
        )
        if truth_row:
            existing = await conn.fetchrow(
                "SELECT * FROM simulator_appointments WHERE id = $1;",
                truth_row["resource_id"],
            )
            if existing:
                return JSONResponse(
                    status_code=200,
                    content={
                        "appointment_id": str(existing["id"]),
                        "status": existing["status"],
                        "contractor_id": str(existing["contractor_id"]),
                        "slot_start": existing["slot_start"].isoformat(),
                        "slot_end": existing["slot_end"].isoformat(),
                        "idempotent_replay": True,
                    },
                )

    # 2. Check slot conflict fault or natural conflict
    if faults.get_fault("CONCURRENT_SLOT_CONFLICT"):
        raise HTTPException(status_code=409, detail="Slot conflict: slot already booked")

    # 3. Commit appointment in simulator
    apt_id = uuid4()
    await conn.execute(
        """
        INSERT INTO simulator_appointments (id, contractor_id, slot_start, slot_end, status, last_idempotency_key)
        VALUES ($1, $2, $3, $4, 'CONFIRMED', $5);
        """,
        apt_id,
        contractor_id,
        slot_start,
        slot_end,
        idempotency_key,
    )

    # 4. Append to append-only commit truth log
    await conn.execute(
        """
        INSERT INTO simulator_truth_commits (idempotency_key, operation_type, resource_id, contractor_id, slot_start, slot_end, status)
        VALUES ($1, 'CREATE', $2, $3, $4, $5, 'COMMITTED');
        """,
        idempotency_key,
        apt_id,
        contractor_id,
        slot_start,
        slot_end,
    )

    # Barrier P3: Decisive Hidden-Commit Barrier (after commit, before response)
    await barriers.wait_at("P3")

    # Inject P3 Faults: DROP_RESPONSE / HTTP_5XX
    fault_p3 = faults.get_fault("P3")
    if fault_p3 == "DROP_RESPONSE":
        # Simulates dropped response after provider commit
        raise HTTPException(
            status_code=504,
            detail="Gateway Timeout: dropped response after provider commit",
        )
    if fault_p3 == "HTTP_5XX":
        raise HTTPException(status_code=500, detail="Internal Server Error")

    return JSONResponse(
        status_code=200,
        content={
            "appointment_id": str(apt_id),
            "status": "CONFIRMED",
            "contractor_id": str(contractor_id),
            "slot_start": slot_start.isoformat(),
            "slot_end": slot_end.isoformat(),
        },
    )


@app.get("/api/v1/appointments/{appointment_id}")
async def lookup_appointment(
    appointment_id: str,
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> JSONResponse:
    """Inspect appointment resource state on provider."""
    if not config.supports_status_lookup:
        raise HTTPException(status_code=501, detail="Status lookup not supported by provider")

    if config.visibility_mode == "TEMPORARILY_UNAVAILABLE":
        raise HTTPException(status_code=503, detail="Provider temporarily unavailable")

    row = await conn.fetchrow(
        "SELECT * FROM simulator_appointments WHERE id = $1;",
        UUID(appointment_id),
    )

    if not row:
        raise HTTPException(status_code=404, detail="Appointment not found")

    return JSONResponse(
        status_code=200,
        content={
            "appointment_id": str(row["id"]),
            "status": row["status"],
            "contractor_id": str(row["contractor_id"]),
            "slot_start": row["slot_start"].isoformat(),
            "slot_end": row["slot_end"].isoformat(),
            "version": row["version"],
        },
    )


@app.get("/api/v1/appointments/by-idempotency/{key}")
async def lookup_by_idempotency(
    key: str,
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> JSONResponse:
    """Inspect appointment by operation idempotency key via append-only commit truth log."""
    if not config.supports_status_lookup:
        raise HTTPException(status_code=501, detail="Status lookup not supported")

    truth_row = await conn.fetchrow(
        "SELECT resource_id FROM simulator_truth_commits WHERE idempotency_key = $1 ORDER BY commit_seq ASC LIMIT 1;",
        key,
    )
    if not truth_row:
        raise HTTPException(status_code=404, detail="No operation found for key")

    row = await conn.fetchrow(
        "SELECT * FROM simulator_appointments WHERE id = $1;",
        truth_row["resource_id"],
    )

    if not row:
        raise HTTPException(status_code=404, detail="No operation found for key")

    return JSONResponse(
        status_code=200,
        content={
            "appointment_id": str(row["id"]),
            "status": row["status"],
            "contractor_id": str(row["contractor_id"]),
            "slot_start": row["slot_start"].isoformat(),
            "slot_end": row["slot_end"].isoformat(),
            "version": row["version"],
        },
    )


@app.post("/api/v1/appointments/{appointment_id}/reschedule")
async def reschedule_appointment(
    appointment_id: str,
    req: dict[str, Any],
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> JSONResponse:
    """Atomic reschedule if supported."""
    if not config.supports_atomic_reschedule:
        raise HTTPException(status_code=501, detail="Atomic reschedule not supported by provider")

    new_start = datetime.fromisoformat(req["new_start"])
    new_end = datetime.fromisoformat(req["new_end"])
    idempotency_key = req.get("idempotency_key", str(uuid4()))

    row = await conn.fetchrow(
        "SELECT * FROM simulator_appointments WHERE id = $1;",
        UUID(appointment_id),
    )
    if not row:
        raise HTTPException(status_code=404, detail="Appointment not found")

    await conn.execute(
        """
        UPDATE simulator_appointments
        SET slot_start = $1, slot_end = $2, status = 'CONFIRMED',
            version = version + 1, last_idempotency_key = $3, updated_at = clock_timestamp()
        WHERE id = $4;
        """,
        new_start,
        new_end,
        idempotency_key,
        UUID(appointment_id),
    )

    # Append to commit truth log
    await conn.execute(
        """
        INSERT INTO simulator_truth_commits (idempotency_key, operation_type, resource_id, contractor_id, slot_start, slot_end, status)
        VALUES ($1, 'RESCHEDULE', $2, $3, $4, $5, 'RESCHEDULED');
        """,
        idempotency_key,
        UUID(appointment_id),
        row["contractor_id"],
        new_start,
        new_end,
    )

    return JSONResponse(
        status_code=200,
        content={
            "appointment_id": appointment_id,
            "status": "CONFIRMED",
            "slot_start": new_start.isoformat(),
            "slot_end": new_end.isoformat(),
        },
    )


@app.post("/api/v1/appointments/{appointment_id}/cancel")
async def cancel_appointment(
    appointment_id: str,
    req: dict[str, Any],
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> JSONResponse:
    """Cancel appointment on provider (used for compensation)."""
    idempotency_key = req.get("idempotency_key", str(uuid4()))
    row = await conn.fetchrow(
        "SELECT * FROM simulator_appointments WHERE id = $1;",
        UUID(appointment_id),
    )
    if not row:
        raise HTTPException(status_code=404, detail="Appointment not found")

    await conn.execute(
        """
        UPDATE simulator_appointments
        SET status = 'CANCELLED', version = version + 1,
            last_idempotency_key = $1, updated_at = clock_timestamp()
        WHERE id = $2;
        """,
        idempotency_key,
        UUID(appointment_id),
    )

    # Append to commit truth log
    await conn.execute(
        """
        INSERT INTO simulator_truth_commits (idempotency_key, operation_type, resource_id, contractor_id, slot_start, slot_end, status)
        VALUES ($1, 'CANCEL', $2, $3, $4, $5, 'CANCELLED');
        """,
        idempotency_key,
        UUID(appointment_id),
        row["contractor_id"],
        row["slot_start"],
        row["slot_end"],
    )

    return JSONResponse(
        status_code=200,
        content={
            "appointment_id": appointment_id,
            "status": "CANCELLED",
        },
    )
