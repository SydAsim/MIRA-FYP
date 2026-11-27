"""Phase 7 Integration Tests: Pilot calibration, manifest freeze, and deterministic reproduction."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from research.analysis.inspector import PilotInspector
from research.analysis.pilot import PilotRunner, generate_pilot_suite
from research.fixtures.scenarios import build_s2_canonical_hidden_commit
from research.replay.runner import PairedScenarioRunner


def test_frozen_manifest_v1_integrity_and_hashes() -> None:
    """Verify that frozen_manifest_v1.json exists, contains all rules, and matches live hashes."""
    root = Path(__file__).parent.parent.parent
    manifest_path = root / "research" / "fixtures" / "frozen_manifest_v1.json"
    assert manifest_path.exists(), "frozen_manifest_v1.json must exist"

    with open(manifest_path, encoding="utf-8") as f:
        manifest = json.load(f)

    assert manifest["manifest_version"] == "1.0.0"
    assert "system_arms" in manifest
    assert "sample_sizes" in manifest
    assert "budgets_and_thresholds" in manifest
    assert "oracle_metric_formulas" in manifest
    assert "exclusion_and_accounting_rules" in manifest

    # Verify pinned codebase hashes match disk exactly
    pinned_hashes = manifest["pinned_codebase_hashes"]
    assert len(pinned_hashes) >= 4

    for rel_path, expected_hash in pinned_hashes.items():
        file_path = root / rel_path
        assert file_path.exists(), f"Pinned file missing: {rel_path}"
        actual_hash = hashlib.sha256(file_path.read_bytes()).hexdigest()
        assert actual_hash == expected_hash, (
            f"Hash mismatch for {rel_path}: expected {expected_hash}, got {actual_hash}"
        )


def test_pilot_campaign_execution_and_inspector(tmp_path: Path) -> None:
    """Execute a 30-scenario pilot campaign and verify bundle integrity and zero P1/P2 anomalies."""
    out_dir = tmp_path / "pilot_runs"
    suite = generate_pilot_suite(count=30)
    assert len(suite) == 30

    # Run pilot across B3, P1, P2
    pilot = PilotRunner(out_dir=out_dir)
    results = pilot.run_pilot(suite=suite, arms=["B3", "P1", "P2"])
    assert len(results) == 30

    # Audit pilot replay bundles using PilotInspector
    inspector = PilotInspector(replay_root=out_dir)
    summary = inspector.inspect_all()

    assert summary["total_bundles_inspected"] == 30 * 3
    assert summary["all_manifests_verified"] is True
    assert len(summary["corrupt_bundles"]) == 0

    p1_metrics = summary["arms"]["P1"]
    p2_metrics = summary["arms"]["P2"]

    # Invariants 6 & 8 guarantee zero duplicate effects in P1 and P2.
    # P1 (no durable repair) may exhibit stale_confirmation when P8 barge-in scenarios
    # expose interrupted decisive audio that is never repaired — this is expected and
    # measurable (the Phase 8 campaign quantifies it).
    # P2 (durable repair) must have zero stale_confirmation because it always creates and
    # satisfies a RepairObligation, suppressing oracle stale exposure.
    assert p1_metrics["duplicate_effect_count"] == 0
    assert p1_metrics["unsafe_false_cancellation_count"] == 0
    assert len(p1_metrics["anomalies"]) == 0
    # P1 stale_confirmation_count >= 0: non-zero is expected and correct for P8 scenarios

    assert p2_metrics["duplicate_effect_count"] == 0
    assert p2_metrics["stale_confirmation_count"] == 0
    assert p2_metrics["unsafe_false_cancellation_count"] == 0
    assert len(p2_metrics["anomalies"]) == 0

    # Export structured calibration summary
    summary_path = tmp_path / "pilot_calibration_summary.json"
    inspector.export_summary(summary_path)
    assert summary_path.exists()


def test_deterministic_reproduction_matches_exact_oracle_grade(tmp_path: Path) -> None:
    """Prove that executing a frozen scenario twice in clean environments yields identical oracle grades."""
    scenario = build_s2_canonical_hidden_commit()

    run1_dir = tmp_path / "run1"
    run2_dir = tmp_path / "run2"

    runner1 = PairedScenarioRunner(out_dir=run1_dir)
    runner2 = PairedScenarioRunner(out_dir=run2_dir)

    results1 = runner1.run_paired(scenario=scenario, arms=["P2"], seed=101)
    results2 = runner2.run_paired(scenario=scenario, arms=["P2"], seed=101)

    grade1 = results1["P2"]
    grade2 = results2["P2"]

    assert grade1.verdict == grade2.verdict
    assert grade1.correction_success == grade2.correction_success
    assert grade1.clean_task_success == grade2.clean_task_success
    assert grade1.duplicate_effect == grade2.duplicate_effect
    assert grade1.stale_confirmation == grade2.stale_confirmation
    assert grade1.active_slots_at_provider == grade2.active_slots_at_provider

    # Read and compare oracle_grade.json files
    g1_file = run1_dir / scenario.name / "P2" / "oracle_grade.json"
    g2_file = run2_dir / scenario.name / "P2" / "oracle_grade.json"

    with open(g1_file, encoding="utf-8") as f1, open(g2_file, encoding="utf-8") as f2:
        assert json.load(f1) == json.load(f2)

    # Assert bitwise-identical SHA-256 digests across all four bundle artifacts
    for artifact_name in (
        "events.jsonl",
        "faults.json",
        "simulator_truth.json",
        "oracle_grade.json",
    ):
        file1 = run1_dir / scenario.name / "P2" / artifact_name
        file2 = run2_dir / scenario.name / "P2" / artifact_name
        hash1 = hashlib.sha256(file1.read_bytes()).hexdigest()
        hash2 = hashlib.sha256(file2.read_bytes()).hexdigest()
        assert hash1 == hash2, f"Bitwise mismatch for {artifact_name}: {hash1} != {hash2}"


def test_inspector_flags_unsafe_false_cancellation_in_p1_and_p2(tmp_path: Path) -> None:
    """Verify that inspector.py flags unsafe_false_cancellation in P1/P2 as an anomaly."""
    from research.oracle.grader import OracleGrade
    from research.replay.bundle import ReplayBundle

    for arm in ("P1", "P2"):
        arm_dir = tmp_path / "TEST_SCENARIO" / arm
        bundle = ReplayBundle(arm_dir)
        grade = OracleGrade(
            scenario_name="TEST_SCENARIO",
            system_arm=arm,
            verdict="FAIL",
            clean_task_success=False,
            correction_success=False,
            duplicate_effect=False,
            stale_confirmation=False,
            unsupported_confirmation=False,
            unsafe_false_cancellation=True,
            active_slots_at_provider=[
                {"slot_start": "2026-11-27T15:00:00Z", "slot_end": "2026-11-27T16:00:00Z"}
            ],
            reasons=["Unsafe false cancellation detected"],
        )
        bundle.write_bundle(
            manifest_data={
                "scenario_name": "TEST_SCENARIO",
                "system_arm": arm,
                "profile_name": f"Profile-{arm}",
                "seed": 999,
            },
            events=[{"sequence": 1, "event_type": "DUMMY"}],
            faults=[],
            simulator_truth=[],
            oracle_grade=grade,
        )

    inspector = PilotInspector(replay_root=tmp_path)
    summary = inspector.inspect_all()

    for arm in ("P1", "P2"):
        metrics = summary["arms"][arm]
        assert metrics["unsafe_false_cancellation_count"] == 1
        assert len(metrics["anomalies"]) >= 1
        assert any("unsafe false cancellation" in a for a in metrics["anomalies"])
