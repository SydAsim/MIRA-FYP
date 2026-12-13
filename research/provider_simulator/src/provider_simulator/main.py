"""FastAPI External Provider Simulator service with append-only commit truth log."""

import json
import math
import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta
from typing import Any
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import asyncpg
from fastapi import Depends, FastAPI, HTTPException, Request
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
    pool = await asyncpg.create_pool(SIMULATOR_DB_URL, min_size=0, max_size=10)
    app.state.db_pool = pool
    try:
        async with pool.acquire() as conn:
            await init_simulator_db(conn)
        logger.info("simulator_database_initialized")
    except (asyncpg.PostgresError, OSError) as exc:
        logger.warning("simulator_db_init_deferred", error=str(exc))
    try:
        yield
    finally:
        await pool.close()
        logger.info("provider_simulator_stopping")


app = FastAPI(
    title="Commit-Aware Voice Agent - Provider Simulator",
    version="0.1.0",
    lifespan=lifespan,
)


async def get_db_conn(request: Request) -> AsyncGenerator[asyncpg.Connection, None]:
    pool: asyncpg.Pool | None = getattr(request.app.state, "db_pool", None)
    if pool is None:
        # Direct ASGI transports do not run application lifespan hooks.
        conn = await asyncpg.connect(SIMULATOR_DB_URL)
        try:
            yield conn
        finally:
            await conn.close()
        return
    async with pool.acquire() as conn:
        yield conn


@app.get("/health")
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


CLINIC_TIMEZONE = ZoneInfo("Asia/Karachi")


