"""Database schema definition and initialization for simulator-postgres."""

import asyncpg

CREATE_SIMULATOR_TABLES_SQL = """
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
    """Initialize append-only commit truth log and appointment tables."""
    await conn.execute(CREATE_SIMULATOR_TABLES_SQL)


async def reset_simulator_db(conn: asyncpg.Connection) -> None:
    """Truncate simulator tables between scenarios."""
    await conn.execute("TRUNCATE simulator_truth_commits, simulator_appointments CASCADE;")
