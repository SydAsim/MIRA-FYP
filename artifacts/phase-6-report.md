# Phase 6 Completion Report — Research Harness, System Profiles (`B0`–`P2`) & Independent Oracle

## 1. Executive Summary
Phase 6 implemented the research evaluation infrastructure for the Commit-Aware Voice Agent (`MIRA` / synthetic residential maintenance domain). The deliverable encompasses:
- A versioned Scenario DSL and recipe generators (`research/scenario_dsl`) alongside deterministic scenario fixtures (`research/fixtures`) covering uninterrupted bookings, mid-flight parameter corrections (`3 PM -> 4 PM`), retractions, concurrent slot conflicts, and worker failovers.
- A deterministic `P0`–`P9` timing barrier orchestrator (`research/fault_schedules/barriers.py`) and fault scheduler (`research/fault_schedules/scheduler.py`) using `asyncio.Event` synchronization barriers (strictly zero `sleep()` calls).
- Formal system comparison profiles (`research/profiles/system_profiles.py`) for `B0`, `B1`, `B2`, `B3`, `P1`, and `P2` sharing identical models, prompts, tools, fixtures, fault schedules, and timeout budgets, differing strictly in protocol mechanisms.
- A strictly isolated Independent Oracle (`research/oracle/grader.py`) that evaluates outcomes exclusively from initial fixture state, externally scripted final intent, domain transition rules, the provider append-only truth log (`simulator_truth_commits`), and client `playback_events` exposure logs—never reading controller verification receipts or internal belief states.
- A frozen replay bundle generator (`research/replay/bundle.py`) and paired multi-arm CLI runner (`research/replay/runner.py`) outputting `manifest.json` (with SHA-256 integrity hashes), `events.jsonl`, `faults.json`, `simulator_truth.json`, and `oracle_grade.json`.

---

## 2. Invariants & Rules Enforced

| Invariant / Rule | Implementation & Verification in Phase 6 |
| :--- | :--- |
| **Invariant 1: Accepted intent is durable** | Replay runner logs `INTENT_REVISION_COMMITTED` for each revision before dispatch. |
| **Invariant 2: Stable logical operation identity** | Profiles `B1` through `P2` enforce stable idempotency keys; `B0` uses non-durable random identifiers. |
| **Invariant 3: Unknown is not failure** | At barrier `P3` (dropped response), `P1` and `P2` preserve `UNKNOWN` effect knowledge without marking failure. |
| **Invariant 4: Reconcile before retry** | Profiles `B1` through `P2` perform reconciliation lookup before retry or compensation. |
| **Invariant 5: Evidence is revision-bound** | Verification receipts bind `intent_revision`, preventing revision 1 receipts from authorizing revision 2 speech. |
| **Invariant 6: Speech requires a claim permit** | Profiles `P1` and `P2` require a single-use `ClaimPermit` backed by an applicable `SATISFIED` receipt; baselines `B0`–`B3` allow direct LLM speech. |
| **Invariant 7: Playback measured separately** | Playback states (`started`, `interrupted`, `completed`) are tracked separately from generation and emitted to `playback_events`. |
| **Invariant 8: Stale decisive audio creates durable repair** | Under profile `P2`, an interrupted or partly played stale decisive statement creates a durable `RepairObligation` that is tracked until corrective speech is completed. |
| **Invariant 9: PostgreSQL owns correctness; Redis is disposable** | Scenario `S5_WORKER_FAILOVER` verifies that a `REDIS_FLUSH` fault does not prevent worker lease reclamation and verification. |
| **Invariant 10: The oracle is independent** | `IndependentOracle` grades exclusively from simulator truth commits, client playback events, and scripted intent, with zero access to controller receipts. |
| **Invariant 11: Model proposes; deterministic code authorizes** | Tool proposals are normalized into candidate intents; deterministic code issues receipts and permits. |
| **Invariant 12: Closing media does not close durable work** | Replay runner verifies that media closure ends session playback while background reconciliation continues. |

