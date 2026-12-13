"""Database schema definition and initialization for simulator-postgres."""

from datetime import date, datetime, time, timedelta
from uuid import NAMESPACE_URL, UUID, uuid5
from zoneinfo import ZoneInfo

import asyncpg

CLINIC_DOCTOR_SEEDS = (
    ("Dr. Tariq Mehmood", "Cardiology"),
    ("Dr. Nadia Raza", "Dermatology"),
    ("Dr. Kamran Siddiq", "Orthopedics"),
    ("Dr. Sadia Anwar", "Pediatrics"),
    ("Dr. Mahnoor Ali", "Physiotherapy"),
    ("Pathology Desk", "Pathology"),
    ("Dr. Fahad Qureshi", "Dentistry"),
)

ClinicSlotSeed = tuple[str, str, float, int, str, str, str, str, str | None]

CLINIC_SLOT_SEEDS: tuple[ClinicSlotSeed, ...] = (
    ("SLOT-261123-14", "2026-11-23", 14.0, 60, "Dr. Nadia Raza", "Bilal Ahmad", "Dermatology initial visit", "verified", "CALL-8475"),
    ("SLOT-261123-11", "2026-11-23", 11.0, 60, "Dr. Tariq Mehmood", "Open reception slot", "Available for booking", "open", None),
    ("SLOT-261124-10", "2026-11-24", 10.0, 60, "Dr. Sadia Anwar", "زینب فاطمہ", "Pediatric vaccination", "recovered", "CALL-8479"),
    ("SLOT-261124-14", "2026-11-24", 14.0, 60, "Dr. Kamran Siddiq", "Open reception slot", "Available for booking", "open", None),
    ("SLOT-261125-09", "2026-11-25", 11.75, 45, "Dr. Fahad Qureshi", "عمر فاروق نیازی", "Dental scaling audit", "failed", "CALL-8483"),
    ("SLOT-261125-16", "2026-11-25", 16.0, 60, "Dr. Kamran Siddiq", "Open reception slot", "Available for booking", "open", None),
    ("SLOT-261126-11", "2026-11-26", 11.0, 60, "Dr. Nadia Raza", "Open reception slot", "Available for booking", "open", None),
    ("SLOT-261126-15", "2026-11-26", 15.0, 60, "Dr. Tariq Mehmood", "Zara Sheikh", "Cancelled & slot released", "open", "CALL-8486"),
    ("SLOT-261127-16", "2026-11-27", 16.0, 60, "Dr. Kamran Siddiq", "حاجی محمد اسماعیل بٹ", "Orthopedic consult", "verified", "CALL-8489"),
    ("SLOT-261127-13", "2026-11-27", 13.0, 60, "Dr. Nadia Raza", "Open reception slot", "Available for booking", "open", None),
    ("SLOT-261128-09", "2026-11-28", 9.0, 60, "Dr. Tariq Mehmood", "حاجی محمد اسماعیل بٹ", "Cardiology ECG & review", "verified", "CALL-8489"),
    ("SLOT-261128-10", "2026-11-28", 10.0, 60, "Dr. Sadia Anwar", "زینب فاطمہ", "Pediatric vaccination", "verified", "CALL-8479"),
    ("SLOT-261128-11", "2026-11-28", 11.5, 60, "Dr. Tariq Mehmood", "سید محمد عبد الرحمٰن قریشی", "Slot #412 recovered & confirmed", "recovered", "CALL-8492"),
    ("SLOT-261128-12", "2026-11-28", 12.0, 60, "Dr. Nadia Raza", "Open reception slot", "Available for booking", "open", None),
    ("SLOT-261128-14", "2026-11-28", 14.0, 60, "Pathology Desk", "Ayesha Siddiqui", "LIS timeout escalation hold", "failed", "CALL-8491"),
    ("SLOT-261128-15", "2026-11-28", 15.0, 60, "Dr. Mahnoor Ali", "Sanaullah Khan", "Physiotherapy session", "verified", "CALL-8490"),
    ("SLOT-261128-16", "2026-11-28", 16.0, 60, "Dr. Kamran Siddiq", "Open reception slot", "Available for booking", "open", None),
)

