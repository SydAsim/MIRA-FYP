"""Add resident/provider booking ownership and idempotent utterance ingestion.

Revision ID: 004_provider_booking_ownership
Revises: 003_notes_table
Create Date: 2026-11-27
"""

from collections.abc import Sequence

from alembic import op

revision: str = "004_provider_booking_ownership"
down_revision: str | None = "003_notes_table"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE_STATEMENTS = [
    """
    ALTER TABLE appointments
        ADD COLUMN IF NOT EXISTS provider_booking_id UUID;
    """,
    """
    CREATE UNIQUE INDEX IF NOT EXISTS uq_appointments_provider_booking_id
        ON appointments (provider_booking_id)
        WHERE provider_booking_id IS NOT NULL;
    """,
    """
    ALTER TABLE operations
        ADD COLUMN IF NOT EXISTS target_appointment_id UUID
        REFERENCES appointments(id) ON DELETE RESTRICT;
    """,
    """
    CREATE UNIQUE INDEX IF NOT EXISTS uq_operations_active_target_appointment
        ON operations (target_appointment_id)
        WHERE target_appointment_id IS NOT NULL
          AND processing_phase <> 'TERMINAL';
    """,
    """
    ALTER TABLE utterances
        ADD COLUMN IF NOT EXISTS provider_event_id VARCHAR(255);
    """,
    """
    CREATE UNIQUE INDEX IF NOT EXISTS uq_utterances_call_provider_event
        ON utterances (call_session_id, provider_event_id)
        WHERE provider_event_id IS NOT NULL;
    """,
]

DOWNGRADE_STATEMENTS = [
    "DROP INDEX IF EXISTS uq_utterances_call_provider_event;",
    "ALTER TABLE utterances DROP COLUMN IF EXISTS provider_event_id;",
    "DROP INDEX IF EXISTS uq_operations_active_target_appointment;",
    "ALTER TABLE operations DROP COLUMN IF EXISTS target_appointment_id;",
    "DROP INDEX IF EXISTS uq_appointments_provider_booking_id;",
    "ALTER TABLE appointments DROP COLUMN IF EXISTS provider_booking_id;",
]


def upgrade() -> None:
    for stmt in UPGRADE_STATEMENTS:
        op.execute(stmt.strip())


def downgrade() -> None:
    for stmt in DOWNGRADE_STATEMENTS:
        op.execute(stmt.strip())
