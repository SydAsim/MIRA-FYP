# Phase 1 Completion Report: Domain, Schema & Local Deterministic Transaction

**Timestamp:** 2026-11-25T01:51:00+05:00  
**Status:** PASS  
**Phase:** Phase 1 (Domain, Schema & Local Deterministic Transaction)

---

## 1. Scope Implemented & Files Changed

### Initial Alembic Migration (`001_initial_schema`)
- `database/migrations/versions/001_initial_schema.py`:
  - Enables `CREATE EXTENSION IF NOT EXISTS btree_gist;`.
  - Creates all **30 tables** across 9 bounded functional groups:
    1. **Identity & Calls (5):** `actors`, `residents`, `properties`, `call_sessions`, `utterances`
    2. **Intent (2):** `workflows`, `intent_revisions` (`UNIQUE (workflow_id, revision_no)`)
    3. **Execution (4):** `operations` (`UNIQUE (idempotency_key)`), `operation_attempts`, `effect_ledger`, `reconciliation_jobs`
    4. **Domain (2):** `maintenance_tickets`, `appointments` (`lock_version`, `timestamptz`, `iana_timezone`, and GiST exclusion constraint `exclude_overlapping_active_appointments`)
    5. **Evidence (2):** `verification_receipts`, `evidence_items`
    6. **Speech (5):** `claims`, `claim_permits`, `audio_segments`, `playback_events`, `repair_obligations`
    7. **Handoff (1):** `handoffs`
    8. **Events (3):** `workflow_events` (`UNIQUE (workflow_id, workflow_sequence)`), `outbox`, `inbox_deliveries` (`PRIMARY KEY (consumer, event_id)`)
    9. **Research (6):** `evaluation_runs`, `scenario_cases`, `executions`, `fault_occurrences`, `oracle_results`, `metrics`

### Pure Python Domain Layer (`packages/domain`)
- Zero external framework imports (no FastAPI, SQLAlchemy, LiveKit, Redis, or LLM SDKs).
- `packages/domain/src/domain/enums.py`:
  - Orthogonal operation states: `ProcessingPhase`, `EffectKnowledge`, `Applicability`, `SpeechEligibility`.
  - Intent change categories: `IntentChangeCategory` (`INITIAL`, `PARAMETER_CORRECTION`, `REPLACEMENT`, `RETRACTION`, `ADDITIVE_COMPATIBLE`, `CONFLICTING_CHANGE`, `UNRELATED`).
  - Domain statuses: `AppointmentStatus`, `TicketStatus`, `TicketPriority`, `VerificationResult`, `ClaimType`, `ClaimPermitState`, `OutboxDestination`.
- `packages/domain/src/domain/models.py`:
  - Pure dataclasses: `Workflow`, `IntentRevision`, `Operation`, `MaintenanceTicket`, `Appointment`, `VerificationReceipt`, `EvidenceItem`.
- `packages/domain/src/domain/state_machines.py`:
  - Deterministic state machine transition rules:
    - `can_transition_processing_phase()`
    - `can_transition_effect_knowledge()`
    - `validate_operation_transition()` (enforcing Invariant 3 and Invariant 6 speech safety)
    - `classify_intent_change()`

### Deterministic Seed Fixtures (`database/seeds/`)
- `database/seeds/fixtures.py`: Pre-seeded synthetic `Actor` (Ahmad Khan), `Resident` (Apartment 4B, Gulberg Heights), `Property` (`Asia/Karachi`), `Contractor` resource (`00000000-0000-0000-0000-000000000099`), and `MaintenanceTicket` (Leaking Under-Sink Pipe).

### Transactional Command Handlers & RFC 9457 Errors (`apps/api_controller`)
- `apps/api_controller/src/api_controller/errors.py`:
  - RFC 9457 compliant problem detail exceptions: `StaleIntentRevisionConflict` (409), `StaleResourceVersionConflict` (409), `IdempotencyConflict` (409).