CREATE_SIMULATOR_TABLES_SQL = """
CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TABLE IF NOT EXISTS simulator_truth_commits (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    commit_seq BIGSERIAL UNIQUE,
    idempotency_key VARCHAR(255) NOT NULL,
    operation_type VARCHAR(64) NOT NULL CHECK (operation_type IN ('CREATE', 'RESCHEDULE', 'CANCEL', 'COMPENSATE')),
    resource_id UUID NOT NULL,
    resident_id UUID,
    provider_booking_id UUID,
    contractor_id UUID NOT NULL,
    slot_start TIMESTAMPTZ NOT NULL,
    slot_end TIMESTAMPTZ NOT NULL,
    status VARCHAR(64) NOT NULL CHECK (status IN ('COMMITTED', 'CANCELLED', 'RESCHEDULED')),
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    committed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE IF NOT EXISTS simulator_appointments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    provider_booking_id UUID NOT NULL UNIQUE,
    resident_id UUID,
    contractor_id UUID NOT NULL,
    service_type VARCHAR(64) NOT NULL DEFAULT 'PLUMBING',
    slot_start TIMESTAMPTZ NOT NULL,
    slot_end TIMESTAMPTZ NOT NULL,
    status VARCHAR(64) NOT NULL CHECK (status IN ('CONFIRMED', 'CANCELLED', 'RESCHEDULED')),
    last_idempotency_key VARCHAR(255) NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

ALTER TABLE simulator_appointments
    ADD COLUMN IF NOT EXISTS provider_booking_id UUID;
ALTER TABLE simulator_appointments
    ADD COLUMN IF NOT EXISTS resident_id UUID;
ALTER TABLE simulator_appointments
    ADD COLUMN IF NOT EXISTS service_type VARCHAR(64) NOT NULL DEFAULT 'PLUMBING';
UPDATE simulator_appointments
SET provider_booking_id = id
WHERE provider_booking_id IS NULL;
ALTER TABLE simulator_appointments
    ALTER COLUMN provider_booking_id SET NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_simulator_appointments_provider_booking_id
    ON simulator_appointments (provider_booking_id);

CREATE TABLE IF NOT EXISTS clinic_doctors (
    id UUID PRIMARY KEY,
    display_name VARCHAR(255) NOT NULL UNIQUE,
    specialty VARCHAR(128) NOT NULL,
    active BOOLEAN NOT NULL DEFAULT true
);

CREATE TABLE IF NOT EXISTS clinic_time_slots (
    id VARCHAR(64) PRIMARY KEY,
    doctor_id UUID NOT NULL REFERENCES clinic_doctors(id) ON DELETE RESTRICT,
    slot_start TIMESTAMPTZ NOT NULL,
    slot_end TIMESTAMPTZ NOT NULL,
    patient_name VARCHAR(255) NOT NULL,
    patient_name_is_urdu BOOLEAN NOT NULL DEFAULT false,
    intent TEXT NOT NULL,
    status VARCHAR(16) NOT NULL CHECK (status IN ('open', 'verified', 'recovered', 'failed')),
    pending_status VARCHAR(16) CHECK (pending_status IN ('verified', 'recovered')),
    call_id VARCHAR(128),
    source VARCHAR(16) NOT NULL DEFAULT 'RECEPTIONIST'
        CHECK (source IN ('SEED', 'RECEPTIONIST', 'VOICE')),
    provider_booking_id UUID UNIQUE
        REFERENCES simulator_appointments(provider_booking_id) ON DELETE SET NULL,
    lock_version INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT chk_clinic_slot_order CHECK (slot_end > slot_start),
    CONSTRAINT exclude_overlapping_clinic_slots EXCLUDE USING gist (
        doctor_id WITH =,
        tstzrange(slot_start, slot_end) WITH &&
    )
);
ALTER TABLE clinic_time_slots
    ADD COLUMN IF NOT EXISTS pending_status VARCHAR(16)
    CHECK (pending_status IN ('verified', 'recovered'));

ALTER TABLE simulator_truth_commits
    ADD COLUMN IF NOT EXISTS resident_id UUID;
ALTER TABLE simulator_truth_commits
    ADD COLUMN IF NOT EXISTS provider_booking_id UUID;
UPDATE simulator_truth_commits
SET provider_booking_id = resource_id
WHERE provider_booking_id IS NULL;
UPDATE simulator_truth_commits tc
SET resident_id = sa.resident_id
FROM simulator_appointments sa
WHERE tc.resource_id = sa.id AND tc.resident_id IS NULL;
"""


async def init_simulator_db(conn: asyncpg.Connection) -> None:
    """Initialize provider truth, appointment, and clinic schedule tables."""
    await conn.execute(CREATE_SIMULATOR_TABLES_SQL)
    await seed_default_clinic_schedule(conn)


async def reset_simulator_db(conn: asyncpg.Connection) -> None:
    """Reset simulator facts and restore the deterministic receptionist schedule."""
    await conn.execute("TRUNCATE simulator_truth_commits, simulator_appointments CASCADE;")
    await seed_default_clinic_schedule(conn)


async def seed_default_clinic_schedule(conn: asyncpg.Connection) -> None:
    """Seed deterministic doctors and clinic slots without overwriting live schedule rows."""
    doctor_ids: dict[str, UUID] = {}
    for display_name, specialty in CLINIC_DOCTOR_SEEDS:
        doctor_id = uuid5(NAMESPACE_URL, f"mira-clinic-doctor:{display_name}")
        doctor_ids[display_name] = doctor_id
        await conn.execute(
            """
            INSERT INTO clinic_doctors (id, display_name, specialty)
            VALUES ($1, $2, $3)
            ON CONFLICT (display_name) DO NOTHING;
            """,
            doctor_id,
            display_name,
            specialty,
        )

    karachi = ZoneInfo("Asia/Karachi")
    for slot in CLINIC_SLOT_SEEDS:
        (
            slot_id,
            date_iso,
            start_hour,
            duration_min,
            doctor_name,
            patient_name,
            intent,
            status,
            call_id,
        ) = slot
        hour = int(start_hour)
        minute = round((start_hour - hour) * 60)
        slot_start = datetime.combine(
            date.fromisoformat(date_iso),
            time(hour, minute),
            tzinfo=karachi,
        )
        slot_end = slot_start + timedelta(minutes=duration_min)
        await conn.execute(
            """
            INSERT INTO clinic_time_slots (
                id, doctor_id, slot_start, slot_end, patient_name,
                patient_name_is_urdu, intent, status, call_id, source
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, 'SEED')
            ON CONFLICT (id) DO NOTHING;
            """,
            slot_id,
            doctor_ids[doctor_name],
            slot_start,
            slot_end,
            patient_name,
            any("\u0600" <= char <= "\u06ff" for char in patient_name),
            intent,
            status,
            call_id,
        )
