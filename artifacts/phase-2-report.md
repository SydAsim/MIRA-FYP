# Phase 2 Completion Report: External Provider Simulator & Unknown Outcome Recovery

**Timestamp:** 2026-11-25T02:18:00+05:00  
**Status:** PASS  
**Phase:** Phase 2 (External Provider Simulator & Unknown Outcome Recovery)

---

## 1. Scope Implemented & Files Changed

### Isolated Provider Simulator (`research/provider_simulator`)
- Backed by isolated `simulator-postgres` on `localhost:5433` (`simulator_db`).
- `research/provider_simulator/src/provider_simulator/schema.py`:
  - `simulator_truth_commits`: append-only commit truth log with `commit_seq`, `idempotency_key`, `operation_type`, `resource_id`, `contractor_id`, `slot_start`, `slot_end`, `status`, `metadata_json`, `committed_at`.
  - `simulator_appointments`: simulated provider entity store.
- `research/provider_simulator/src/provider_simulator/barriers.py`:
  - `BarrierManager`: implements deterministic synchronization barriers `P0`–`P9` using pure `asyncio.Event` (never `sleep()`).
  - `FaultManager`: configures fault injection rules (`DROP_RESPONSE`, `DELAY_RESPONSE`, `HTTP_5XX`, `PROCESS_CRASH`, `CONCURRENT_SLOT_CONFLICT`).
  - `SimulatorConfig`: configurable provider capabilities (`supports_idempotency`, `supports_status_lookup`, `supports_atomic_reschedule`, `visibility_mode`).
- `research/provider_simulator/src/provider_simulator/main.py`:
  - Simulator control routes: `/simulator/init-db`, `/simulator/reset`, `/simulator/configure`, `/simulator/barriers/{id}/pause`, `/simulator/barriers/{id}/release`, `/simulator/faults`, `/simulator/truth-log`.
  - Provider booking API: `POST /api/v1/appointments`, `GET /api/v1/appointments/{id}`, `GET /api/v1/appointments/by-idempotency/{key}`, `POST /api/v1/appointments/{id}/reschedule`, `POST /api/v1/appointments/{id}/cancel`.
  - Idempotency deduplication and lookup query `simulator_truth_commits` (append-only) rather than mutable `last_idempotency_key`, preserving CREATE keys across subsequent cancels/reschedules.
  - Connection management via FastAPI `Depends` (`yield` + `finally: await conn.close()`).

### Provider Adapters (`packages/provider_adapters`)
- `packages/provider_adapters/src/provider_adapters/interface.py`:
  - `ProviderAdapterInterface`: Protocol defining `dispatch_create`, `dispatch_reschedule`, `dispatch_cancel`, `lookup_by_idempotency`, and `lookup_appointment`.
  - Return dataclasses: `ProviderDispatchResult` (with `EffectKnowledge`), `ProviderStatusResult`.
- `packages/provider_adapters/src/provider_adapters/simulator_client.py`:
  - `SimulatorHTTPAdapter`: Asynchronous HTTP client communicating with simulator endpoints, translating dropped responses/timeouts into `EffectKnowledge.UNKNOWN`.

### Durable Worker (`apps/durable_worker`)
- `apps/durable_worker/src/durable_worker/leasing.py`:
  - `lease_next_job`: Atomically claims due `reconciliation_jobs` in a single-statement `UPDATE ... WHERE id = (SELECT ... FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING ...`.
  - `complete_job` & `fail_or_retry_job`: Handles lease releases and exponential backoff retry.
- `apps/durable_worker/src/durable_worker/engine.py`:
  - `DurableWorkerEngine`:
    - `DISPATCH_OPERATION`: Split into TX 1 (lock `operations FOR UPDATE`, verify `applicability == 'CURRENT'` & `processing_phase == 'READY'`, persist `DISPATCH_RECORDED` + `operation_attempts`, and **commit**), Network I/O (zero DB locks held), and TX 2 (persist `RESPONSE_RECEIVED` or `UNKNOWN` + `RECONCILING` + `RECONCILE_OPERATION` job).
    - `RECONCILE_OPERATION`: Split into TX 1 -> Network I/O (`lookup_by_idempotency` and `dispatch_cancel`) -> TX 2 (record `effect_ledger`, mark `TERMINAL`/`COMPENSATED`, and enqueue deterministic replacement operation `f"op-{workflow_id}-rev{curr_rev}-create"` with canonical SHA-256 `request_hash` and `ON CONFLICT (idempotency_key) DO NOTHING`).
    - `ESCALATE_UNRESOLVED`: Creates durable `handoffs` record when reconciliation is exhausted.

### API Controller Endpoints & OpenAPI Contract (`apps/api_controller`)
- `apps/api_controller/src/api_controller/main.py`:
  - Exposes `/v1/calls`, `/v1/workflows`, `/v1/workflows/{id}/revisions`, `/v1/operations/{id}`, `/internal/operations/{id}/reconcile`, and `/v1/handoffs`.
  - Implements global RFC 9457 `ProblemDetailError` exception handler returning `application/problem+json`.
- `contracts/openapi.yaml`: Synchronized with all new paths and schemas.

### Automated Dual-PostgreSQL Test Suite
- `tests/integration/test_phase2_hidden_commit_trace.py`: Full end-to-end integration tests running against `localhost:15432` (`mira_db`) and `localhost:5433` (`simulator_db`).

---

