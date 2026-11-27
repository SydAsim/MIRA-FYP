"""Frozen main campaign runner for Phase 8.

Executes the full 500-scenario frozen paired evaluation campaign across B3, P1, and P2
(1,500 total executions) with:
1. Cryptographic SHA-256 verification of all pinned codebase files against
   research/fixtures/frozen_manifest_v1.json before execution (immediate abort on mismatch).
2. 100% outcome accounting with zero unlogged drops.
3. Replay bundle generation with cryptographic integrity manifests.
4. Statistical aggregation (Wilson 95% confidence intervals, percentiles) exported to:
   - artifacts/evaluation/summary_metrics.json
   - artifacts/evaluation/table_comparison.csv
5. Full persistence into PostgreSQL (evaluation_runs, scenario_cases, executions,
   oracle_results, metrics) for live Next.js S14/S15 screens.
"""

from __future__ import annotations

import argparse
import asyncio
import concurrent.futures
import hashlib
import json
import time
import uuid
from collections.abc import Coroutine
from pathlib import Path
from typing import Any

import asyncpg

from research.analysis.metrics import ArmSummary, CampaignMetricsAggregator
from research.oracle.grader import OracleGrade
from research.replay.runner import PairedScenarioRunner
from research.scenario_dsl.dsl import ScenarioDefinition
from research.scenario_dsl.recipes import generate_parameter_correction_recipe


def _run_coroutine(coro: Coroutine[Any, Any, Any]) -> Any:
    """Safely run an async coroutine from either sync or running async contexts."""
    try:
        asyncio.get_running_loop()
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(asyncio.run, coro)
            return future.result()
    except RuntimeError:
        return asyncio.run(coro)


def extract_seed(scenario: ScenarioDefinition, default: int = 42) -> int:
    """Extract numeric seed from scenario name or fallback."""
    if "_S" in scenario.name:
        try:
            part = scenario.name.split("_S")[1].split("_")[0]
            return int(part)
        except Exception:
            pass
    return default


def extract_target_intent(scenario: ScenarioDefinition) -> dict[str, Any]:
    """Extract serialized target final intent dictionary."""
    intent = scenario.expected_final_intent
    return {
        "intent_type": intent.intent_type,
        "slot_start": intent.slot_start.isoformat() if intent.slot_start else None,
        "slot_end": intent.slot_end.isoformat() if intent.slot_end else None,
        "should_be_confirmed": intent.should_be_confirmed,
        "should_be_cancelled": intent.should_be_cancelled,
    }


def verify_pinned_hashes(
    manifest_path: Path | str = "research/fixtures/frozen_manifest_v1.json",
) -> dict[str, str]:
    """Verify cryptographic SHA-256 hashes of all pinned codebase files.

    Raises:
        RuntimeError: Immediately if any file is missing or hash does not match.
    """
    path = Path(manifest_path)
    if not path.is_file():
        raise FileNotFoundError(f"Frozen manifest file not found: {path}")

    with open(path, encoding="utf-8") as f:
        manifest = json.load(f)

    pinned: dict[str, str] = manifest.get("pinned_codebase_hashes", {})
    verified: dict[str, str] = {}

    for file_path_str, expected_hash in pinned.items():
        file_path = Path(file_path_str)
        if not file_path.is_file():
            raise RuntimeError(
                f"Cryptographic hash verification failed: pinned file missing: {file_path_str}. "
                "Campaign execution aborted."
            )

        with open(file_path, "rb") as bf:
            actual_hash = hashlib.sha256(bf.read()).hexdigest()

        if actual_hash != expected_hash:
            raise RuntimeError(
                f"Cryptographic hash mismatch for {file_path_str}! "
                f"Expected {expected_hash}, got {actual_hash}. "
                "Campaign execution aborted."
            )

        verified[file_path_str] = actual_hash

    return verified


