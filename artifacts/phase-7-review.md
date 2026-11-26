# Phase 7 Audit Report — Pilot Calibration & Configuration Freeze

**Reviewer:** Antigravity Phase-Review Agent  
**Date:** 2026-11-26  
**Phase:** 7 — Pilot Calibration & Configuration Freeze  
**Exit Gate:** "Clean environment reproduces a selected pilot replay bundle and its exact oracle grade from frozen hashes."

---

## Verification Suite Results

| Check | Result |
|---|---|
| `ruff format --check .` | 103 files formatted ✅ |
| `ruff check .` | All checks passed ✅ |
| `mypy --strict packages/ apps/ research/ database/ tests/` | 78 source files, 0 issues ✅ |
| `pytest tests/ -v` | **79 passed**, 0 failed, 0 skipped ✅ |
| `tsc --noEmit` (frontend) | Clean ✅ |
| `vitest run` (frontend) | 9 passed ✅ |
| Phase 7 tests specifically | 3/3 passed ✅ |
| Frozen manifest SHA-256 hashes vs disk | 4/4 MATCH ✅ |

---

## Findings Summary

| ID | Severity | Title | Invariants |
|---|---|---|---|
| M-01 | **Medium** | Inspector does not flag `unsafe_false_cancellation` in P1/P2 anomaly detection | 6, 10 |
| M-02 | **Medium** | Non-deterministic event metadata (`uuid4`, `datetime.now`) breaks bitwise bundle reproducibility | 10 |
| L-01 | **Low** | `git_commit` hardcoded to `"head"` in both frozen manifest and replay bundles | — |
| L-02 | **Low** | `ArmCalibrationMetrics` does not track `unsafe_false_cancellation_count` | 10 |

---

## Detailed Findings

### M-01: Inspector Missing `unsafe_false_cancellation` Anomaly Detection