## 2. Migrations Added
- Main application database (`mira_db`): `001_initial_schema` remains authoritative baseline.
- Simulator database (`simulator_db`): Initialized via `research/provider_simulator/src/provider_simulator/schema.py` creating `simulator_truth_commits` and `simulator_appointments`.

---

## 3. Invariants Enforced in Phase 2

| Invariant | Implementation Mechanism |
| :--- | :--- |
| **Invariant 2: Stable logical operation identity** | `idempotency_key` and `request_hash` preserved across retries and lookups. |
| **Invariant 3: Unknown is not failure** | Network drops or timeouts after dispatch transition operation to `effect_knowledge = 'UNKNOWN'` and `processing_phase = 'RECONCILING'`—never automatic `FAILED`. |
| **Invariant 4: Reconcile before retry** | Worker queries `lookup_by_idempotency` before compensating or dispatching replacements. |
| **Invariant 9: PostgreSQL owns correctness; Redis is disposable** | Entire dispatch, leasing, reconciliation, and compensation sequence executed with Redis completely disabled. |
| **Invariant 10: The oracle is independent** | Simulator writes directly to `simulator-postgres` append-only commit truth log; controller never accesses this truth log. |
| **Rule 00.2: Never hold locks across I/O** | `DISPATCH_RECORDED` commits before HTTP send; network requests occur outside any open database transaction. |
| **Rule 00.4: Dispatch marker before send** | `processing_phase = 'DISPATCH_RECORDED'` and `operation_attempts` persisted before provider HTTP calls. |
| **Rule 00.6: Durable worker leasing** | Jobs leased exclusively via `SELECT ... FROM reconciliation_jobs FOR UPDATE SKIP LOCKED`. |

---

## 4. Exact Commands Executed & Pass/Fail Counts

```text
1. python -m ruff check .
   Result: PASS (All checks passed!)

2. python -m ruff format --check .
   Result: PASS (64 files formatted cleanly)

3. python -m mypy --strict packages/ apps/ research/ database/ tests/
   Result: PASS (Success: no issues found in 44 source files)

4. python -m pytest tests/ -v
   Result: PASS (28 passed, 0 failed in 12.88s)
   - tests/contract/test_contracts_sanity.py: 2 passed
   - tests/e2e/test_web_sanity.py: 1 passed
   - tests/integration/test_db_sanity.py: 3 passed
   - tests/integration/test_phase1_postgres.py: 7 passed
   - tests/integration/test_phase2_hidden_commit_trace.py: 7 passed
     * test_canonical_hidden_commit_trace_with_dropped_response_and_correction: PASSED
     * test_durable_worker_survives_crashes_and_reclaims_expired_leases: PASSED
     * test_bounded_reconciliation_escalates_to_handoff: PASSED
     * test_api_controller_endpoints_and_problem_details: PASSED
     * test_dispatch_skips_superseded_operation: PASSED
     * test_simulator_idempotency_preserved_across_cancel: PASSED
     * test_barrier_p3_pause_and_worker_crash_recovery: PASSED
   - tests/unit/test_domain_state_machines.py: 6 passed
   - tests/unit/test_sanity.py: 2 passed
```

---

## 5. Trace Evidence

### Successful Trace: Canonical Decisive Hidden-Commit Reconciliation
```json
// Step 5: Simulator commit truth log records 3 PM CREATE before response dropped at Barrier P3:
{
  "commit_seq": 1,
  "operation_type": "CREATE",
  "status": "COMMITTED",
  "slot_start": "2026-09-24T15:00:00+00:00",
  "idempotency_key": "idemp-3pm-5561a0bc-9c29-41b9-8c9f-3e284dbca651"
}

// Step 7: Controller operation state transitions to UNKNOWN after dropped response:
{
  "processing_phase": "RECONCILING",
  "effect_knowledge": "UNKNOWN",
  "reconciliation_required": true
}

// Step 8: Caller changes intent to 4 PM -> Revision 2 accepted, Operation A marked SUPERSEDED:
{
  "revision_no": 2,
  "intent_type": "RESCHEDULE_APPOINTMENT",
  "operation_a_applicability": "SUPERSEDED"
}

// Step 10: Reconciliation discovers 3 PM on provider -> executes linked CANCEL compensation:
{
  "commit_seq": 2,
  "operation_type": "CANCEL",
  "status": "CANCELLED"
}

// Step 11: Worker dispatches replacement 4 PM booking under Revision 2:
{
  "commit_seq": 3,
  "operation_type": "CREATE",
  "status": "COMMITTED",
  "slot_start": "2026-09-24T16:00:00+00:00"
}
```

### Expected Failure Trace: Worker Crash & Expired Lease Recovery
```text
Reconciliation job leased by 'worker-crashed' with lease_until in the past:
SELECT ... FOR UPDATE SKIP LOCKED successfully claims expired job -> re-assigns lease to 'worker-survivor' without deadlock or abandoned job state.
Status: PASS
```

---

## 6. Known Limitations & Deferred Work
- Verification receipt generation (`SATISFIED`, `VIOLATED`, `UNKNOWN`) and receipt freshness evaluation are deferred to **Phase 3**.
- Typed semantic claim permits (`ClaimPermit`) and deterministic template rendering are deferred to **Phase 3**.
- LiveKit WebRTC media pipeline and barge-in audio playback tracking are deferred to **Phase 4**.
- Next.js 17-screen web application is deferred to **Phase 5**.