- `apps/api_controller/src/api_controller/commands.py`:
  - Explicit `if not conn.is_in_transaction(): raise RuntimeError(...)` guard on all 4 transactional handlers (`create_call`, `accept_intent_revision`, `prepare_operation`, `commit_local_appointment`).
  - `create_call`: Transactional initialization of `call_sessions` and `workflows`.
  - `accept_intent_revision`: Enforces deterministic lock order `workflows FOR UPDATE`, checks `expected_intent_revision`, increments revision, terminates/supersedes obsolete operations, invalidates older claim permits, and records `workflow_events` + `outbox` (`OutboxDestination.INTERNAL_TIMELINE`).
  - `prepare_operation`: Creates stable operation identity and checks idempotency key / request hash conflicts.
  - `commit_local_appointment`: Strict lock ordering (`workflows -> operations -> appointments`), enforces `applicability == 'CURRENT'` and non-`TERMINAL` preconditions, checks optimistic resource `lock_version`, records before/after state in `effect_ledger`, advances operation to `TERMINAL` / `PRESENT` / `CURRENT` / `CLAIM_PERMITTED`, and emits outbox events.

### Automated Real PostgreSQL Integration Tests
- `tests/integration/test_phase1_postgres.py`: Runs against real PostgreSQL container (`localhost:15432/mira_db`).
- `tests/unit/test_domain_state_machines.py`: Validates pure domain models and transition invariants.

---

## 2. Migrations Added
- `001_initial_schema.py`: Initial additive schema migration creating `btree_gist` extension and all 30 tables.

---

## 3. Invariants Enforced in Phase 1

| Invariant | Implementation Mechanism |
| :--- | :--- |
| **Invariant 1: Accepted intent is durable** | `accept_intent_revision` commits `intent_revisions` inside a PostgreSQL transaction before operations can execute against it. |
| **Invariant 2: Stable logical operation identity** | Operations bound to stable `operation_id`, `idempotency_key`, and `request_hash`. Reusing key with different hash raises RFC 9457 409 Conflict. |
| **Invariant 3: Unknown is not failure** | `effect_knowledge` state transitions allow `UNKNOWN` without marking `TERMINAL` or `FAILED`. |
| **Invariant 6: Speech requires a claim permit** | `validate_operation_transition` prevents `CLAIM_PERMITTED` if effect is not `PRESENT`/`COMPENSATED` or if applicability is `SUPERSEDED`. |
| **Invariant 9: PostgreSQL owns correctness** | All locks, state transitions, constraints, and audit logs execute directly on PostgreSQL. |
| **Invariant 11: Model proposes; code authorizes** | Domain commands accept candidate inputs and execute deterministic authorization and version checks. |
| **Rule 00.1: Deterministic Lock Order** | `commit_local_appointment` locks in exact order: `workflows -> operations -> appointments`. |
| **Rule 00.3: Orthogonal Operation Dimensions** | `operations` table persists all four dimensions separately (`processing_phase`, `effect_knowledge`, `applicability`, `speech_eligibility`). |
| **Rule 00.5: Appointment Integrity** | GiST exclusion constraint `exclude_overlapping_active_appointments` on `appointments` using `btree_gist`. |
| **Rule 00.8: RFC 9457 Problem Details** | Returns structured JSON with `type`, `title`, `status`, `detail`, `instance`, `trace_id`, and `retryable`. |

---

## 4. Exact Commands Executed & Pass/Fail Counts

```text
1. python -m alembic upgrade head
   Result: PASS (Successfully applied 001_initial_schema on mira-postgres)

2. python -m ruff check .
   Result: PASS (All checks passed! 55 files inspected)

3. python -m ruff format --check .
   Result: PASS (55 files already formatted)

4. python -m mypy --strict packages/ apps/ research/ database/ tests/
   Result: PASS (Success: no issues found in 37 source files)

5. python -m pytest tests/ -v
   Result: PASS (21 passed, 0 failed in 9.13s)
   - tests/contract/test_contracts_sanity.py: 2 passed
   - tests/e2e/test_web_sanity.py: 1 passed
   - tests/integration/test_db_sanity.py: 3 passed
   - tests/integration/test_phase1_postgres.py: 7 passed
     * test_all_30_tables_exist: PASSED
     * test_concurrent_revision_acceptance_serializes_and_rejects_stale: PASSED
     * test_overlapping_active_appointments_rejected_by_gist_exclusion: PASSED
     * test_accept_revision_2_marks_uncommitted_revision_1_terminal_superseded: PASSED
     * test_reschedule_preserves_full_auditable_history: PASSED
     * test_command_handlers_require_active_transaction: PASSED
     * test_commit_local_appointment_rejects_superseded_and_terminal_operations: PASSED
   - tests/unit/test_domain_state_machines.py: 6 passed
   - tests/unit/test_sanity.py: 2 passed
```