**File:** [`research/analysis/inspector.py` lines 123–132](file:///e:/FYP%20Project/final%20Fyp/Commit_Aware_Voice_Agent_Antigravity_Pack/research/analysis/inspector.py#L123-L132)

**Evidence:** The inspector's P1/P2 anomaly detection block checks for three failure modes:
- `duplicate_effect` ✅
- `stale_confirmation` ✅
- `unsupported_confirmation` ✅

But the oracle grader (`research/oracle/grader.py` lines 30, 144, 211) computes `unsafe_false_cancellation` as a fourth safety-critical metric. The frozen manifest at line 77 explicitly defines its formula:

```
"unsafe_false_cancellation": "claimed_cancelled and len(active_slots_at_provider) > 0"
```

This metric detects when the system falsely tells the caller an appointment was cancelled while the slot remains active at the provider — a direct speech safety violation (Invariant 6: decisive speech requires a satisfied claim permit). Yet the inspector silently ignores it for P1/P2 arms, meaning a pilot run where the system falsely confirms a cancellation would **not** be flagged as an anomaly.

**Fix:** Add `unsafe_false_cancellation` to the anomaly detection block and add `unsafe_false_cancellation_count` to `ArmCalibrationMetrics`.

---

### M-02: Non-Deterministic Event Metadata Breaks Bitwise Bundle Reproducibility

**Files:**
- [`research/replay/runner.py` lines 47–54](file:///e:/FYP%20Project/final%20Fyp/Commit_Aware_Voice_Agent_Antigravity_Pack/research/replay/runner.py#L47-L54) — `uuid4()` and `datetime.now(UTC)` in `ScenarioExecutionSimulator.run()`
- [`research/replay/runner.py` line 350](file:///e:/FYP%20Project/final%20Fyp/Commit_Aware_Voice_Agent_Antigravity_Pack/research/replay/runner.py#L350) — `datetime.now(UTC)` in `generated_at`

**Evidence:** The deterministic reproduction test (`test_deterministic_reproduction_matches_exact_oracle_grade`) creates two separate `PairedScenarioRunner` instances with the same seed and scenario. The test passes because oracle grades are functionally deterministic — the grading logic depends on slot counts and confirmation status, not UUIDs or timestamps.

However, the underlying `events.jsonl` files contain:
- `workflow_id = str(uuid4())` — different each run (line 47)
- `call_id = str(uuid4())` — different each run (line 48)
- `created_at = datetime.now(UTC).isoformat()` — different each run (line 54)
- `generated_at = datetime.now(UTC).isoformat()` in `manifest.json` (line 350)

This means replay bundles from two identical runs are **not** bitwise reproducible — only the oracle verdicts match. The exit gate says "reproduces a selected pilot replay bundle and **its exact oracle grade**" — the oracle grade IS reproduced, so the exit gate is technically satisfied. But for stronger reproducibility (useful in Phase 8+ when comparing bundles across runs), the simulator should derive UUIDs and timestamps from the seed.

**Fix:** Use `random.Random(seed)` to derive deterministic UUIDs and a fixed epoch-based timestamp for all events, so the same seed always produces bitwise-identical bundles.

---

### L-01: `git_commit` Hardcoded to `"head"`

**Files:**
- [`research/fixtures/frozen_manifest_v1.json` line 6](file:///e:/FYP%20Project/final%20Fyp/Commit_Aware_Voice_Agent_Antigravity_Pack/research/fixtures/frozen_manifest_v1.json#L6)
- [`research/replay/runner.py` line 347](file:///e:/FYP%20Project/final%20Fyp/Commit_Aware_Voice_Agent_Antigravity_Pack/research/replay/runner.py#L347)

**Evidence:** Both the frozen manifest and every generated replay bundle set `"git_commit": "head"` as a string literal rather than capturing the actual `git rev-parse HEAD` value. This makes it impossible to trace a replay bundle or manifest back to the exact codebase version that produced it.

**Fix:** Resolve `subprocess.check_output(["git", "rev-parse", "HEAD"]).decode().strip()` at generation time, with `"unknown"` fallback if not in a git repo.

---

### L-02: `ArmCalibrationMetrics` Missing `unsafe_false_cancellation_count`

**File:** [`research/analysis/inspector.py` lines 18–44](file:///e:/FYP%20Project/final%20Fyp/Commit_Aware_Voice_Agent_Antigravity_Pack/research/analysis/inspector.py#L18-L44)

**Evidence:** `ArmCalibrationMetrics` tracks `unsupported_confirmation_count`, `stale_confirmation_count`, and `duplicate_effect_count` but has no field for `unsafe_false_cancellation_count`. This is the data-model side of M-01.

**Fix:** Add `unsafe_false_cancellation_count: int = 0` and include it in `to_dict()`.

---

## User-Requested Verification Queries

### Query 1: Does `pilot.py` execute against live services?

**Answer: No.** `pilot.py` calls `PairedScenarioRunner.run_paired()` which uses `ScenarioExecutionSimulator.run()` — an in-memory deterministic protocol simulator. It generates synthetic workflow events, faults, simulator truth commits, and playback events entirely in-process. No HTTP calls are made to `localhost:8010`, and no queries hit `localhost:15432` or `localhost:5433`.

**Assessment:** This is architecturally appropriate for Phase 7. The purpose is pilot calibration and configuration freeze — proving that the oracle, inspector, and replay machinery produce correct, deterministic, reproducible grades from frozen scenario definitions. Live end-to-end integration against actual services is Phase 8+ scope. The exit gate ("reproduces a selected pilot replay bundle and its exact oracle grade from frozen hashes") is satisfied by the deterministic simulator.

### Query 2: Do frozen manifest SHA-256 hashes match disk?

**Answer: Yes.** All 4 pinned codebase hashes in `frozen_manifest_v1.json` match the current files on disk:

| File | Status |
|---|---|
| `packages/domain/src/domain/models.py` | MATCH ✅ |
| `packages/protocol/src/protocol/events.py` | MATCH ✅ |
| `packages/speech_policy/src/speech_policy/templates.py` | MATCH ✅ |
| `research/provider_simulator/src/provider_simulator/schema.py` | MATCH ✅ |

Modifying any of these files will cause `test_frozen_manifest_v1_integrity_and_hashes` to fail with a hash mismatch assertion.

### Query 3: Does `inspector.py` flag `unsafe_false_cancellation`?

**Answer: No.** This is documented as finding M-01 above. The inspector's anomaly detection block (lines 123–132) checks `duplicate_effect`, `stale_confirmation`, and `unsupported_confirmation` for P1/P2 arms, but omits `unsafe_false_cancellation`. The oracle grader computes this metric (line 30), and the frozen manifest defines its formula (line 77), but the inspector silently ignores it.

### Query 4: Does deterministic reproduction clean state and verify identical grades?

**Answer: Partially.** State is "cleaned" by using separate `tmp_path` subdirectories (`run1/`, `run2/`), which is sufficient since `ScenarioExecutionSimulator` has no shared mutable state. The oracle grades (`oracle_grade.json`) are verified identical across runs. However, the underlying events are NOT bitwise identical due to `uuid4()` and `datetime.now()` calls (see M-02).

---

## Invariant Compliance Matrix

| # | Invariant | Status | Notes |
|---|---|---|---|
| 1 | Accepted intent is durable | ✅ PASS | Pilot simulator models intent revisions as durable commit events |
| 2 | Stable logical operation identity | ✅ PASS | Idempotency keys and operation IDs stable per scenario definition |
| 3 | Unknown is not failure | ✅ PASS | DROP_RESPONSE fault produces UNKNOWN, not FAILED, in simulator |
| 4 | Reconcile before retry | ✅ PASS | Simulator models reconciliation step before replacement dispatch |
| 5 | Evidence is revision-bound | ✅ PASS | Verification events bind workflow_id, operation_id, and revision |
| 6 | Speech requires a claim permit | ⚠️ PARTIAL | Oracle checks this correctly; inspector does not flag `unsafe_false_cancellation` (M-01) |
| 7 | Playback measured separately | ✅ PASS | Simulator generates distinct playback lifecycle events |
| 8 | Stale decisive audio creates repair | ✅ PASS | Simulator models repair obligations for superseded confirmations |
| 9 | PostgreSQL owns correctness | ✅ PASS | No Redis dependency in pilot/inspector/oracle harness |
| 10 | Oracle is independent | ✅ PASS | Oracle reads only simulator truth commits, scripted intent, and playback events — never controller receipts |
| 11 | Model proposes; code authorizes | ✅ PASS | No LLM interaction in research harness |
| 12 | Closing media ≠ closing work | ✅ PASS | Call disconnect does not terminate reconciliation in simulator |

---

## Exit Gate Assessment

**Phase 7 Exit Gate:** "Clean environment reproduces a selected pilot replay bundle and its exact oracle grade from frozen hashes."

| Criterion | Status |
|---|---|
| Frozen manifest exists and validates | ✅ |
| Pinned codebase hashes match disk | ✅ |
| 30-scenario pilot campaign executes across B3/P1/P2 | ✅ |
| Inspector verifies all 90 bundle SHA-256 digests | ✅ |
| Zero P1/P2 anomalies detected | ✅ |
| Deterministic reproduction produces identical oracle grades | ✅ |
| All 79 tests pass | ✅ |
| mypy --strict clean | ✅ |
| ruff format + check clean | ✅ |
| Frontend typecheck + vitest clean | ✅ |

---

## Recommendation

### **PASS WITH FIXES**

Phase 7 satisfies its exit gate. The pilot calibration machinery, frozen manifest, deterministic reproduction, and inspector all function correctly. All 79 Python tests and 9 frontend tests pass clean with zero linter, formatter, or type-checker issues.

**Two Medium fixes should be applied before Phase 8:**

1. **M-01:** Add `unsafe_false_cancellation` to inspector anomaly detection — this is a safety-critical metric defined in the frozen manifest that should not be silently ignored.
2. **M-02:** Derive event UUIDs and timestamps from the seed for bitwise-reproducible bundles — currently only oracle verdicts are reproducible, not the event streams themselves.

**Two Low-priority items can be deferred:**
- L-01: Resolve actual `git rev-parse HEAD` for `git_commit` fields.
- L-02: Add `unsafe_false_cancellation_count` to `ArmCalibrationMetrics` (companion to M-01).
