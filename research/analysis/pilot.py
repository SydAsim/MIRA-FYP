"""Automated pilot calibration runner for Phase 7.

Executes a paired pilot campaign (30-50 scenarios) across B3, P1, and P2,
spanning core barriers (P1, P2, P3, P5, P8) and fault injection schedules.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from research.oracle.grader import OracleGrade
from research.replay.runner import PairedScenarioRunner
from research.scenario_dsl.dsl import ScenarioDefinition
from research.scenario_dsl.recipes import generate_parameter_correction_recipe


def generate_pilot_suite(count: int = 35) -> list[ScenarioDefinition]:
    """Generate 30-50 diverse paired pilot scenario definitions."""
    if count < 30:
        count = 30
    elif count > 50:
        count = 50

    barriers = ["P1", "P2", "P3", "P5", "P8"]
    faults = [
        "NONE",
        "DROP_RESPONSE",
        "HTTP_5XX",
        "PROCESS_CRASH",
        "CONCURRENT_SLOT_CONFLICT",
        "REDIS_FLUSH",
    ]

    suite: list[ScenarioDefinition] = []
    base_seed = 100

    for i in range(count):
        seed = base_seed + i
        barrier = barriers[i % len(barriers)]
        fault = faults[i % len(faults)]
        initial_hour = 10 + (i % 6)  # 10 to 15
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


class PilotRunner:
    """Orchestrates execution of the full pilot scenario suite across arms."""

    def __init__(self, out_dir: Path = Path("artifacts/replays/pilot")) -> None:
        self.out_dir = out_dir
        self.runner = PairedScenarioRunner(out_dir=self.out_dir)

    def run_pilot(
        self,
        suite: list[ScenarioDefinition] | None = None,
        arms: list[str] | None = None,
        count: int = 35,
    ) -> dict[str, dict[str, OracleGrade]]:
        if suite is None:
            suite = generate_pilot_suite(count=count)
        if arms is None:
            arms = ["B3", "P1", "P2"]

        all_results: dict[str, dict[str, OracleGrade]] = {}

        for scenario in suite:
            results = self.runner.run_paired(scenario=scenario, arms=arms, seed=42)
            all_results[scenario.name] = results

        return all_results


def main() -> None:
    parser = argparse.ArgumentParser(description="MIRA Phase 7 Pilot Calibration Runner")
    parser.add_argument("--count", type=int, default=35, help="Number of pilot scenarios (30-50)")
    parser.add_argument(
        "--out-dir", default="artifacts/replays/pilot", help="Output directory for replay bundles"
    )
    parser.add_argument("--arms", default="B3,P1,P2", help="Comparison arms (e.g. B3,P1,P2)")

    args = parser.parse_args()
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]

    print("\n================================================================================")
    print(f"MIRA Phase 7: Executing Pilot Calibration Campaign ({args.count} Scenarios)")
    print(f"Arms: {arms} | Out Dir: {args.out_dir}")
    print("================================================================================\n")

    pilot = PilotRunner(out_dir=Path(args.out_dir))
    results = pilot.run_pilot(count=args.count, arms=arms)

    print(f"Successfully executed {len(results)} paired scenarios across arms {arms}.")
    print(f"Replay bundles generated in {args.out_dir}")


if __name__ == "__main__":
    main()
