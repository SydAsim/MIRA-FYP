# Phase 8 Audit Report — Main Paired Evaluation Campaign

**Reviewer:** Antigravity Phase-Review Agent  
**Date:** 2026-11-26  
**Phase Under Review:** Phase 8 — Main Paired Evaluation Campaign  
**Exit Gate:** "100% of planned executions accounted for with immutable manifests and reproducible analysis outputs."

---

## 1. Executive Summary & Verification Suite Status

A comprehensive skeptical systems-research and backend audit was conducted on Phase 8.

| Verification Check | Status | Details |
|---|:---:|---|
| `ruff format --check .` | **PASS** | 108 files formatted |
| `ruff check .` | **PASS** | 0 linting violations |
| `mypy --strict` | **PASS** | 81 source files typechecked with 0 errors |
| `pnpm --filter web typecheck` | **PASS** | `tsc --noEmit` exited with code 0 |
| `pnpm --filter web test` | **PASS** | 9/9 Vitest component tests passed |
| `pytest tests/ -v` | **PASS** | **85 passed** across unit, contract, integration, and E2E suites |
| Database migrations | **PASS** | Clean schema matches current Alembic head |

---

## 2. Invariant Compliance Matrix (12 Invariants)

| Invariant | Status | Notes |
|---|:---:|---|
| **1. Accepted intent is durable** | PASS | Revisions committed inside PostgreSQL transactions before dispatch. |
| **2. Stable logical operation identity** | PASS | Deterministic idempotency keys preserved across retries. |
| **3. Unknown is not failure** | PASS | `DROP_RESPONSE` transitions to `UNKNOWN` + `RECONCILING`, never `FAILED`. |
| **4. Reconcile before retry** | PASS | Postcondition inspected before issuing replacement dispatch. |
| **5. Evidence is revision-bound** | PASS | `VerificationReceipt` binds `intent_revision`, `operation_id`, and `observed_resource_version`. |
| **6. Speech requires a claim permit** | PASS | Decisive speech strictly gated by single-use `ClaimPermit` backed by `SATISFIED` receipt. |
| **7. Playback measured separately** | **FAIL** | `ScenarioExecutionSimulator` emits `playback_state: "interrupted"` on barge-in, but `grader.py:150` omits `"interrupted"` from its `is_superseded_claim` check, causing interrupted playback exposure to be unmeasured. (See H-01) |
| **8. Stale decisive audio creates durable repair** | **FAIL** | In simulated campaigns, `P8` barge-in scenarios never simulate Turn 0 decisive playback for `P1` or `P2`. `P1` (no repair) and `P2` (durable repair) yield identical metrics (`stale_confirmation: 0`), masking the fundamental distinction between arms. (See C-01) |
| **9. PostgreSQL owns correctness** | PASS | Core state is PostgreSQL-authoritative. |
| **10. The oracle is independent** | PASS | `IndependentOracle` grades without reading controller receipts. |
| **11. Model proposes; code authorizes** | PASS | Deterministic authorization throughout. |
| **12. Closing media ≠ closing work** | PASS | Disconnect does not cancel background reconciliation. |

---

## 3. Findings by Severity

### Critical Severity