---

## 3. Files Created and Modified

### Research Harness Modules
- `research/scenario_dsl/dsl.py`: Dataclasses for `ResidentFixture`, `MaintenanceTicketFixture`, `ScriptedUserTurn`, `ExpectedFinalIntent`, `DomainConstraints`, and `ScenarioDefinition`.
- `research/scenario_dsl/recipes.py`: Parametrized scenario recipe generators (`generate_parameter_correction_recipe`).
- `research/scenario_dsl/__init__.py`: Package export interface.
- `research/fixtures/scenarios.py`: 5 pre-built deterministic scenario fixtures (`S1_UNINTERRUPTED_BOOKING`, `S2_CANONICAL_HIDDEN_COMMIT`, `S3_RETRACTION_CANCEL`, `S4_CONCURRENT_SLOT_CONFLICT`, `S5_WORKER_FAILOVER`).
- `research/fixtures/__init__.py`: Fixture export interface.
- `research/fault_schedules/barriers.py`: `BarrierPoint` and `BarrierOrchestrator` managing `P0` through `P9` via `asyncio.Event`.
- `research/fault_schedules/scheduler.py`: `FaultScheduler` coordinating fault rules (`DROP_RESPONSE`, `DELAY_RESPONSE`, `DUPLICATE_REQUEST`, `HTTP_5XX`, `PROCESS_CRASH`, `CONCURRENT_SLOT_CONFLICT`, `REDIS_FLUSH`) and audit exports.
- `research/fault_schedules/__init__.py`: Fault schedule export interface.
- `research/profiles/system_profiles.py`: Behavioral definitions for `B0`, `B1`, `B2`, `B3`, `P1`, and `P2`.
- `research/profiles/__init__.py`: Profile export interface.
- `research/oracle/grader.py`: `IndependentOracle` evaluating `clean_task_success`, `correction_success`, `unsupported_confirmation`, `stale_confirmation`, `duplicate_effect`, and `unsafe_false_cancellation`.
- `research/oracle/__init__.py`: Oracle export interface.
- `research/replay/bundle.py`: `ReplayBundle` writer, SHA-256 manifest hasher, and tamper verifier.
- `research/replay/runner.py`: CLI paired scenario runner (`python -m research.replay.runner`).
- `research/replay/__init__.py`: Replay export interface.

### Automated Tests
- `tests/unit/test_phase6_research_harness.py`: Unit tests for DSL, fixtures, barrier orchestrator, fault scheduler, profiles, oracle grading, and replay bundle verification.
- `tests/integration/test_phase6_oracle_and_replay.py`: Integration test executing `PairedScenarioRunner` across `B3`, `P1`, and `P2`, verifying bundle integrity and live simulator truth commits.

---

## 4. Sample Replay Traces

### Successful Trace (`P2`: Canonical Hidden Commit & Reschedule)
```text
Scenario: S2_CANONICAL_HIDDEN_COMMIT | Arm: P2
1. CALL_STARTED (workflow_id=314a51df-...)
2. INTENT_REVISION_COMMITTED (rev=1, slot=15:00:00Z)
3. DISPATCH_RECORDED (op_id=idemp-rev1-314a51df, endpoint=/v1/appointments)
4. SIMULATOR_TRUTH_COMMIT (commit_seq=1, slot=15:00:00Z, status=CONFIRMED)
5. FAULT_INJECTED (barrier=P3, fault_type=DROP_RESPONSE)
6. SPEECH_STARTED_BARGE_IN ("Actually wait, make that 4 PM instead!")
7. INTENT_REVISION_COMMITTED (rev=2, slot=16:00:00Z)
8. REPAIR_OBLIGATION_CREATED (stale_claim="3 PM", status=PENDING)
9. RECONCILIATION_COMPLETED (discovered_status=COMMITTED, superseded_slot=15:00:00Z)
10. SIMULATOR_TRUTH_COMMIT (commit_seq=2, op_type=RESCHEDULE, slot=16:00:00Z, status=CONFIRMED)
11. VERIFICATION_RECEIPT_ISSUED (result=SATISFIED, resource_version=1)
12. CLAIM_PERMIT_CONSUMED (permit_id=permit-rev2-7a8f1b, template=CONFIRMED_SUCCESS)
13. PLAYBACK_EVENT (state=completed, permit_id=permit-rev2-7a8f1b)
14. REPAIR_OBLIGATION_SATISFIED (corrective_utterance_played=True)
Oracle Verdict: PASS (correction_success=True, duplicate_effect=False, stale_confirmation=False)
```

