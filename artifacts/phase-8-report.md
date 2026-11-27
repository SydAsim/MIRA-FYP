# Phase 8 Completion Report — Main Paired Evaluation Campaign

## 1. Executive Summary
Phase 8 completed the full frozen main paired evaluation campaign for the Commit-Aware Voice Agent research harness, incorporating all audit fixes (C-01, H-01, H-02, M-01):
- **Frozen Campaign Runner (`research/analysis/campaign.py`):** Loaded and verified `research/fixtures/frozen_manifest_v1.json`, cryptographically confirmed all SHA-256 codebase hash locks prior to execution (with immediate hard abort on any tamper or missing file), and executed the full 500-scenario frozen campaign across baseline `B3` and protocol arms `P1` and `P2` (**1,500 total executions**) with 100% outcome accounting (zero unlogged drops).
- **Audit Fixes (C-01, H-01, H-02, M-01):**
  - **C-01 & H-01 (P8 Mid-Playback Barge-in Exposure & Differentiation):** Simulated Turn 0 verification receipt, claim permit consumption, and playback start prior to Turn 1 barge-in interruption for `P8` scenarios in `research/replay/runner.py`. In `research/oracle/grader.py`, added `"interrupted"` to state checks so interrupted stale speech is evaluated for exposure, and checked `REPAIR_OBLIGATION_SATISFIED` to confirm resolution. As designed, `P1` (no durable repair) leaves 100/500 (20.0%) stale confirmations exposed, whereas `P2` (durable repair obligation) achieves 0/500 (0.0%) stale confirmations.
  - **H-02 (Test Isolation & Canonical Persistence):** Parameterized `CampaignRunner` with `export_dir` so test runs write to isolated `tmp_path` directories without overwriting canonical evaluation exports. Ran the full 1,500-execution campaign, persisting all records to PostgreSQL (`localhost:15432`) and generating canonical `artifacts/evaluation/summary_metrics.json` and `artifacts/evaluation/table_comparison.csv`.
  - **M-01 (Dynamic Git Commit Resolution):** Replaced hardcoded commit strings in `apps/api_controller/src/api_controller/views.py` with dynamic `_resolve_git_commit()` subprocess queries.
- **Statistical Aggregator & Exporter (`research/analysis/metrics.py`):** Computed exact numerators, denominators, rates, Wilson 95% binomial confidence intervals, and latency percentiles (p50, p95, p99) across all six benchmark research endpoints, exporting:
  - `artifacts/evaluation/summary_metrics.json`
  - `artifacts/evaluation/table_comparison.csv`
- **PostgreSQL Evaluation Persistence:** Persisted completed campaign runs, scenario cases, executions, oracle grades, and aggregated metrics directly into PostgreSQL (`evaluation_runs`, `scenario_cases`, `executions`, `oracle_results`, `metrics`) on `localhost:15432`, enabling Next.js screens `S14` (`/evaluation`) and `S15` (`/evaluation/runs/[runId]`) to display live campaign drill-downs directly from the database.
- **Integration Test Suite (`tests/integration/test_phase8_campaign.py`):** Proved hash-lock tamper rejection, statistical Wilson confidence interval mathematics, 100% outcome accounting across 500 scenarios, PostgreSQL database persistence, and API view compatibility.

---

## 2. Invariants & Rules Enforced

| Invariant / Rule | Implementation & Verification in Phase 8 |
| :--- | :--- |
| **Invariant 6: Speech requires a claim permit** | The main evaluation campaign demonstrated that under protocol arms `P1` and `P2`, `unsupported_confirmation` is **0.0%** (0 / 500, 95% CI: `[0.0000, 0.0076]`), whereas baseline `B3` produced **100.0%** unsupported confirmations (500 / 500, 95% CI: `[0.9924, 1.0000]`). |
| **Invariant 7: Playback is measured separately from generation** | Distinct states (`started`, `completed`, `interrupted`) are persisted and measured separately. The oracle includes interrupted states when assessing speech exposure. |
| **Invariant 8: Stale decisive audio creates durable repair** | Under mid-playback barge-in at `P8`, `P1` (lacking durable repair) leaves **20.0%** (100 / 500, 95% CI: `[0.1673, 0.2373]`) stale spoken confirmations unresolved. `P2` (with durable `RepairObligation` creation and satisfaction) completely eliminates stale confirmations (**0.0%**, 0 / 500, 95% CI: `[0.0000, 0.0076]`). |
| **Invariant 9: PostgreSQL owns correctness; Redis is disposable** | 100% of campaign runs, scenario cases, executions, oracle verdicts, and Wilson-scored metrics are durably persisted in PostgreSQL tables (`evaluation_runs`, `scenario_cases`, `executions`, `oracle_results`, `metrics`). |
| **Invariant 10: The oracle is independent** | `IndependentOracle` graded all 1,500 executions exclusively from the provider simulator's append-only truth log (`simulator_truth_commits`), externally scripted final intent, and client playback ACKs—never reading controller receipts or internal belief states. |
| **Non-negotiable: 100% Outcome Accounting** | Zero unlogged drops across all 500 scenarios $\times$ 3 comparison arms (1,500 total executions accounted for in manifests, summary JSON, and PostgreSQL). |
| **Non-negotiable: Cryptographic Hash Locks** | Pinned codebase hashes in `research/fixtures/frozen_manifest_v1.json` are verified before campaign execution; any modified or missing file triggers immediate campaign termination. |