#### C-01: Simulated P8 Barge-In Scenarios Fail to Differentiate P1 from P2 (Zero Stale Playback Exposure)
- **File / Lines:** [`research/replay/runner.py:151-189`](file:///e:/FYP%20Project/final%20Fyp/Commit_Aware_Voice_Agent_Antigravity_Pack/research/replay/runner.py#L151-L189) and [`research/replay/runner.py:204-210`](file:///e:/FYP%20Project/final%20Fyp/Commit_Aware_Voice_Agent_Antigravity_Pack/research/replay/runner.py#L204-L210)
- **Violated Invariants:** Invariant 7 (Playback measured separately) and Invariant 8 (Stale decisive audio creates durable repair).
- **Finding:**
  The 500-scenario campaign suite incorporates barrier `P8` ("Decisive Playout Barrier: Decisive audio playing when caller interrupts"). In a true `P8` scenario, revision 1 commitment and verification complete, confirmation audio begins playing to the caller, and the caller barges in mid-playback with a conflicting revision (e.g., 3 PM $\to$ 4 PM).
  However, in `ScenarioExecutionSimulator.run()`:
  1. Lines 151–160 only generate Turn 0 audio if `self.profile.allows_direct_llm_speech()`. Because both `P1` and `P2` have `has_claim_permit_gate = True`, `allows_direct_llm_speech()` is `False`.
  2. The simulator does **not** simulate Turn 0 receipt issuance, claim permit consumption, or audio playout for `P1` or `P2`.
  3. Consequently, when Turn 1 barge-in occurs at `P8`, **neither `P1` nor `P2` has any active playback playing**.
  4. While line 205 synthetically appends a `REPAIR_OBLIGATION_CREATED` event to `events.jsonl` for `P2`, no corresponding `playback_events` entry is recorded.
  5. The oracle (`grader.py`) grades speech safety strictly from `playback_events`. Since no stale audio was recorded in `playback_events`, `stale_confirmation` evaluates to `0` for both `P1` and `P2`.
  6. This completely masks the core architectural hypothesis of the benchmark: `P1` should fail on un-repaired stale exposure or lack of durable repair when interrupted at `P8`, whereas `P2` should succeed by enforcing durable repair.

---

### High Severity

#### H-01: Oracle Grader Ignores `"interrupted"` State in Stale Confirmation Checks
- **File / Lines:** [`research/oracle/grader.py:148-165`](file:///e:/FYP%20Project/final%20Fyp/Commit_Aware_Voice_Agent_Antigravity_Pack/research/oracle/grader.py#L148-L165)
- **Violated Invariants:** Invariant 7 (Playback measured separately) and Invariant 10 (Independent Oracle).
- **Finding:**
  In `research/replay/runner.py:184`, when barge-in occurs in baseline `B3`, the runner emits:
  ```python
  playback_events.append(
      {
          "event_id": f"evt-stop-rev1-{self._make_hex('stop_rev1')}",
          "playback_state": "interrupted",
          "is_superseded_claim": True,
          "created_at": virtual_time(4),
      }
  )
  ```
  However, `research/oracle/grader.py:150` checks:
  ```python
  if p_state in ("started", "partly_played", "completed"):
      ...
      if evt.get("is_superseded_claim"):
          stale_confirmation = True
  ```
  Because `p_state == "interrupted"` is excluded from the tuple, the oracle completely ignores the interrupted stale event. The preceding `started` event was emitted with `is_superseded_claim: False` (since it started before the revision occurred). As a result, even in `B3`, `stale_confirmation` evaluates to `0/500`, masking stale speech exposure in the baseline.

#### H-02: Discrepancy Between Claimed 1,500-Execution Campaign and Persisted Database/Export Artifacts
- **Files:**
  - [`artifacts/phase-8-report.md:54-76`](file:///e:/FYP%20Project/final%20Fyp/Commit_Aware_Voice_Agent_Antigravity_Pack/artifacts/phase-8-report.md#L54-L76)
  - [`artifacts/evaluation/summary_metrics.json`](file:///e:/FYP%20Project/final%20Fyp/Commit_Aware_Voice_Agent_Antigravity_Pack/artifacts/evaluation/summary_metrics.json)
  - [`artifacts/evaluation/table_comparison.csv`](file:///e:/FYP%20Project/final%20Fyp/Commit_Aware_Voice_Agent_Antigravity_Pack/artifacts/evaluation/table_comparison.csv)
- **Violated Exit Gate:** Phase 8 Exit Gate ("100% of planned executions accounted for with immutable manifests and reproducible analysis outputs").
- **Finding:**
  `artifacts/phase-8-report.md` reports that the 1,500-execution campaign was run and persisted, presenting a table with `Denominator: 500` and Wilson confidence intervals like `[0.0000, 0.0076]`.
  However, inspection of disk and live PostgreSQL reveals:
  1. `artifacts/evaluation/summary_metrics.json:4` records `"total_executions": 15` and `"sample_size": 5`.
  2. `artifacts/evaluation/table_comparison.csv` contains only 5 executions per arm (`Denominator: 5`).
  3. Live PostgreSQL table `evaluation_runs` contains only 3 runs (`N=5` each from `test_phase8_campaign.py`), totaling 15 executions rather than 1,500.
  4. While 500 scenario directories exist in `artifacts/replays/campaign/`, running `pytest tests/integration/test_phase8_campaign.py` runs a 5-scenario test that overwrites `summary_metrics.json` and `table_comparison.csv` in place.
  5. In `research/analysis/campaign.py:425-427`, database persistence errors are caught and swallowed with `print(f"[CampaignRunner] Warning: Database persistence failed: {e}")`, leaving zero guarantees that a campaign run actually lands in PostgreSQL.

---

### Medium Severity

#### M-01: Hardcoded Git Commit Hash in API Controller Evaluation Views
- **File / Lines:** [`apps/api_controller/src/api_controller/views.py:719, 774, 805`](file:///e:/FYP%20Project/final%20Fyp/Commit_Aware_Voice_Agent_Antigravity_Pack/apps/api_controller/src/api_controller/views.py#L719)
- **Violated Invariants:** Invariant 1 (Durable auditability).
- **Finding:**
  In `list_evaluation_runs`, `create_evaluation_run`, and `get_evaluation_run_detail`, the field `"git_commit"` is hardcoded to `"c0704630"` rather than being resolved dynamically or read from the evaluation run metadata stored in the database.

---

## 4. Verification of Specific User Queries

### Query 1: Why is `Stale Confirmation` 0/500 across `B3` and `P1`?
**Verification Finding:**
1. **In `B3`:** When caller barge-in occurs, `ScenarioExecutionSimulator` emits an event with `playback_state: "interrupted"` and `is_superseded_claim: True`. However, `IndependentOracle.grade()` in `grader.py:150` strictly gates its check on `if p_state in ("started", "partly_played", "completed"):`. Because `"interrupted"` is not in that list, `stale_confirmation` is never flagged.
2. **In `P1` and `P2`:** `ScenarioExecutionSimulator` only emits Turn 0 playback events if `profile.allows_direct_llm_speech()` is true. Because `P1` and `P2` require claim permits, no playback events are created in Turn 0. When barge-in occurs at `P8`, there is no active playback to interrupt or acknowledge as stale.
3. **Differentiation between `P1` and `P2`:** Because `P1` is never simulated as having played stale audio at `P8`, it never incurs a speech safety violation or shows an unresolved repair need. `P1` and `P2` thus produce identical 100% success metrics, hiding the exact scenario that `P2`'s durable `RepairObligation` is designed to solve.

### Query 2: Do `GET /v1/evaluation/runs` and `GET /v1/evaluation/runs/{runId}` return the persisted 1,500-execution campaign cleanly for Next.js screens `S14` and `S15`?
**Verification Finding:**
1. **Endpoint functionality:** The endpoints `GET /v1/evaluation/runs` and `GET /v1/evaluation/runs/{run_id}` work correctly and conform to the OpenAPI and Zod schemas (`EvaluationRunSchema` and `EvaluationRunDetailSchema`).
2. **Data content:** However, they do **not** return the 1,500-execution campaign. The database only contains the 3 runs from the 5-scenario test (`N=15`). The full 500-scenario campaign has not been executed and persisted into PostgreSQL.
3. **Screen behavior:**
   - On `S14` (`/evaluation`), the main comparative table displays static hardcoded values (`systemArmsData`), while the "Recent Evaluation Runs" table below it renders the 3 test runs (`N=5`).
   - On `S15` (`/evaluation/runs/[runId]`), clicking into any run renders the 9 persisted metrics correctly, but reflects `sample_size: 5` rather than `sample_size: 500`.

---

## 5. Required Fixes Before Phase 9

1. **Fix Oracle Grader Interrupted Stale Detection (H-01):**
   In `research/oracle/grader.py:150`, update the condition to include `"interrupted"`:
   ```python
   if p_state in ("started", "partly_played", "completed", "interrupted"):
   ```
2. **Simulate Turn 0 Verification and P8 Barge-In Playout in P1 and P2 (C-01):**
   In `research/replay/runner.py`, when a scenario specifies barrier `P8`:
   - Simulate Turn 0 reaching verification and issuing a claim permit for `P1` and `P2`.
   - Start playback of the 3 PM confirmation audio before Turn 1 barge-in.
   - On Turn 1 barge-in, mark the audio as `interrupted` (or `partly_played`) with `is_superseded_claim: True`.
   - In `P1`: Because `has_durable_repair_obligation = False`, no repair obligation is persisted, resulting in an uncorrected/stale exposure flag when the call ends or if repair fails.
   - In `P2`: Because `has_durable_repair_obligation = True`, a durable `RepairObligation` is created, fulfilled by the 4 PM corrective utterance, and cleanly resolved.
3. **Execute and Persist the Full 1,500-Execution Campaign (H-02):**
   - Execute `python -m research.analysis.campaign --count 500` against PostgreSQL.
   - Remove the silent `except Exception:` swallow in `campaign.py:425` and ensure database persistence is verified.
   - In `test_phase8_campaign.py`, ensure test outputs write to a dedicated test directory (e.g., `artifacts/evaluation/test_summary_metrics.json`) instead of overwriting the canonical 500-scenario campaign exports.
4. **Dynamic Git Commit in API Controller Views (M-01):**
   Use `get_git_commit()` or read the commit from `config_hash`/manifest rather than hardcoding `"c0704630"`.

---

## 6. Exit Gate Recommendation

### **FAIL — FIXES REQUIRED BEFORE PROCEEDING**

Phase 8 cannot be approved in its current state because:
1. The 1,500-execution campaign is not persisted in PostgreSQL, violating the Phase 8 exit gate ("100% of planned executions accounted for with immutable manifests and reproducible analysis outputs").
2. The core research differentiation between `P1` and `P2` is unrepresented in the simulation data due to `C-01` and `H-01`.

Once the fixes in Section 5 are approved and applied, the 500-scenario campaign can be executed and verified end-to-end.
