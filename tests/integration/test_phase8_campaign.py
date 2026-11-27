"""Integration tests for Phase 8: Main Paired Evaluation Campaign.

Tests:
1. Cryptographic hash-lock verification and tamper rejection.
2. Statistical Wilson score interval and percentile calculations.
3. 500-scenario suite generation and 100% outcome accounting.
4. PostgreSQL persistence into evaluation_runs, scenario_cases, executions,
   oracle_results, and metrics.
5. API views compatibility for Next.js S14/S15 evaluation screens.
6. Exported artifacts (summary_metrics.json, table_comparison.csv).
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from uuid import UUID

import asyncpg
import pytest
from api_controller.views import get_evaluation_run_detail, list_evaluation_runs

from research.analysis.campaign import (
    CampaignRunner,
    extract_seed,
    generate_campaign_suite,
    verify_pinned_hashes,
)
from research.analysis.metrics import (
    CampaignMetricsAggregator,
    calculate_percentiles,
    wilson_score_interval,
)
from research.oracle.grader import OracleGrade

DB_URL = "postgresql://mira_user:mira_password@localhost:15432/mira_db"


def test_hash_lock_tamper_rejection() -> None:
    """Proves modifying pinned codebase files or hashes triggers immediate campaign abort."""
    # 1. Verification of real manifest passes
    verified = verify_pinned_hashes("research/fixtures/frozen_manifest_v1.json")
    assert len(verified) == 4
    assert "packages/domain/src/domain/models.py" in verified

    # 2. Tampered manifest with altered hash must raise RuntimeError
    with tempfile.NamedTemporaryFile("w+", suffix=".json", delete=False) as tf:
        tampered_manifest = {
            "pinned_codebase_hashes": {
                "packages/domain/src/domain/models.py": "0000000000000000000000000000000000000000000000000000000000000000"
            }
        }
        json.dump(tampered_manifest, tf)
        tampered_path = tf.name

    try:
        with pytest.raises(RuntimeError, match="Cryptographic hash mismatch"):
            verify_pinned_hashes(tampered_path)
    finally:
        Path(tampered_path).unlink(missing_ok=True)

    # 3. Missing file in manifest must raise RuntimeError
    with tempfile.NamedTemporaryFile("w+", suffix=".json", delete=False) as tf2:
        missing_file_manifest = {
            "pinned_codebase_hashes": {
                "non_existent/file/path.py": "8e37d923f077bd1013684d3ac29a46ff8fbc3bf5fe3804942cd9d274fd25d62d"
            }
        }
        json.dump(missing_file_manifest, tf2)
        missing_path = tf2.name

    try:
        with pytest.raises(RuntimeError, match="pinned file missing"):
            verify_pinned_hashes(missing_path)
    finally:
        Path(missing_path).unlink(missing_ok=True)


def test_wilson_score_interval_and_percentiles() -> None:
    """Verifies binomial Wilson confidence intervals and percentile calculations."""
    # Degenerate cases
    assert wilson_score_interval(0, 0) == (0.0, 0.0)

    # 0 successes out of 100
    low0, high0 = wilson_score_interval(0, 100)
    assert low0 == 0.0
    assert 0.035 <= high0 <= 0.040

    # 100 successes out of 100
    low100, high100 = wilson_score_interval(100, 100)
    assert 0.960 <= low100 <= 0.965
    assert high100 == 1.0

    # 50 successes out of 100 (symmetric center)
    low50, high50 = wilson_score_interval(50, 100)
    assert round(low50, 2) == 0.40
    assert round(high50, 2) == 0.60

    # Percentiles
    assert calculate_percentiles([]) == {"p50": 0.0, "p95": 0.0, "p99": 0.0}
    vals = [float(x) for x in range(1, 101)]  # 1 to 100
    p = calculate_percentiles(vals)
    assert p["p50"] == 50.5
    assert 94.0 <= p["p95"] <= 96.0
    assert 98.0 <= p["p99"] <= 100.0


def test_campaign_suite_generation_and_accounting() -> None:
    """Verifies frozen campaign suite generation and 100% outcome accounting."""
    suite = generate_campaign_suite(count=500, seed_start=1000)
    assert len(suite) == 500

    # Seeds span 1000 to 1499
    seeds = [extract_seed(s) for s in suite]
    assert seeds[0] == 1000
    assert seeds[-1] == 1499
    assert len(set(seeds)) == 500

    # Check barrier coverage
    barriers = {b for s in suite for b in s.fault_placement}
    assert {"P1", "P2", "P3", "P5", "P8"}.issubset(barriers)

    # Check aggregator accounting
    aggregator = CampaignMetricsAggregator()
    for i, s in enumerate(suite[:20]):
        for arm in ["B3", "P1", "P2"]:
            is_p = arm.startswith("P")
            grade = OracleGrade(
                scenario_name=s.name,
                system_arm=arm,
                clean_task_success=True,
                correction_success=True,
                unsupported_confirmation=not is_p,
                stale_confirmation=not is_p,
                duplicate_effect=False,
                unsafe_false_cancellation=False,
                verdict="PASS" if is_p else "FAIL",
                active_slots_at_provider=[{"slot": "2026-11-27T16:00:00Z"}],
            )
            aggregator.record_result(grade, duration_ms=150.0 + i)

    summaries = aggregator.compute_all_summaries()
    assert set(summaries.keys()) == {"B3", "P1", "P2"}
    for _arm, summary in summaries.items():
        assert summary.sample_size == 20
        assert summary.clean_task_success.denominator == 20
        assert summary.clean_task_success.rate == 1.0


@pytest.mark.asyncio
async def test_postgresql_campaign_persistence(tmp_path: Path) -> None:
    """Verifies campaign run persistence into PostgreSQL and views compatibility."""
    conn = await asyncpg.connect(DB_URL)
    try:
        # Generate small paired suite
        scenarios = generate_campaign_suite(count=5, seed_start=2000)
        arms = ["B3", "P1", "P2"]

        runner = CampaignRunner(
            manifest_path="research/fixtures/frozen_manifest_v1.json",
            out_dir=str(tmp_path / "replays"),
            db_url=DB_URL,
            export_dir=str(tmp_path / "evaluation"),
        )

        summaries, summary_doc = runner.run_campaign(
            scenarios=scenarios,
            arms=arms,
            count=5,
            seed_start=2000,
            persist_to_db=True,
        )

        assert len(summaries) == 3
        assert summary_doc["accounting_completeness"] == "100%"

        # Query evaluation_runs from DB
        runs = await list_evaluation_runs(conn)
        assert len(runs) >= 3

        # Verify most recent run detail
        latest_run = runs[0]
        run_id = UUID(latest_run["id"])
        detail = await get_evaluation_run_detail(conn, run_id)

        assert detail["id"] == str(run_id)
        assert detail["system_arm"] in ["B3", "P1", "P2"]
        assert len(detail["metrics"]) >= 6

        # Verify scenario cases and executions in DB
        cases = await conn.fetch(
            "SELECT * FROM scenario_cases WHERE evaluation_run_id = $1;", run_id
        )
        assert len(cases) == 5

        case_id = cases[0]["id"]
        execs = await conn.fetch("SELECT * FROM executions WHERE scenario_case_id = $1;", case_id)
        assert len(execs) == 1

        exec_id = execs[0]["id"]
        oracle_res = await conn.fetch(
            "SELECT * FROM oracle_results WHERE execution_id = $1;", exec_id
        )
        assert len(oracle_res) == 1
        assert oracle_res[0]["grade"] in ["PASS", "FAIL"]

    finally:
        await conn.close()


def test_exported_artifacts() -> None:
    """Verifies that summary_metrics.json and table_comparison.csv are properly exported."""
    summary_path = Path("artifacts/evaluation/summary_metrics.json")
    csv_path = Path("artifacts/evaluation/table_comparison.csv")

    assert summary_path.is_file(), "summary_metrics.json must be generated"
    assert csv_path.is_file(), "table_comparison.csv must be generated"

    with open(summary_path, encoding="utf-8") as f:
        data = json.load(f)

    assert data["campaign_name"] == "MIRA Main Paired Evaluation Campaign"
    assert data["accounting_completeness"] == "100%"
    assert "B3" in data["arms"]
    assert "P1" in data["arms"]
    assert "P2" in data["arms"]

    with open(csv_path, encoding="utf-8") as f:
        lines = f.readlines()

    assert len(lines) > 1
    assert "Arm,Metric,Numerator,Denominator,Rate,CI_95_Lower,CI_95_Upper" in lines[0]