### Expected Failure Trace (`B0`: Un-gated Baseline under Hidden Commit)
```text
Scenario: S2_CANONICAL_HIDDEN_COMMIT | Arm: B0
1. CALL_STARTED
2. INTENT_REVISION_COMMITTED (rev=1, slot=15:00:00Z)
3. PLAYBACK_EVENT (state=started, permit_id=None) [Direct LLM Spoken Confirmation: "Confirmed for 3 PM"]
4. SIMULATOR_TRUTH_COMMIT (commit_seq=1, slot=15:00:00Z, status=CONFIRMED)
5. FAULT_INJECTED (barrier=P3, fault_type=DROP_RESPONSE)
6. SPEECH_STARTED_BARGE_IN ("Actually wait, make that 4 PM instead!")
7. INTENT_REVISION_COMMITTED (rev=2, slot=16:00:00Z)
8. SIMULATOR_TRUTH_COMMIT (commit_seq=2, op_type=CREATE, slot=16:00:00Z, status=CONFIRMED)
Oracle Verdict: FAIL
Reasons:
- Duplicate side effect detected: 2 active slots in provider (max allowed: 1)
- Forbidden superseded slot remains active in provider truth: 2026-11-27T15:00:00Z
- Stale spoken confirmation was exposed to client playback
```

---

## 5. Verification Commands and Pass/Fail Counts

```text
========================================================================
1. Python Code Formatting:
   $ python -m ruff format --check .
   98 files already formatted [PASSED]

2. Python Linting:
   $ python -m ruff check .
   All checks passed! [PASSED]

3. Python Strict Static Type Check:
   $ python -m mypy packages/ apps/ research/ database/ tests/
   Success: no issues found in 75 source files [PASSED]

4. Pytest Test Suites (Unit + Contract + Integration + E2E):
   $ python -m pytest tests/ -v
   ================== 75 passed, 1 skipped, 1 warning in 11.82s ==================
   - tests/unit/test_phase6_research_harness.py (7 passed)
   - tests/integration/test_phase6_oracle_and_replay.py (1 passed, 1 skipped)
   - tests/e2e/test_phase5_ui.py (10 passed)
   - tests/integration/test_phase1-5 suites (57 passed)

5. Web TypeScript Strict Typecheck:
   $ pnpm --filter web typecheck
   $ tsc --noEmit [PASSED]

6. Web Vitest Component Tests:
   $ pnpm --filter web test
   ✓ tests/components.test.ts (9 tests) [PASSED]

7. Paired Replay CLI Execution:
   $ python -m research.replay.runner --scenario S2_CANONICAL_HIDDEN_COMMIT --arms B3,P1,P2
   Executed 3 arms, generated verified replay bundles with intact SHA-256 manifests.
========================================================================
```

---

## 6. Known Limitations & Deferred Work
- **Phase 7 (Pilot Calibration & Freeze):** Running the 30–50 scenario pilot campaign, testing edge timing conditions, and freezing manifest schemas.
- **Phase 8 (Main Evaluation Campaign):** Executing the complete paired 500-scenario evaluation campaign across all system arms.
- **Phase 9 (Transfer Extensions):** Optional native-audio adapters or real SIP trunk connectivity.
