"""Integration tests for Phase 6 paired execution, independent oracle, and replay bundles."""

from __future__ import annotations

import json
from pathlib import Path

import asyncpg
import pytest

from research.fixtures.scenarios import build_s2_canonical_hidden_commit
from research.oracle.grader import IndependentOracle
from research.replay.bundle import ReplayBundle
from research.replay.runner import PairedScenarioRunner

SIMULATOR_DB_URL = "postgresql://simulator_user:simulator_password@localhost:5433/simulator_db"


@pytest.mark.asyncio
async def test_paired_scenario_runner_emits_verified_bundles(tmp_path: Path) -> None:
    """Verify PairedScenarioRunner executes B3, P1, P2 and emits verified bundles."""
    scenario = build_s2_canonical_hidden_commit()
    runner = PairedScenarioRunner(out_dir=tmp_path)

    results = runner.run_paired(scenario=scenario, arms=["B3", "P1", "P2"], seed=42)

    assert "B3" in results
    assert "P1" in results
    assert "P2" in results

    # Verify that each generated replay bundle exists and passes integrity check
    for arm_id in ["B3", "P1", "P2"]:
        bundle_dir = tmp_path / scenario.name / arm_id
        bundle = ReplayBundle(bundle_dir)
        assert bundle.verify_bundle(), f"Replay bundle for arm {arm_id} failed verification"

        # Check required files exist
        assert (bundle_dir / "manifest.json").exists()
        assert (bundle_dir / "events.jsonl").exists()
        assert (bundle_dir / "faults.json").exists()
        assert (bundle_dir / "simulator_truth.json").exists()
        assert (bundle_dir / "oracle_grade.json").exists()

        with open(bundle_dir / "manifest.json", encoding="utf-8") as f:
            manifest = json.load(f)
            assert manifest["scenario_name"] == scenario.name
            assert manifest["system_arm"] == arm_id
            assert "bundle_hashes" in manifest


@pytest.mark.asyncio
async def test_oracle_reads_from_live_simulator_postgres() -> None:
    """Verify independent oracle grades live append-only commits from simulator-postgres."""
    try:
        conn = await asyncpg.connect(SIMULATOR_DB_URL, timeout=3.0)
    except Exception:
        pytest.skip("simulator-postgres not reachable on port 5433")

    try:
        rows = await conn.fetch(
            "SELECT id, commit_seq, operation_type, slot_start, slot_end, status FROM simulator_truth_commits ORDER BY commit_seq ASC;"
        )
        truth_commits = [
            {
                "id": str(r["id"]),
                "commit_seq": r["commit_seq"],
                "operation_type": r["operation_type"],
                "slot_start": r["slot_start"].isoformat(),
                "slot_end": r["slot_end"].isoformat(),
                "status": r["status"],
            }
            for r in rows
        ]

        oracle = IndependentOracle()
        scenario = build_s2_canonical_hidden_commit()

        # Grade using live commits from simulator DB
        grade = oracle.grade(
            scenario=scenario,
            system_arm="P2",
            simulator_truth_commits=truth_commits,
            playback_events=[{"permit_id": "permit-rev2", "playback_state": "completed"}],
        )

        assert grade.system_arm == "P2"
        assert isinstance(grade.verdict, str)
        assert isinstance(grade.active_slots_at_provider, list)
    finally:
        await conn.close()
