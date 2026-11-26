"""Additive migration for resident notes and scoped preferences (S10).

Revision ID: 003_notes_table
Revises: 002_playback_spans
Create Date: 2026-11-26 20:00:00
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "003_notes_table"
down_revision: str | None = "002_playback_spans"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS resident_notes (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        resident_id UUID NOT NULL REFERENCES residents(id) ON DELETE CASCADE,
        category VARCHAR(64) NOT NULL CHECK (category IN (
            'scheduling_preference', 'access_instruction', 'maintenance_context',
            'communication_preference', 'follow_up'
        )),
        provenance VARCHAR(64) NOT NULL CHECK (provenance IN ('HUMAN', 'CALL_EXTRACTED', 'SYSTEM')),
        content TEXT NOT NULL,
        utterance_span VARCHAR(255),
        superseded_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    );
    """
]

DOWNGRADE_STATEMENTS = ["DROP TABLE IF EXISTS resident_notes CASCADE;"]


def upgrade() -> None:
    for stmt in UPGRADE_STATEMENTS:
        op.execute(stmt.strip())


def downgrade() -> None:
    for stmt in DOWNGRADE_STATEMENTS:
        op.execute(stmt.strip())
