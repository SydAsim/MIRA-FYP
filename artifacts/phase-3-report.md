# Phase 3 Completion Report: Verification Receipts, Claim Permits & Deterministic Speech Policy

**Timestamp:** 2026-11-26T17:39:00+05:00  
**Status:** PASS  
**Phase:** Phase 3 (Verification Receipts, Claim Permits & Deterministic Speech Policy)

---

## 1. Scope Implemented & Files Changed

### Pure Python Speech Policy (`packages/speech_policy`)
- **Zero framework or LLM SDK imports** (verified by unit test).
- `packages/speech_policy/src/speech_policy/classifier.py`:
  - `classify_claim_type`: maps `(operation_type, effect_knowledge, has_compensation)` to `ClaimType`.
  - `is_decisive_claim`: distinguishes consequential claims requiring a `ClaimPermit` from non-decisive updates (`PROGRESS_UPDATE`, `UNCERTAINTY_DISCLOSURE`).
- `packages/speech_policy/src/speech_policy/evaluator.py`:
  - `evaluate_receipt_applicability`: enforces all 5 conditions (`result == SATISFIED`, `workflow_current_revision == receipt.intent_revision`, `observed_resource_version == current_resource_version`, `valid_until > now`, `invalidated_at is None`).
  - `validate_claim_permit`: revalidates `ClaimPermit` state (`AUTHORIZED`/`QUEUED`/`PUBLISHED`), expiration, invalidation, revision alignment, and backing receipt applicability prior to publication or playback.
- `packages/speech_policy/src/speech_policy/templates.py`:
  - `SpeechTemplateId`: `PROGRESS_V1`, `UNKNOWN_V1`, `SATISFIED_V1`, `COMPENSATED_V1`, `ESCALATED_V1`.
  - `render_speech_template`: deterministic template renderer with strict required-variable validation.

### Transactional ClaimPermit Lifecycle & Receipt Invalidation (`apps/api_controller`)
- `apps/api_controller/src/api_controller/claims.py`:
  - `issue_claim_permit`: locks `workflows -> verification_receipts`, validates receipt applicability via `evaluate_receipt_applicability`, and inserts `claims` + `claim_permits` (`state = 'AUTHORIZED'`). Raises `PermitDeniedError` if no valid `SATISFIED` receipt exists.
  - `consume_claim_permit_for_playback`: locks `workflows -> verification_receipts -> claim_permits`, queries authoritative DB resource version when available, revalidates permit + backing receipt, atomically transitions `AUTHORIZED -> CONSUMED`, and returns the deterministically rendered speech text.
- `apps/api_controller/src/api_controller/commands.py`:
  - Updated `accept_intent_revision` to atomically invalidate both active `claim_permits` (`AUTHORIZED`, `QUEUED`, `PUBLISHED`) and superseded `verification_receipts` (`intent_revision < new_revision`).

### Durable Worker Verification & Claim Authorization (`apps/durable_worker`)
- `apps/durable_worker/src/durable_worker/engine.py`:
  - Updated `_handle_dispatch` and `_handle_reconcile` to enqueue `VERIFY_OPERATION` upon observing `PRESENT` (never authorizing speech from raw HTTP 200).
  - Implemented `_handle_verify`: queries provider state outside any DB lock/transaction, defaults `desired_end` to `desired_start + 30m` if omitted, computes `query_hash` (SHA-256), evaluates postconditions into `SATISFIED | VIOLATED | UNKNOWN`, and persists `verification_receipts` + `evidence_items` inside a short `conn.transaction()` block (`workflows -> operations`).
  - Implemented `_handle_authorize_claim`: enforces idempotency per `receipt_id` (preventing duplicate permit issuance on job retries), queries authoritative current resource version, looks up compensated operation parameters from `effect_ledger`/`operations`, evaluates the persisted `VerificationReceipt`, and issues an `AUTHORIZED` `ClaimPermit` bound to `COMPENSATED_V1` or `SATISFIED_V1`.

### Unit & Dual-PostgreSQL Test Suites
- `tests/unit/test_speech_policy.py`: 4 unit tests covering purity, 5-condition receipt applicability, permit state gating, and all 5 templates.
- `tests/integration/test_phase3_receipts_and_permits.py`: 4 dual-PostgreSQL integration tests against `localhost:15432` and `localhost:5433`.

---

## 2. Migrations Added
- **None** (`verification_receipts`, `evidence_items`, `claims`, and `claim_permits` tables were created in `001_initial_schema.py`).

---

## 3. Invariants Enforced in Phase 3

