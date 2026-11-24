# ADR 0003: Redis as Ephemeral Disposable Cache and Non-Authoritative State

## Status
Accepted

## Context
Low-latency voice interactions benefit from fast pub/sub notifications, in-memory speech turn scratchpads, and real-time frontend timeline fanouts. However, treating in-memory datastores (such as Redis) as an authoritative source of truth leads to silent state loss upon failover, split-brain scenarios, and corrupted business recovery.

## Decision
We designate **Redis as strictly ephemeral and non-authoritative**:
1. Redis is placed in an optional Docker Compose profile (`--profile redis`). Core system execution, health checks, and database transactions must operate completely without Redis.
2. Redis may store only:
   - Pub/sub channel notifications (e.g. worker wakeup pings).
   - Rate limiting counters.
   - Non-authoritative slot availability hints (always carrying a `source_version`).
   - Ephemeral turn scratch state.
3. **Flushing or terminating Redis (`FLUSHALL`, container restart, network partition) must NEVER:**
   - Duplicate an external mutation.
   - Alter an accepted intent revision.
   - Validate or invalidate a claim permit.
   - Erase an active repair obligation.
4. Any Redis read that encounters a cache miss or disconnection must transparently fall back to PostgreSQL as the sole authoritative truth.

## Consequences
- **Positive:** System guarantees complete crash resilience; survives sudden Redis loss without business anomalies.
- **Positive:** Research harness can benchmark the core system in a zero-Redis configuration (`B0` baseline) with full deterministic reproducibility.
- **Negative:** Workflows cannot rely on Redis transactions (`MULTI`/`EXEC`) for business invariant enforcement.

## Invariants Enforced
- **Invariant 8:** Stale decisive audio creates durable repair persisting across browser disconnects and worker restarts.
- **Invariant 9:** PostgreSQL owns correctness; Redis is disposable.
- **Rule 00.7:** Redis non-authority.
