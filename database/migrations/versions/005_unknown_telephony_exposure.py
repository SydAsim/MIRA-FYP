"""Represent unknown telephony playback exposure conservatively.

Revision ID: 005_unknown_telephony_exposure
Revises: 004_provider_booking_ownership
Create Date: 2026-11-27
"""

from collections.abc import Sequence

from alembic import op

revision: str = "005_unknown_telephony_exposure"
down_revision: str | None = "004_provider_booking_ownership"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE playback_events
            ADD COLUMN IF NOT EXISTS exposure_unknown BOOLEAN NOT NULL DEFAULT false;
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE playback_events DROP COLUMN IF EXISTS exposure_unknown;")
