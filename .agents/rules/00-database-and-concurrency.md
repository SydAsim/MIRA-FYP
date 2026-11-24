---
trigger: glob
globs: "**/*.py, **/*.sql, **/migrations/**, **/database/**"
description: "Enforce PostgreSQL durability, deterministic lock ordering, orthogonal operation states, Redis non-authority, and RFC 9457 error contracts."
---

# Database, Concurrency & Backend Execution Rules

1. **Deterministic Lock Order:** Whenever locking multiple rows in a PostgreSQL transaction, always acquire `FOR UPDATE` locks in this exact order to prevent deadlocks:
   `workflows` -> `operations` -> domain resource (`maintenance_tickets` / `appointments`) -> `claim_permits` / `repair_obligations`.
2. **Never Hold Locks Across I/O:** Never hold a PostgreSQL transaction or row lock while calling an LLM, STT/TTS service, LiveKit API, or external provider HTTP endpoint.
3. **Orthogonal Operation Dimensions:** Never collapse operation state into a single linear enum. Persist and evaluate all four dimensions independently:
   - `processing_phase`: `DRAFT`, `READY`, `DISPATCH_RECORDED`, `RESPONSE_RECEIVED`, `VERIFYING`, `RECONCILING`, `COMPENSATING`, `TERMINAL`
   - `effect_knowledge`: `NOT_ATTEMPTED`, `ABSENT`, `PRESENT`, `PARTIAL`, `UNKNOWN`, `COMPENSATED`
   - `applicability`: `CURRENT`, `SUPERSEDED`, `REUSABLE`, `INCOMPATIBLE`
   - `speech_eligibility`: `BLOCKED`, `PROGRESS_ONLY`, `CLAIM_PERMITTED`, `REPAIR_REQUIRED`
4. **Dispatch Marker Before Send:** Persist `DISPATCH_RECORDED` and an `operation_attempts` row and **commit** before executing any outbound provider request.
5. **Appointment Integrity:** Store timestamps in UTC (`timestamptz`) alongside the original IANA timezone string (e.g., `Asia/Karachi`). Enforce non-overlapping active slots via PostgreSQL GiST exclusion constraint (`WHERE status IN ('HELD', 'CONFIRMED')`) and optimistic `lock_version` checks (`expected_resource_version`).
6. **Durable Worker Leasing:** Claim background jobs exclusively via PostgreSQL `FOR UPDATE SKIP LOCKED` with `lease_owner` and `lease_until`.
7. **Redis Non-Authority:** Redis may hold only TTL session routes, turn scratch state, rate limits, short availability hints (with `source_version`), and pub/sub wakeups. Any code path must continue functioning cleanly if Redis is down or flushed.
8. **RFC 9457 Problem Details:** Return structured RFC 9457 JSON errors (`type`, `title`, `status`, `detail`, `instance`, `trace_id`, `retryable`) for all 4xx/5xx responses, returning `409 Conflict` on stale `expected_intent_revision` or `expected_resource_version`. Never leak stack traces, prompts, or secrets.
9. **Structured Logging:** Emit UTC JSON logs via `structlog` including applicable context IDs: `trace_id`, `call_id`, `workflow_id`, `intent_revision`, `operation_id`, `attempt_id`, `receipt_id`, `claim_permit_id`, `audio_segment_id`, `repair_obligation_id`.