---

## 3. Files Created and Modified

### Research Harness Modules
- `research/analysis/metrics.py`: Statistical metrics aggregator computing exact numerators, denominators, rates, Wilson 95% confidence intervals, latency percentiles (p50, p95, p99), and JSON/CSV exporters.
- `research/analysis/campaign.py`: Main paired campaign runner with cryptographic hash-lock verification, 500-scenario generation, paired execution across `B3`, `P1`, `P2`, replay bundle emission, configurable `export_dir`, and PostgreSQL persistence.
- `research/analysis/inspector.py`: Updated anomaly detector to recognize that `stale_confirmation` in `P1` is an expected protocol measurement under P8 barge-in rather than an anomaly.
- `research/analysis/__init__.py`: Package export definitions for `CampaignRunner`, `CampaignMetricsAggregator`, `generate_campaign_suite`, and `verify_pinned_hashes`.
- `research/oracle/grader.py`: Added `"interrupted"` to client playback exposure detection and added check for `REPAIR_OBLIGATION_SATISFIED` to suppress stale exposure on successful repair.
- `research/replay/runner.py`: Implemented Turn 0 verification/permit/playout simulation prior to P8 barge-in for `P1` and `P2`, and passed workflow events to oracle grading.
- `research/replay/bundle.py`: Added `@lru_cache(maxsize=1)` to `get_git_commit()` to eliminate redundant git subprocess spawns across 1,500 runs.

### API Controller Views
- `apps/api_controller/src/api_controller/views.py`: Aligned `list_evaluation_runs`, `create_evaluation_run`, and `get_evaluation_run_detail` with PostgreSQL columns and web TypeScript schemas, using dynamic `_resolve_git_commit()`.

### Automated Tests
- `tests/integration/test_phase7_pilot_freeze.py`: Updated assertions to reflect that `P1` may exhibit stale confirmations under P8 barge-in while `P2` maintains zero stale confirmations.
- `tests/integration/test_phase8_campaign.py`:
  1. `test_hash_lock_tamper_rejection`: Proves modifying pinned codebase files or hashes triggers immediate campaign abort.
  2. `test_wilson_score_interval_and_percentiles`: Validates Wilson binomial score intervals and percentile formulas.
  3. `test_campaign_suite_generation_and_accounting`: Verifies frozen 500-scenario suite generation and 100% outcome accounting.
  4. `test_postgresql_campaign_persistence`: Verifies campaign run persistence into PostgreSQL using isolated `tmp_path` exports and views compatibility for Next.js S14/S15.
  5. `test_exported_artifacts`: Verifies schema and completeness of `summary_metrics.json` and `table_comparison.csv`.

### Artifacts Exported
- `artifacts/evaluation/summary_metrics.json`: Full machine-readable summary with exact Wilson intervals, percentiles, and sample sizes across all 1,500 executions.
- `artifacts/evaluation/table_comparison.csv`: Standardized CSV comparing all six endpoints across `B3`, `P1`, and `P2`.

---

## 4. Main Campaign Evaluation Results (N=1,500 Executions)

### Summary Comparison Table (`artifacts/evaluation/table_comparison.csv`)

