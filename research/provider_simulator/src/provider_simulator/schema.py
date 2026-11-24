"""Database schema definition and initialization for simulator-postgres."""

import asyncpg

CREATE_SIMULATOR_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS simulator_truth_commits (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    commit_seq BIGSERIAL UNIQUE,
    idempotency_key VARCHAR(255) NOT NULL,
    operation_type VARCHAR(64) NOT NULL CHECK (operation_type IN ('CREATE', 'RESCHEDULE', 'CANCEL', 'COMPENSATE')),
    resource_id UUID NOT NULL,
    contractor_id UUID NOT NULL,
    slot_start TIMESTAMPTZ NOT NULL,
    slot_end TIMESTAMPTZ NOT NULL,
    status VARCHAR(64) NOT NULL CHECK (status IN ('COMMITTED', 'CANCELLED', 'RESCHEDULED')),
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    committed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE IF NOT EXISTS simulator_appointments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    contractor_id UUID NOT NULL,
    slot_start TIMESTAMPTZ NOT NULL,
    slot_end TIMESTAMPTZ NOT NULL,
    status VARCHAR(64) NOT NULL CHECK (status IN ('CONFIRMED', 'CANCELLED', 'RESCHEDULED')),
    last_idempotency_key VARCHAR(255) NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
"""


async def init_simulator_db(conn: asyncpg.Connection) -> None:
    """Initialize append-only commit truth log and appointment tables."""
    await conn.execute(CREATE_SIMULATOR_TABLES_SQL)


async def reset_simulator_db(conn: asyncpg.Connection) -> None:
    """Truncate simulator tables between scenarios."""
    await conn.execute("TRUNCATE simulator_truth_commits, simulator_appointments CASCADE;")