def _slot_payload(row: asyncpg.Record) -> dict[str, Any]:
    local_start = row["slot_start"].astimezone(CLINIC_TIMEZONE)
    return {
        "id": row["id"],
        "dateIso": local_start.date().isoformat(),
        "startHour": local_start.hour + local_start.minute / 60,
        "startTimeLabel": local_start.strftime("%I:%M %p").lstrip("0"),
        "durationMin": int((row["slot_end"] - row["slot_start"]).total_seconds() // 60),
        "doctor": row["doctor_name"],
        "patientName": row["patient_name"],
        "patientNameIsUrdu": row["patient_name_is_urdu"],
        "intent": row["intent"],
        "status": row["status"],
        "callId": row["call_id"],
        "lockVersion": row["lock_version"],
        "source": row["source"],
        "pendingStatus": row["pending_status"],
        "providerBookingId": (
            str(row["provider_booking_id"]) if row["provider_booking_id"] else None
        ),
    }


def _clinic_slot_range(
    date_iso: Any,
    start_hour: Any,
    duration_min: Any,
) -> tuple[datetime, datetime]:
    try:
        day = date.fromisoformat(str(date_iso))
        hour_value = float(start_hour)
        duration_number = float(duration_min)
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=422,
            detail="Invalid clinic slot date, time, or duration",
        ) from exc

    if not math.isfinite(hour_value) or not math.isfinite(duration_number):
        raise HTTPException(
            status_code=422,
            detail="Clinic slot time or duration is out of range",
        )
    start_minutes = round(hour_value * 60)
    duration_value = int(duration_number)
    if (
        day.isoformat() != str(date_iso)
        or not 0 <= start_minutes < 24 * 60
        or abs(start_minutes - hour_value * 60) > 0.0001
        or duration_value != duration_number
        or not 15 <= duration_value <= 240
    ):
        raise HTTPException(
            status_code=422,
            detail="Clinic slot time or duration is out of range",
        )

    start = datetime.combine(
        day,
        time(start_minutes // 60, start_minutes % 60),
        tzinfo=CLINIC_TIMEZONE,
    )
    return start, start + timedelta(minutes=duration_value)


async def _clinic_slot_row(conn: asyncpg.Connection, slot_id: str) -> asyncpg.Record | None:
    return await conn.fetchrow(
        """
        SELECT s.*, d.display_name AS doctor_name
        FROM clinic_time_slots s
        JOIN clinic_doctors d ON d.id = s.doctor_id
        WHERE s.id = $1;
        """,
        slot_id,
    )


@app.get("/dashboard/slots")
async def list_clinic_slots(
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> list[dict[str, Any]]:
    rows = await conn.fetch(
        """
        SELECT s.*, d.display_name AS doctor_name
        FROM clinic_time_slots s
        JOIN clinic_doctors d ON d.id = s.doctor_id
        ORDER BY s.slot_start, d.display_name, s.id;
        """
    )
    return [_slot_payload(row) for row in rows]


@app.get("/dashboard/doctors")
async def list_clinic_doctors(
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> list[dict[str, str]]:
    rows = await conn.fetch(
        "SELECT display_name, specialty FROM clinic_doctors WHERE active ORDER BY display_name;"
    )
    return [{"name": row["display_name"], "specialty": row["specialty"]} for row in rows]


@app.post("/dashboard/slots", status_code=201)
async def create_clinic_slot(
    req: dict[str, Any],
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> dict[str, Any]:
    start, end = _clinic_slot_range(
        req.get("dateIso"),
        req.get("startHour"),
        req.get("durationMin"),
    )
    doctor_name = str(req.get("doctor", "")).strip()
    patient_name = str(req.get("patientName", "")).strip()
    intent = str(req.get("intent", "")).strip()
    status = str(req.get("status", "verified")).strip().lower()
    if not patient_name or not doctor_name or not intent:
        raise HTTPException(
            status_code=422,
            detail="Patient, doctor, and appointment intent are required",
        )
    if status not in {"open", "verified", "recovered", "failed"}:
        raise HTTPException(status_code=422, detail="Unsupported clinic slot status")
    if status == "open":
        patient_name = "Open reception slot"
        intent = "Available for booking"

    doctor = await conn.fetchrow(
        "SELECT id FROM clinic_doctors WHERE display_name = $1 AND active;",
        doctor_name,
    )
    if not doctor:
        raise HTTPException(status_code=422, detail="The selected clinic doctor is not configured")

    slot_id = str(uuid4())
    patient_is_urdu = req.get("patientNameIsUrdu")
    if not isinstance(patient_is_urdu, bool):
        patient_is_urdu = any("\u0600" <= char <= "\u06ff" for char in patient_name)
    try:
        async with conn.transaction():
            await conn.execute(
                """
                INSERT INTO clinic_time_slots (
                    id, doctor_id, slot_start, slot_end, patient_name,
                    patient_name_is_urdu, intent, status, call_id, source
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, 'RECEPTIONIST');
                """,
                slot_id,
                doctor["id"],
                start,
                end,
                patient_name,
                patient_is_urdu,
                intent,
                status,
                req.get("callId"),
            )
    except asyncpg.exceptions.ExclusionViolationError as exc:
        raise HTTPException(
            status_code=409,
            detail="The doctor's schedule already has an overlapping slot",
        ) from exc

    row = await _clinic_slot_row(conn, slot_id)
    if row is None:
        raise RuntimeError("Created clinic slot could not be reloaded")
    return _slot_payload(row)


@app.patch("/dashboard/slots/{slot_id}")
async def update_clinic_slot(
    slot_id: str,
    req: dict[str, Any],
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> dict[str, Any]:
    start, end = _clinic_slot_range(
        req.get("dateIso"),
        req.get("startHour"),
        req.get("durationMin"),
    )
    doctor_name = str(req.get("doctor", "")).strip()
    patient_name = str(req.get("patientName", "")).strip()
    intent = str(req.get("intent", "")).strip()
    status = str(req.get("status", "")).strip().lower()
    if not patient_name or not doctor_name or not intent:
        raise HTTPException(
            status_code=422,
            detail="Patient, doctor, and appointment intent are required",
        )
    if status not in {"verified", "recovered", "failed"}:
        raise HTTPException(status_code=422, detail="Unsupported clinic slot status")

    doctor = await conn.fetchrow(
        "SELECT id FROM clinic_doctors WHERE display_name = $1 AND active;",
        doctor_name,
    )
    if not doctor:
        raise HTTPException(status_code=422, detail="The selected clinic doctor is not configured")
    patient_is_urdu = req.get("patientNameIsUrdu")
    if not isinstance(patient_is_urdu, bool):
        patient_is_urdu = any("\u0600" <= char <= "\u06ff" for char in patient_name)

    try:
        async with conn.transaction():
            current = await conn.fetchrow(
                "SELECT provider_booking_id FROM clinic_time_slots WHERE id = $1 FOR UPDATE;",
                slot_id,
            )
            if not current:
                raise HTTPException(status_code=404, detail="Clinic slot not found")
            if current["provider_booking_id"] is not None:
                raise HTTPException(
                    status_code=409,
                    detail="Voice-booked appointments must be changed through the commit-gated workflow",
                )
            await conn.execute(
                """
                UPDATE clinic_time_slots
                SET doctor_id = $1, slot_start = $2, slot_end = $3,
                    patient_name = $4, patient_name_is_urdu = $5, intent = $6,
                    status = $7, lock_version = lock_version + 1,
                    updated_at = clock_timestamp()
                WHERE id = $8;
                """,
                doctor["id"],
                start,
                end,
                patient_name,
                patient_is_urdu,
                intent,
                status,
                slot_id,
            )
    except asyncpg.exceptions.ExclusionViolationError as exc:
        raise HTTPException(
            status_code=409,
            detail="The doctor's schedule already has an overlapping slot",
        ) from exc

    row = await _clinic_slot_row(conn, slot_id)
    if row is None:
        raise RuntimeError("Updated clinic slot could not be reloaded")
    return _slot_payload(row)


@app.delete("/dashboard/slots/{slot_id}")
async def release_clinic_slot(
    slot_id: str,
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> dict[str, Any]:
    async with conn.transaction():
        current = await conn.fetchrow(
            "SELECT provider_booking_id FROM clinic_time_slots WHERE id = $1 FOR UPDATE;",
            slot_id,
        )
        if not current:
            raise HTTPException(status_code=404, detail="Clinic slot not found")
        if current["provider_booking_id"] is not None:
            raise HTTPException(
                status_code=409,
                detail="Voice-booked appointments must be cancelled through the commit-gated workflow",
            )
        await conn.execute(
            """
            UPDATE clinic_time_slots
            SET patient_name = 'Open reception slot',
                patient_name_is_urdu = false,
                intent = 'Available for booking',
                status = 'open',
                call_id = NULL,
                lock_version = lock_version + 1,
                updated_at = clock_timestamp()
            WHERE id = $1;
            """,
            slot_id,
        )
    row = await _clinic_slot_row(conn, slot_id)
    if row is None:
        raise RuntimeError("Released clinic slot could not be reloaded")
    return _slot_payload(row)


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
               resident_id, provider_booking_id, contractor_id, slot_start, slot_end,
               status, metadata_json, committed_at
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
            "resident_id": str(r["resident_id"]) if r["resident_id"] else None,
            "provider_booking_id": (
                str(r["provider_booking_id"]) if r["provider_booking_id"] else None
            ),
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
    resident_id = UUID(req["resident_id"])
    contractor_id = UUID(req["contractor_id"])
    slot_start = datetime.fromisoformat(req["slot_start"])
    slot_end = datetime.fromisoformat(req["slot_end"])
    service_type = str(req.get("service_type", "PLUMBING")).strip().upper()
    if service_type not in {
        "PLUMBING",
        "ELECTRICAL",
        "HVAC",
        "APPLIANCE",
        "STRUCTURAL",
        "OTHER",
    }:
        raise HTTPException(status_code=422, detail="Unsupported residential maintenance service")
    if slot_end <= slot_start:
        raise HTTPException(status_code=422, detail="Appointment end must be after its start")
    clinic_doctor_name = str(req.get("clinic_doctor", "")).strip()
    clinic_doctor = None
    if clinic_doctor_name:
        clinic_doctor = await conn.fetchrow(
            "SELECT id, display_name FROM clinic_doctors WHERE display_name = $1 AND active;",
            clinic_doctor_name,
        )
        if not clinic_doctor:
            raise HTTPException(status_code=422, detail="The selected clinic doctor is not configured")
    assigned_provider_id = clinic_doctor["id"] if clinic_doctor else contractor_id
    clinic_patient_name = str(req.get("patient_name", "")).strip() or "Unknown patient"
    clinic_intent = str(req.get("clinic_intent", "")).strip() or service_type

    # 1. Idempotency check via append-only simulator_truth_commits (H-02)
    if config.supports_idempotency:
        truth_row = await conn.fetchrow(
            """
            SELECT resource_id, resident_id, provider_booking_id, operation_type,
                   slot_start, slot_end, committed_at, metadata_json
            FROM simulator_truth_commits
            WHERE idempotency_key = $1
            ORDER BY commit_seq ASC
            LIMIT 1;
            """,
            idempotency_key,
        )
        if truth_row:
            if (
                truth_row["resident_id"] != resident_id
                or truth_row["operation_type"] != "CREATE"
                or truth_row["slot_start"] != slot_start
                or truth_row["slot_end"] != slot_end
            ):
                raise HTTPException(
                    status_code=409,
                    detail="Idempotency key was already used for a different booking request",
                )
            previous_metadata = truth_row["metadata_json"]
            if isinstance(previous_metadata, str):
                previous_metadata = json.loads(previous_metadata)
            if (
                clinic_doctor_name
                and isinstance(previous_metadata, dict)
                and previous_metadata.get("clinic_doctor") != clinic_doctor_name
            ):
                raise HTTPException(
                    status_code=409,
                    detail="Idempotency key was already used for a different clinic doctor",
                )
            existing = await conn.fetchrow(
                "SELECT * FROM simulator_appointments WHERE id = $1;",
                truth_row["resource_id"],
            )
            if existing:
                if existing["service_type"] != service_type:
                    raise HTTPException(
                        status_code=409,
                        detail="Idempotency key was already used for a different service type",
                    )
                return JSONResponse(
                    status_code=200,
                    content={
                        "appointment_id": str(existing["id"]),
                        "provider_booking_id": str(existing["provider_booking_id"]),
                        "resident_id": str(existing["resident_id"]),
                        "status": existing["status"],
                        "contractor_id": str(existing["contractor_id"]),
                        "slot_start": existing["slot_start"].isoformat(),
                        "slot_end": existing["slot_end"].isoformat(),
                        "service_type": existing["service_type"],
                        "committed_at": truth_row["committed_at"].isoformat(),
                        "idempotent_replay": True,
                    },
                )

    # 2. Check slot conflict fault or natural conflict
    if faults.get_fault("CONCURRENT_SLOT_CONFLICT"):
        raise HTTPException(status_code=409, detail="Slot conflict: slot already booked")

    # Commit the resource and append-only truth record atomically.
    apt_id = uuid4()
    try:
        async with conn.transaction():
            await conn.execute(
                """
                INSERT INTO simulator_appointments (
                    id, provider_booking_id, resident_id, contractor_id, service_type,
                    slot_start, slot_end, status, last_idempotency_key
                )
                VALUES ($1, $1, $2, $3, $4, $5, $6, 'CONFIRMED', $7);
                """,
                apt_id,
                resident_id,
                assigned_provider_id,
                service_type,
                slot_start,
                slot_end,
                idempotency_key,
            )
            if clinic_doctor:
                existing_open_slot = await conn.fetchrow(
                    """
                    SELECT id
                    FROM clinic_time_slots
                    WHERE doctor_id = $1
                      AND slot_start = $2
                      AND slot_end = $3
                      AND status = 'open'
                    FOR UPDATE;
                    """,
                    clinic_doctor["id"],
                    slot_start,
                    slot_end,
                )
                patient_is_urdu = any(
                    "\u0600" <= char <= "\u06ff" for char in clinic_patient_name
                )
                if existing_open_slot:
                    await conn.execute(
                        """
                        UPDATE clinic_time_slots
                        SET patient_name = $1, patient_name_is_urdu = $2, intent = $3,
                            status = 'failed', pending_status = 'verified',
                            call_id = $4, source = 'VOICE',
                            provider_booking_id = $5, lock_version = lock_version + 1,
                            updated_at = clock_timestamp()
                        WHERE id = $6;
                        """,
                        clinic_patient_name,
                        patient_is_urdu,
                        clinic_intent,
                        req.get("call_id"),
                        apt_id,
                        existing_open_slot["id"],
                    )
                else:
                    await conn.execute(
                        """
                        INSERT INTO clinic_time_slots (
                            id, doctor_id, slot_start, slot_end, patient_name,
                            patient_name_is_urdu, intent, status, pending_status, call_id, source,
                            provider_booking_id
                        )
                        VALUES ($1, $2, $3, $4, $5, $6, $7, 'failed', 'verified', $8, 'VOICE', $9);
                        """,
                        f"VOICE-{apt_id}",
                        clinic_doctor["id"],
                        slot_start,
                        slot_end,
                        clinic_patient_name,
                        patient_is_urdu,
                        clinic_intent,
                        req.get("call_id"),
                        apt_id,
                    )
            committed_at = await conn.fetchval(
                """
                INSERT INTO simulator_truth_commits (
                    idempotency_key, operation_type, resource_id, resident_id,
                    provider_booking_id, contractor_id, slot_start, slot_end, status, metadata_json
                )
                VALUES ($1, 'CREATE', $2, $3, $2, $4, $5, $6, 'COMMITTED', $7)
                RETURNING committed_at;
                """,
                idempotency_key,
                apt_id,
                resident_id,
                assigned_provider_id,
                slot_start,
                slot_end,
                json.dumps(
                    {
                        "service_type": service_type,
                        "clinic_doctor": clinic_doctor_name or None,
                        "patient_name": clinic_patient_name if clinic_doctor else None,
                        "clinic_intent": clinic_intent if clinic_doctor else None,
                    }
                ),
            )
    except asyncpg.exceptions.ExclusionViolationError as exc:
        raise HTTPException(
            status_code=409,
            detail="The selected clinic slot overlaps an existing appointment",
        ) from exc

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
            "provider_booking_id": str(apt_id),
            "resident_id": str(resident_id),
            "status": "CONFIRMED",
            "contractor_id": str(assigned_provider_id),
            "slot_start": slot_start.isoformat(),
            "slot_end": slot_end.isoformat(),
            "service_type": service_type,
            "committed_at": committed_at.isoformat(),
        },
    )


@app.get("/api/v1/appointments/by-resident/{resident_id}")
async def lookup_resident_appointments(
    resident_id: str,
    conn: asyncpg.Connection = Depends(get_db_conn),  # noqa: B008
) -> list[dict[str, Any]]:
    """Return all currently active provider bookings owned by a resident."""
    rows = await conn.fetch(
        """
        SELECT provider_booking_id, resident_id, contractor_id, slot_start,
               slot_end, status, version, service_type
        FROM simulator_appointments
        WHERE resident_id = $1 AND status = 'CONFIRMED'
        ORDER BY created_at ASC, provider_booking_id ASC;
        """,
        UUID(resident_id),
    )
    return [
        {
            "provider_booking_id": str(row["provider_booking_id"]),
            "resident_id": str(row["resident_id"]),
            "contractor_id": str(row["contractor_id"]),
            "slot_start": row["slot_start"].isoformat(),
            "slot_end": row["slot_end"].isoformat(),
            "service_type": row["service_type"],
            "status": row["status"],
            "version": row["version"],
        }
        for row in rows
    ]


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
            "provider_booking_id": str(row["provider_booking_id"]),
            "resident_id": str(row["resident_id"]),
            "status": row["status"],
            "contractor_id": str(row["contractor_id"]),
            "slot_start": row["slot_start"].isoformat(),
            "slot_end": row["slot_end"].isoformat(),
            "service_type": row["service_type"],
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
        """
        SELECT resource_id, resident_id, provider_booking_id, committed_at
        FROM simulator_truth_commits
        WHERE idempotency_key = $1
        ORDER BY commit_seq DESC
        LIMIT 1;
        """,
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
            "provider_booking_id": str(row["provider_booking_id"]),
            "resident_id": str(row["resident_id"]),
            "status": row["status"],
            "contractor_id": str(row["contractor_id"]),
            "slot_start": row["slot_start"].isoformat(),
            "slot_end": row["slot_end"].isoformat(),
            "version": row["version"],
            "committed_at": truth_row["committed_at"].isoformat(),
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
    resident_id = UUID(req["resident_id"])

    row = await conn.fetchrow(
        "SELECT * FROM simulator_appointments WHERE id = $1;",
        UUID(appointment_id),
    )
    if not row:
        raise HTTPException(status_code=404, detail="Appointment not found")
    if row["resident_id"] != resident_id:
        raise HTTPException(status_code=404, detail="Appointment not found for resident")

    if config.supports_idempotency:
        previous = await conn.fetchrow(
            """
            SELECT operation_type, resident_id, resource_id, slot_start, slot_end, committed_at
            FROM simulator_truth_commits
            WHERE idempotency_key = $1
            ORDER BY commit_seq ASC
            LIMIT 1;
            """,
            idempotency_key,
        )
        if previous:
            if (
                previous["operation_type"] != "RESCHEDULE"
                or previous["resident_id"] != resident_id
                or previous["resource_id"] != row["id"]
                or previous["slot_start"] != new_start
                or previous["slot_end"] != new_end
            ):
                raise HTTPException(status_code=409, detail="Idempotency key request mismatch")
            return JSONResponse(
                status_code=200,
                content={
                    "appointment_id": appointment_id,
                    "provider_booking_id": str(row["provider_booking_id"]),
                    "resident_id": str(resident_id),
                    "status": row["status"],
                    "slot_start": row["slot_start"].isoformat(),
                    "slot_end": row["slot_end"].isoformat(),
                    "committed_at": previous["committed_at"].isoformat(),
                    "idempotent_replay": True,
                },
            )

    try:
        async with conn.transaction():
            await conn.execute(
                """
                UPDATE simulator_appointments
                SET slot_start = $1, slot_end = $2, status = 'CONFIRMED',
                    version = version + 1, last_idempotency_key = $3,
                    updated_at = clock_timestamp()
                WHERE id = $4;
                """,
                new_start,
                new_end,
                idempotency_key,
                UUID(appointment_id),
            )
            await conn.execute(
                """
                UPDATE clinic_time_slots
                SET slot_start = $1, slot_end = $2, status = 'failed',
                    pending_status = 'recovered',
                    lock_version = lock_version + 1, updated_at = clock_timestamp()
                WHERE provider_booking_id = $3;
                """,
                new_start,
                new_end,
                UUID(appointment_id),
            )
            committed_at = await conn.fetchval(
                """
                INSERT INTO simulator_truth_commits (
                    idempotency_key, operation_type, resource_id, resident_id,
                    provider_booking_id, contractor_id, slot_start, slot_end, status
                )
                VALUES ($1, 'RESCHEDULE', $2, $3, $2, $4, $5, $6, 'RESCHEDULED')
                RETURNING committed_at;
                """,
                idempotency_key,
                UUID(appointment_id),
                resident_id,
                row["contractor_id"],
                new_start,
                new_end,
            )
    except asyncpg.exceptions.ExclusionViolationError as exc:
        raise HTTPException(
            status_code=409,
            detail="The selected clinic slot overlaps an existing appointment",
        ) from exc

    return JSONResponse(
        status_code=200,
        content={
            "appointment_id": appointment_id,
            "provider_booking_id": str(row["provider_booking_id"]),
            "resident_id": str(resident_id),
            "status": "CONFIRMED",
            "slot_start": new_start.isoformat(),
            "slot_end": new_end.isoformat(),
            "committed_at": committed_at.isoformat(),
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
    resident_id = UUID(req["resident_id"])
    row = await conn.fetchrow(
        "SELECT * FROM simulator_appointments WHERE id = $1;",
        UUID(appointment_id),
    )
    if not row:
        raise HTTPException(status_code=404, detail="Appointment not found")
    if row["resident_id"] != resident_id:
        raise HTTPException(status_code=404, detail="Appointment not found for resident")

    if config.supports_idempotency:
        previous = await conn.fetchrow(
            """
            SELECT operation_type, resident_id, resource_id, committed_at
            FROM simulator_truth_commits
            WHERE idempotency_key = $1
            ORDER BY commit_seq ASC
            LIMIT 1;
            """,
            idempotency_key,
        )
        if previous:
            if (
                previous["operation_type"] != "CANCEL"
                or previous["resident_id"] != resident_id
                or previous["resource_id"] != row["id"]
            ):
                raise HTTPException(status_code=409, detail="Idempotency key request mismatch")
            return JSONResponse(
                status_code=200,
                content={
                    "appointment_id": appointment_id,
                    "provider_booking_id": str(row["provider_booking_id"]),
                    "resident_id": str(resident_id),
                    "status": row["status"],
                    "committed_at": previous["committed_at"].isoformat(),
                    "idempotent_replay": True,
                },
            )

    async with conn.transaction():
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
        await conn.execute(
            """
            UPDATE clinic_time_slots
            SET status = 'failed', pending_status = NULL,
                lock_version = lock_version + 1,
                updated_at = clock_timestamp()
            WHERE provider_booking_id = $1;
            """,
            UUID(appointment_id),
        )
        committed_at = await conn.fetchval(
            """
            INSERT INTO simulator_truth_commits (
                idempotency_key, operation_type, resource_id, resident_id,
                provider_booking_id, contractor_id, slot_start, slot_end, status
            )
            VALUES ($1, 'CANCEL', $2, $3, $2, $4, $5, $6, 'CANCELLED')
            RETURNING committed_at;
            """,
            idempotency_key,
            UUID(appointment_id),
            resident_id,
            row["contractor_id"],
            row["slot_start"],
            row["slot_end"],
        )

    return JSONResponse(
        status_code=200,
        content={
            "appointment_id": appointment_id,
            "provider_booking_id": str(row["provider_booking_id"]),
            "resident_id": str(resident_id),
            "status": "CANCELLED",
            "committed_at": committed_at.isoformat(),
        },
    )