---

## 5. Trace Evidence

### Successful Trace: Monotonic Reschedule with Full Auditable History
```json
// Intent Revision 1: 3 PM requested
{
  "workflow_sequence": 1,
  "event_type": "INTENT_REVISION_ACCEPTED",
  "intent_revision": 1,
  "payload": {"intent_type": "BOOK_APPOINTMENT", "parameters": {"slot_start": "2026-09-24T15:00:00+05:00"}}
}

// Intent Revision 2: Caller corrects to 4 PM
{
  "workflow_sequence": 2,
  "event_type": "INTENT_REVISION_ACCEPTED",
  "intent_revision": 2,
  "payload": {"intent_type": "RESCHEDULE_APPOINTMENT", "parameters": {"slot_start": "2026-09-24T16:00:00+05:00"}}
}

// Effect Ledger entry capturing auditable mutation:
{
  "entity_type": "APPOINTMENT",
  "effect_action": "MODIFIED",
  "before_state": {
    "slot_start": "2026-09-24T15:00:00+00:00",
    "slot_end": "2026-09-24T15:30:00+00:00",
    "status": "CONFIRMED",
    "lock_version": 1
  },
  "after_state": {
    "slot_start": "2026-09-24T16:00:00+00:00",
    "slot_end": "2026-09-24T16:30:00+00:00",
    "status": "CONFIRMED",
    "lock_version": 2
  }
}

// Event 3: Local appointment committed
{
  "workflow_sequence": 3,
  "event_type": "APPOINTMENT_COMMITTED",
  "intent_revision": 2,
  "operation_id": "0676a59d-6490-48a0-bbba-c3e32e82f505"
}
```

### Expected Failure Trace 1: Concurrent Revision Conflict (`409 Conflict`)
```json
// Competitor task attempting revision 1 -> 2 with stale expected_intent_revision = 1:
{
  "type": "https://mira.agent/problems/stale-intent-revision",
  "title": "Stale intent revision",
  "status": 409,
  "detail": "Expected revision 1 but revision 2 is current.",
  "instance": "/v1/workflows/21575ca2-2619-482a-a536-1e0e854fa67c/revisions",
  "trace_id": "trace-default",
  "retryable": false,
  "current_revision": 2
}
```

### Expected Failure Trace 2: PostgreSQL GiST Exclusion Violation
```text
asyncpg.exceptions.ExclusionViolationError: conflicting key value violates exclusion constraint "exclude_overlapping_active_appointments"
DETAIL: Key (contractor_id, tstzrange(slot_start, slot_end))=(00000000-0000-0000-0000-000000000099, ["2026-09-24 15:15:00+00","2026-09-24 15:45:00+00")) conflicts with existing key (contractor_id, tstzrange(slot_start, slot_end))=(00000000-0000-0000-0000-000000000099, ["2026-09-24 15:00:00+00","2026-09-24 15:30:00+00"])).
```

---

## 6. Known Limitations & Deferred Work
- External booking provider HTTP adapter, dispatch recorder before send, named fault barriers (P0–P9), and `durable_worker` recovery loops are deferred to **Phase 2**.
- Deterministic speech claim permits and receipt evaluation templates are deferred to **Phase 3**.
- LiveKit streaming audio processing and playback ACKs are deferred to **Phase 4**.
- Next.js UI integration is deferred to **Phase 5**.
