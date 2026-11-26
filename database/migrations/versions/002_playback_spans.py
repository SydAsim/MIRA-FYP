"""Additive migration for playback exposure spans and idempotency deduplication.

Revision ID: 002_playback_spans
Revises: 001_initial_schema
Create Date: 2026-11-26 18:40:00
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "002_playback_spans"
down_revision: str | None = "001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE_STATEMENTS = [
    """
    ALTER TABLE playback_events
        ADD COLUMN IF NOT EXISTS event_id VARCHAR(128) UNIQUE,
        ADD COLUMN IF NOT EXISTS frame_index INTEGER,
        ADD COLUMN IF NOT EXISTS word_index INTEGER;
    """
]

DOWNGRADE_STATEMENTS = [
    """
    ALTER TABLE playback_events
        DROP COLUMN IF EXISTS word_index,
        DROP COLUMN IF EXISTS frame_index,
        DROP COLUMN IF EXISTS event_id;
    """
]


def upgrade() -> None:
    for stmt in UPGRADE_STATEMENTS:
        op.execute(stmt.strip())


def downgrade() -> None:
    for stmt in DOWNGRADE_STATEMENTS:
        op.execute(stmt.strip())