| Invariant | Implementation Mechanism |
| :--- | :--- |
| **Invariant 5: Evidence is revision-bound** | `VerificationReceipt` binds `workflow_id`, `operation_id`, `intent_revision`, `observed_resource_version`, `evidence_source`, `valid_from`, `valid_until`, and `invalidated_at`, backed by `evidence_items` (`query_hash`, `source_version`). |
| **Invariant 6: Speech requires a claim permit** | `issue_claim_permit` refuses issuance without an applicable `SATISFIED` receipt; `consume_claim_permit_for_playback` enforces single-use `AUTHORIZED -> CONSUMED` and blocks invalidated/expired/stale permits. |
| **Invariant 11: Model proposes; code authorizes** | Decisive speech is rendered exclusively from versioned deterministic templates in `packages/speech_policy`. |
| **Rule 00.1 & Rule 00.2** | Deterministic lock order (`workflows -> operations -> verification_receipts -> claim_permits`) and zero DB locks held across provider HTTP I/O. |

---

## 4. Exact Commands Executed & Pass/Fail Counts

```text
1. python -m ruff format --check .
   Result: PASS (70 files already formatted)

2. python -m ruff check .
   Result: PASS (All checks passed!)

3. python -m mypy packages/ apps/ research/ database/ tests/
   Result: PASS (Success: no issues found in 50 source files)

4. python -m pytest tests/ -v
   Result: PASS (38 passed, 0 failed in 21.76s)
   - tests/contract/test_contracts_sanity.py: 2 passed
   - tests/e2e/test_web_sanity.py: 1 passed
   - tests/integration/test_db_sanity.py: 3 passed
   - tests/integration/test_phase1_postgres.py: 7 passed
   - tests/integration/test_phase2_hidden_commit_trace.py: 7 passed
   - tests/integration/test_phase3_receipts_and_permits.py: 6 passed
     * test_http_200_without_verification_receipt_cannot_issue_permit: PASSED
     * test_revision_1_receipt_cannot_authorize_revision_2_and_accept_invalidates: PASSED
     * test_single_use_claim_permit_blocks_second_playback: PASSED
     * test_canonical_hidden_commit_trace_issues_rev2_permit_and_renders_4pm_template: PASSED
     * test_retried_authorize_claim_job_does_not_issue_duplicate_permit: PASSED
     * test_bumped_resource_version_blocks_authorize_claim_and_playback: PASSED
   - tests/unit/test_domain_state_machines.py: 6 passed
   - tests/unit/test_sanity.py: 2 passed
   - tests/unit/test_speech_policy.py: 4 passed
```

---

## 5. Trace Evidence

### Successful Trace: Canonical Hidden-Commit -> Verified Revision 2 ClaimPermit
```text
Worker execution sequence:
  1. DISPATCH_OPERATION (rev 1, 3 PM) -> Simulator commits -> P3 DROP_RESPONSE -> UNKNOWN / RECONCILING
  2. AcceptIntentRevision (rev 2, 4 PM) -> Operation A marked SUPERSEDED
  3. RECONCILE_OPERATION -> locates 3 PM -> cancels 3 PM (COMPENSATED) -> enqueues rev 2 DISPATCH_OPERATION
  4. DISPATCH_OPERATION (rev 2, 4 PM) -> Simulator commits 4 PM -> enqueues VERIFY_OPERATION
  5. VERIFY_OPERATION -> queries simulator -> persists VerificationReceipt(SATISFIED, intent_revision=2) + EvidenceItem -> enqueues AUTHORIZE_CLAIM
  6. AUTHORIZE_CLAIM -> validates receipt -> issues ClaimPermit(AUTHORIZED, template=COMPENSATED_V1)
  7. consume_claim_permit_for_playback -> transitions AUTHORIZED -> CONSUMED -> renders:
     "The earlier 3:00 PM booking was cancelled and the 4:00 PM appointment is confirmed."
```

### Expected Failure Trace: Stale Revision 1 Receipt & Consumed Permit Rejection
```text
1. Revision 1 SATISFIED receipt + ClaimPermit issued.
2. AcceptIntentRevision(rev 2) commits -> revision 1 receipt invalidated_at != NULL, permit state = INVALIDATED.
3. consume_claim_permit_for_playback(rev1_permit) -> raises PermitDeniedError: "ClaimPermit revalidation failed: ClaimPermit has been invalidated"
4. issue_claim_permit(rev1_receipt) -> raises PermitDeniedError: "Cannot issue ClaimPermit: Receipt ... was invalidated"
5. Second consume_claim_permit_for_playback on a CONSUMED permit -> raises PermitDeniedError: "ClaimPermit has already been consumed"
```

---

## 6. Known Limitations & Deferred Work
- LiveKit WebRTC room integration, strict `STT -> Typed Intent LLM -> Deterministic Speech Scheduler -> TTS` cascade, client playback exposure ACKs (`POST /v1/calls/{id}/playback-events`), and `RepairObligation` closure are deferred to **Phase 4**.
- Next.js 17-screen UI (`S01`–`S17`) is deferred to **Phase 5**.
- Research harness (`scenario_dsl`, `B0`–`P2` arms, independent `oracle`) is deferred to **Phase 6**.