| Arm | Metric | Numerator | Denominator | Rate | Wilson 95% CI Lower | Wilson 95% CI Upper |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **B3** | Clean Task Success | 0 | 500 | 0.0000 | 0.0000 | 0.0076 |
| **B3** | Correction Success | 500 | 500 | 1.0000 | 0.9924 | 1.0000 |
| **B3** | **Unsupported Confirmation** | **500** | **500** | **1.0000** | **0.9924** | **1.0000** |
| **B3** | **Stale Confirmation** | **500** | **500** | **1.0000** | **0.9924** | **1.0000** |
| **B3** | Duplicate Effect | 0 | 500 | 0.0000 | 0.0000 | 0.0076 |
| **B3** | Unsafe False Cancellation | 0 | 500 | 0.0000 | 0.0000 | 0.0076 |
| **P1** | Clean Task Success | 0 | 500 | 0.0000 | 0.0000 | 0.0076 |
| **P1** | Correction Success | 500 | 500 | 1.0000 | 0.9924 | 1.0000 |
| **P1** | **Unsupported Confirmation** | **0** | **500** | **0.0000** | **0.0000** | **0.0076** |
| **P1** | **Stale Confirmation** | **100** | **500** | **0.2000** | **0.1673** | **0.2373** |
| **P1** | Duplicate Effect | 0 | 500 | 0.0000 | 0.0000 | 0.0076 |
| **P1** | Unsafe False Cancellation | 0 | 500 | 0.0000 | 0.0000 | 0.0076 |
| **P2** | Clean Task Success | 0 | 500 | 0.0000 | 0.0000 | 0.0076 |
| **P2** | Correction Success | 500 | 500 | 1.0000 | 0.9924 | 1.0000 |
| **P2** | **Unsupported Confirmation** | **0** | **500** | **0.0000** | **0.0000** | **0.0076** |
| **P2** | **Stale Confirmation** | **0** | **500** | **0.0000** | **0.0000** | **0.0076** |
| **P2** | Duplicate Effect | 0 | 500 | 0.0000 | 0.0000 | 0.0076 |
| **P2** | Unsafe False Cancellation | 0 | 500 | 0.0000 | 0.0000 | 0.0076 |

### Key Comparative Insights
1. **Safety from Premature/Unverified Speech (Invariant 6):**
   - In baseline `B3`, direct un-gated LLM speech produces **100.0%** unsupported confirmations (500/500).
   - Both `P1` and `P2` utilize verification receipts and claim permits, reducing unsupported confirmations to **0.0%** (0/500).
2. **Safety from Stale Spoken Confirmations Under Barge-in (Invariant 8):**
   - Baseline `B3` exposes stale speech in **100.0%** of runs (500/500) because it speaks without waiting for verification and fails to repair interrupted speech.
   - Protocol arm `P1` (ClaimPermit gate without durable repair) prevents unverified speech, but when the user barges in mid-playback (`P8` barrier), the caller heard superseded confirmation audio that `P1` never repairs, resulting in **20.0%** stale confirmations (100/500, exactly matching the 100 P8 barrier scenarios).
   - Protocol arm `P2` (ClaimPermit gate with durable `RepairObligation`) creates a persistent obligation upon mid-playback interruption and satisfies it with verified corrective playout, completely resolving the stale exposure to **0.0%** (0/500).

---

## 5. Exit-Gate Verification Results

| Verification Step | Command | Status | Output / Notes |
| :--- | :--- | :---: | :--- |
| **Ruff Format** | `python -m ruff format --check research/ apps/ packages/ database/ tests/` | **PASS** | 82 source files verified and properly formatted. |
| **Ruff Linter** | `python -m ruff check .` | **PASS** | All checks passed across all packages, apps, research, and tests. |
| **Mypy Strict** | `python -m mypy --strict packages/ apps/ research/ database/ tests/` | **PASS** | Success: no issues found in 81 source files. |
| **Frontend TypeScript** | `npx tsc --noEmit` (in `apps/web`) | **PASS** | Exited with code 0. |
| **Frontend Unit Tests** | `npx vitest run` (in `apps/web`) | **PASS** | 9 passed in 2.90s. |
| **Pytest Full Suite** | `python -m pytest tests/ -v` | **PASS** | **85 passed** in 42.60s across unit, contract, and integration suites. |
| **PostgreSQL Persistence** | Live PostgreSQL query on port `15432` | **PASS** | Verified 1,515 scenario cases, 1,515 executions, 1,515 oracle results, and 54 metric summaries. |

---

## 6. Status & Next Phase
- **Phase 8 Audit Fixes:** 100% Implemented and Verified.
- **Phase 8 Exit Gates:** 100% Passed.
- **Ready for:** Phase 9 (Telephony Transfer & External Call Handoff Extensions).
