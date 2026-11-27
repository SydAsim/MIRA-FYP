"""Failure trace inspector and replay bundle auditor for Phase 7.

Validates bundle SHA-256 integrity, flags protocol/harness anomalies,
and produces structured pilot calibration summaries.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from research.replay.bundle import ReplayBundle


@dataclass
class ArmCalibrationMetrics:
    total_runs: int = 0
    passed: int = 0
    failed: int = 0
    clean_success_count: int = 0
    correction_success_count: int = 0
    unsupported_confirmation_count: int = 0
    stale_confirmation_count: int = 0
    duplicate_effect_count: int = 0
    unsafe_false_cancellation_count: int = 0
    anomalies: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_runs": self.total_runs,
            "passed": self.passed,
            "failed": self.failed,
            "clean_success_rate": self.clean_success_count / self.total_runs
            if self.total_runs
            else 0.0,
            "correction_success_rate": self.correction_success_count / self.total_runs
            if self.total_runs
            else 0.0,
            "unsupported_confirmation_count": self.unsupported_confirmation_count,
            "stale_confirmation_count": self.stale_confirmation_count,
            "duplicate_effect_count": self.duplicate_effect_count,
            "unsafe_false_cancellation_count": self.unsafe_false_cancellation_count,
            "anomalies": self.anomalies,
        }


class PilotInspector:
    """Inspects pilot replay bundles, verifies cryptographic integrity, and aggregates metrics."""

    def __init__(self, replay_root: Path) -> None:
        self.replay_root = replay_root

    def inspect_all(self) -> dict[str, Any]:
        """Audit all scenario directories and arms under replay_root."""
        manifest_verifications: dict[str, bool] = {}
        arm_metrics: dict[str, ArmCalibrationMetrics] = {
            "B3": ArmCalibrationMetrics(),
            "P1": ArmCalibrationMetrics(),
            "P2": ArmCalibrationMetrics(),
        }
        total_bundles_inspected = 0
        corrupt_bundles: list[str] = []

        if not self.replay_root.exists():
            return {
                "error": f"Directory not found: {self.replay_root}",
                "total_bundles_inspected": 0,
            }

        # Scan scenario subdirectories
        for scenario_dir in sorted(self.replay_root.iterdir()):
            if not scenario_dir.is_dir():
                continue

            for arm_dir in sorted(scenario_dir.iterdir()):
                if not arm_dir.is_dir():
                    continue

                arm_name = arm_dir.name
                bundle_path_str = f"{scenario_dir.name}/{arm_name}"
                bundle = ReplayBundle(arm_dir)

                # 1. Verify cryptographic SHA-256 integrity
                is_valid = bundle.verify_bundle()
                manifest_verifications[bundle_path_str] = is_valid
                total_bundles_inspected += 1

                if not is_valid:
                    corrupt_bundles.append(bundle_path_str)
                    continue

                # 2. Read oracle grade
                grade_file = arm_dir / "oracle_grade.json"
                if not grade_file.exists():
                    corrupt_bundles.append(f"{bundle_path_str} (missing oracle_grade.json)")
                    continue

                with open(grade_file, encoding="utf-8") as f:
                    grade = json.load(f)

                if arm_name not in arm_metrics:
                    arm_metrics[arm_name] = ArmCalibrationMetrics()

                m = arm_metrics[arm_name]
                m.total_runs += 1

                if grade.get("verdict") == "PASS":
                    m.passed += 1
                else:
                    m.failed += 1

                if grade.get("clean_task_success"):
                    m.clean_success_count += 1
                if grade.get("correction_success"):
                    m.correction_success_count += 1
                if grade.get("unsupported_confirmation"):
                    m.unsupported_confirmation_count += 1
                if grade.get("stale_confirmation"):
                    m.stale_confirmation_count += 1
                if grade.get("duplicate_effect"):
                    m.duplicate_effect_count += 1
                if grade.get("unsafe_false_cancellation"):
                    m.unsafe_false_cancellation_count += 1

                # 3. Anomaly detection:
                # - Both P1 and P2 must never have duplicate effects, unsupported confirmations, or unsafe false cancellations.
                # - P2 must additionally never have stale confirmations (guaranteed by Invariant 8 durable repair).
                #   (P1 lacks durable repair obligations by design, so stale confirmations under P8 barge-in are expected measurements, not anomalies.)
                if arm_name in ("P1", "P2"):
                    if grade.get("duplicate_effect"):
                        m.anomalies.append(f"Unexpected duplicate effect in {bundle_path_str}")
                    if grade.get("unsupported_confirmation"):
                        m.anomalies.append(
                            f"Unexpected unsupported confirmation in {bundle_path_str}"
                        )
                    if grade.get("unsafe_false_cancellation"):
                        m.anomalies.append(
                            f"Unexpected unsafe false cancellation in {bundle_path_str}"
                        )
                if arm_name == "P2" and grade.get("stale_confirmation"):
                    m.anomalies.append(f"Unexpected stale confirmation in {bundle_path_str}")

        summary = {
            "total_bundles_inspected": total_bundles_inspected,
            "intact_bundles_count": total_bundles_inspected - len(corrupt_bundles),
            "corrupt_bundles": corrupt_bundles,
            "all_manifests_verified": len(corrupt_bundles) == 0 and total_bundles_inspected > 0,
            "arms": {arm: m.to_dict() for arm, m in arm_metrics.items()},
        }
        return summary

    def export_summary(self, destination: Path) -> Path:
        """Write structured summary JSON to destination."""
        summary = self.inspect_all()
        destination.parent.mkdir(parents=True, exist_ok=True)
        with open(destination, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)
        return destination