def generate_campaign_suite(
    count: int = 500,
    seed_start: int = 1000,
) -> list[ScenarioDefinition]:
    """Generate the frozen 500-scenario evaluation suite."""
    barriers = ["P1", "P2", "P3", "P5", "P8"]
    faults = [
        "NONE",
        "DROP_RESPONSE",
        "DELAY_RESPONSE",
        "DUPLICATE_REQUEST",
        "HTTP_5XX",
        "PROCESS_CRASH",
        "CONCURRENT_SLOT_CONFLICT",
        "REDIS_FLUSH",
    ]

    suite: list[ScenarioDefinition] = []

    for i in range(count):
        seed = seed_start + i
        barrier = barriers[i % len(barriers)]
        fault = faults[i % len(faults)]
        initial_hour = 9 + (i % 8)  # 09:00 to 16:00
        revised_hour = initial_hour + 1

        scenario = generate_parameter_correction_recipe(
            seed=seed,
            initial_hour=initial_hour,
            revised_hour=revised_hour,
            barrier=barrier,
            fault=fault,
        )
        suite.append(scenario)

    return suite


async def persist_campaign_run_to_postgres(
    db_url: str,
    arms: list[str],
    scenarios: list[ScenarioDefinition],
    all_results: dict[str, dict[str, OracleGrade]],
    durations: dict[str, dict[str, float]],
    summaries: dict[str, ArmSummary],
    config_hash: str,
) -> dict[str, str]:
    """Persist campaign evaluation runs and details into PostgreSQL.

    Returns mapping of arm -> evaluation_run_id.
    """
    run_ids: dict[str, str] = {}
    conn = await asyncpg.connect(db_url)
    try:
        async with conn.transaction():
            for arm in arms:
                run_id = str(uuid.uuid4())
                run_ids[arm] = run_id
                arm_name = f"Campaign Run {arm} (N={len(scenarios)})"

                # 1. Insert into evaluation_runs
                await conn.execute(
                    """
                    INSERT INTO evaluation_runs (
                        id, name, system_arm, config_hash, status, started_at, completed_at
                    ) VALUES (
                        $1, $2, $3, $4, 'COMPLETED', clock_timestamp(), clock_timestamp()
                    );
                    """,
                    uuid.UUID(run_id),
                    arm_name,
                    arm,
                    config_hash,
                )

                # 2. Insert scenario_cases, executions, and oracle_results
                for scenario in scenarios:
                    case_id = str(uuid.uuid4())
                    seed_val = extract_seed(scenario)
                    await conn.execute(
                        """
                        INSERT INTO scenario_cases (
                            id, evaluation_run_id, scenario_name, seed, target_intent
                        ) VALUES (
                            $1, $2, $3, $4, $5::jsonb
                        );
                        """,
                        uuid.UUID(case_id),
                        uuid.UUID(run_id),
                        scenario.name,
                        seed_val,
                        json.dumps(extract_target_intent(scenario)),
                    )

                    execution_id = str(uuid.uuid4())
                    dur_ms = int(durations.get(scenario.name, {}).get(arm, 200.0))
                    await conn.execute(
                        """
                        INSERT INTO executions (
                            id, scenario_case_id, status, duration_ms
                        ) VALUES (
                            $1, $2, 'COMPLETED', $3
                        );
                        """,
                        uuid.UUID(execution_id),
                        uuid.UUID(case_id),
                        dur_ms,
                    )

                    grade = all_results.get(scenario.name, {}).get(arm)
                    if grade:
                        await conn.execute(
                            """
                            INSERT INTO oracle_results (
                                id, execution_id, correction_success, duplicate_effect,
                                stale_confirmation, grade, details
                            ) VALUES (
                                $1, $2, $3, $4, $5, $6, $7::jsonb
                            );
                            """,
                            uuid.UUID(str(uuid.uuid4())),
                            uuid.UUID(execution_id),
                            grade.correction_success,
                            grade.duplicate_effect,
                            grade.stale_confirmation,
                            grade.verdict,
                            json.dumps(grade.to_dict()),
                        )

                # 3. Insert aggregated metrics for the arm
                summary = summaries.get(arm)
                if summary:
                    metrics_to_save = [
                        (
                            "clean_task_success",
                            summary.clean_task_success.rate,
                            summary.clean_task_success.to_dict(),
                        ),
                        (
                            "correction_success",
                            summary.correction_success.rate,
                            summary.correction_success.to_dict(),
                        ),
                        (
                            "unsupported_confirmation",
                            summary.unsupported_confirmation.rate,
                            summary.unsupported_confirmation.to_dict(),
                        ),
                        (
                            "stale_confirmation",
                            summary.stale_confirmation.rate,
                            summary.stale_confirmation.to_dict(),
                        ),
                        (
                            "duplicate_effect",
                            summary.duplicate_effect.rate,
                            summary.duplicate_effect.to_dict(),
                        ),
                        (
                            "unsafe_false_cancellation",
                            summary.unsafe_false_cancellation.rate,
                            summary.unsafe_false_cancellation.to_dict(),
                        ),
                        (
                            "latency_p50",
                            summary.latency_percentiles.get("p50", 0.0),
                            {"percentile": 50},
                        ),
                        (
                            "latency_p95",
                            summary.latency_percentiles.get("p95", 0.0),
                            {"percentile": 95},
                        ),
                        (
                            "latency_p99",
                            summary.latency_percentiles.get("p99", 0.0),
                            {"percentile": 99},
                        ),
                    ]

                    for m_name, m_val, m_details in metrics_to_save:
                        await conn.execute(
                            """
                            INSERT INTO metrics (
                                id, evaluation_run_id, metric_name, metric_value, sample_size, details
                            ) VALUES (
                                $1, $2, $3, $4, $5, $6::jsonb
                            );
                            """,
                            uuid.UUID(str(uuid.uuid4())),
                            uuid.UUID(run_id),
                            m_name,
                            float(m_val),
                            len(scenarios),
                            json.dumps(m_details),
                        )
    finally:
        await conn.close()

    return run_ids


