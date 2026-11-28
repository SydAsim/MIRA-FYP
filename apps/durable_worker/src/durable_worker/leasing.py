"""Durable worker leasing using PostgreSQL FOR UPDATE SKIP LOCKED (Rule 00.6)."""

from typing import Any
from uuid import UUID

import asyncpg


async def lease_next_job(
    conn: asyncpg.Connection,
    lease_owner: str,
    lease_duration_seconds: int = 30,
) -> dict[str, Any] | None:
    """Atomically claim the next due reconciliation job using single-statement FOR UPDATE SKIP LOCKED."""
    row = await conn.fetchrow(
        """
        UPDATE reconciliation_jobs
        SET status = 'RUNNING',
            lease_owner = $1,
            lease_until = clock_timestamp() + make_interval(secs => $2),
            updated_at = clock_timestamp()
        WHERE id = (
            SELECT id
            FROM reconciliation_jobs
            WHERE next_run_at <= clock_timestamp()
              AND (lease_until IS NULL OR lease_until < clock_timestamp())
              AND status IN ('PENDING', 'RUNNING')
            ORDER BY next_run_at ASC
            FOR UPDATE SKIP LOCKED
            LIMIT 1
        )
        RETURNING id, job_type, workflow_id, operation_id, retry_count, max_retries;
        """,
        lease_owner,
        float(lease_duration_seconds),
    )
    if not row:
        return None

    return {
        "id": row["id"],
        "job_type": row["job_type"],
        "workflow_id": row["workflow_id"],
        "operation_id": row["operation_id"],
        "retry_count": row["retry_count"],
        "max_retries": row["max_retries"],
    }


async def complete_job(conn: asyncpg.Connection, job_id: UUID) -> None:
    """Mark a leased job as successfully completed."""
    await conn.execute(
        """
        UPDATE reconciliation_jobs
        SET status = 'COMPLETED',
            lease_until = NULL,
            updated_at = clock_timestamp()
        WHERE id = $1;
        """,
        job_id,
    )


async def fail_or_retry_job(
    conn: asyncpg.Connection,
    job_id: UUID,
    retry_count: int,
    max_retries: int,
    retry_delay_seconds: float = 5.0,
) -> None:
    """Schedule job for retry or mark FAILED if max retries exceeded."""
    if retry_count + 1 >= max_retries:
        await conn.execute(
            """
            UPDATE reconciliation_jobs
            SET status = 'FAILED',
                lease_until = NULL,
                updated_at = clock_timestamp()
            WHERE id = $1;
            """,
            job_id,
        )
    else:
        await conn.execute(
            """
            UPDATE reconciliation_jobs
            SET status = 'PENDING',
                retry_count = retry_count + 1,
                lease_until = NULL,
                next_run_at = clock_timestamp() + make_interval(secs => $1),
                updated_at = clock_timestamp()
            WHERE id = $2;
            """,
            float(retry_delay_seconds),
            job_id,
        )