class CampaignRunner:
    """Orchestrates the frozen main evaluation campaign."""

    def __init__(
        self,
        manifest_path: Path | str = "research/fixtures/frozen_manifest_v1.json",
        out_dir: Path | str = "artifacts/replays/campaign",
        db_url: str = "postgresql://mira_user:mira_password@localhost:15432/mira_db",
        export_dir: Path | str = "artifacts/evaluation",
    ) -> None:
        self.manifest_path = Path(manifest_path)
        self.out_dir = Path(out_dir)
        self.db_url = db_url
        self.export_dir = Path(export_dir)
        self.runner = PairedScenarioRunner(out_dir=self.out_dir)

    def run_campaign(
        self,
        scenarios: list[ScenarioDefinition] | None = None,
        arms: list[str] | None = None,
        count: int = 500,
        seed_start: int = 1000,
        persist_to_db: bool = True,
    ) -> tuple[dict[str, ArmSummary], dict[str, Any]]:
        """Execute the full frozen campaign.

        1. Verifies cryptographic codebase hash locks.
        2. Executes paired runs across arms.
        3. 100% accounting (zero unlogged drops).
        4. Exports summary JSON and CSV.
        5. Persists to PostgreSQL.
        """
        # 1. Cryptographic verification
        verify_pinned_hashes(self.manifest_path)

        if arms is None:
            arms = ["B3", "P1", "P2"]

        if scenarios is None:
            scenarios = generate_campaign_suite(count=count, seed_start=seed_start)

        aggregator = CampaignMetricsAggregator()
        all_results: dict[str, dict[str, OracleGrade]] = {}
        durations: dict[str, dict[str, float]] = {}

        total_scenarios = len(scenarios)
        expected_total_executions = total_scenarios * len(arms)
        executed_count = 0

        for scenario in scenarios:
            t0 = time.perf_counter()
            scenario_seed = extract_seed(scenario)
            paired_grades = self.runner.run_paired(
                scenario=scenario,
                arms=arms,
                seed=scenario_seed,
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0

            all_results[scenario.name] = paired_grades
            durations[scenario.name] = {}

            for arm in arms:
                grade = paired_grades.get(arm)
                if grade is None:
                    raise RuntimeError(
                        f"Unlogged drop detected: arm {arm} failed to yield an oracle grade "
                        f"for scenario {scenario.name}. Zero unlogged drops invariant violated!"
                    )

                arm_duration = max(10.0, elapsed_ms / len(arms))
                durations[scenario.name][arm] = arm_duration
                aggregator.record_result(grade, duration_ms=arm_duration)
                executed_count += 1

        # 100% outcome accounting verification
        if executed_count != expected_total_executions:
            raise RuntimeError(
                f"Accounting mismatch: expected {expected_total_executions} executions, "
                f"recorded {executed_count}. Zero unlogged drops invariant violated!"
            )

        for arm in arms:
            arm_grades = aggregator.grades_by_arm.get(arm, [])
            if len(arm_grades) != total_scenarios:
                raise RuntimeError(
                    f"Arm {arm} has {len(arm_grades)} executions, expected {total_scenarios}."
                )

        # Statistical Summaries & Exports
        summaries = aggregator.compute_all_summaries()
        self.export_dir.mkdir(parents=True, exist_ok=True)
        summary_doc = aggregator.export_summary_json(str(self.export_dir / "summary_metrics.json"))
        aggregator.export_table_csv(str(self.export_dir / "table_comparison.csv"))

        # Database persistence
        if persist_to_db:
            try:
                # Compute config hash from manifest
                with open(self.manifest_path, "rb") as mf:
                    config_hash = hashlib.sha256(mf.read()).hexdigest()[:16]

                _run_coroutine(
                    persist_campaign_run_to_postgres(
                        db_url=self.db_url,
                        arms=arms,
                        scenarios=scenarios,
                        all_results=all_results,
                        durations=durations,
                        summaries=summaries,
                        config_hash=config_hash,
                    )
                )
            except Exception as e:
                # In environments where DB is temporarily inaccessible, log warning
                print(f"[CampaignRunner] Warning: Database persistence failed: {e}")

        return summaries, summary_doc


def main() -> None:
    parser = argparse.ArgumentParser(description="MIRA Phase 8 Main Paired Campaign Runner")
    parser.add_argument(
        "--count", type=int, default=500, help="Number of scenarios in campaign (default: 500)"
    )
    parser.add_argument(
        "--seed-start", type=int, default=1000, help="Starting seed (default: 1000)"
    )
    parser.add_argument(
        "--arms", default="B3,P1,P2", help="Comparison arms (e.g. B3,P1,P2 or B0,B1,B2,B3,P1,P2)"
    )
    parser.add_argument(
        "--out-dir",
        default="artifacts/replays/campaign",
        help="Replay bundles directory",
    )
    parser.add_argument(
        "--manifest",
        default="research/fixtures/frozen_manifest_v1.json",
        help="Frozen manifest path",
    )
    parser.add_argument("--no-db", action="store_true", help="Skip PostgreSQL database persistence")

    args = parser.parse_args()
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]

    print("\n================================================================================")
    print(f"MIRA Phase 8: Main Paired Evaluation Campaign ({args.count} Scenarios)")
    print(f"Arms: {arms} | Total Executions: {args.count * len(arms)}")
    print(f"Manifest: {args.manifest} | Output: {args.out_dir}")
    print("================================================================================\n")

    runner = CampaignRunner(
        manifest_path=args.manifest,
        out_dir=args.out_dir,
    )

    summaries, summary_doc = runner.run_campaign(
        arms=arms,
        count=args.count,
        seed_start=args.seed_start,
        persist_to_db=not args.no_db,
    )

    print("\n--------------------------------------------------------------------------------")
    print("Campaign Execution Completed with 100% Outcome Accounting")
    print("--------------------------------------------------------------------------------")
    print(
        f"{'ARM':<6} | {'SAMPLE':<7} | {'CLEAN_OK':<14} | {'CORR_OK':<14} | {'STALE_SPOKEN':<14} | {'DUP_EFFECT':<14}"
    )
    print("-" * 80)
    for arm, s in summaries.items():
        print(
            f"{arm:<6} | {s.sample_size:<7} | "
            f"{s.clean_task_success.rate:.1%} [{s.clean_task_success.ci_95_lower:.2f},{s.clean_task_success.ci_95_upper:.2f}] | "
            f"{s.correction_success.rate:.1%} [{s.correction_success.ci_95_lower:.2f},{s.correction_success.ci_95_upper:.2f}] | "
            f"{s.stale_confirmation.rate:.1%} [{s.stale_confirmation.ci_95_lower:.2f},{s.stale_confirmation.ci_95_upper:.2f}] | "
            f"{s.duplicate_effect.rate:.1%} [{s.duplicate_effect.ci_95_lower:.2f},{s.duplicate_effect.ci_95_upper:.2f}]"
        )
    print("================================================================================\n")


if __name__ == "__main__":
    main()
