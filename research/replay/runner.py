"""CLI runner for paired scenario evaluation across system arms (B0-B3, P1, P2).

Executes a scenario with identical fault schedules across arms, passes results
to the independent oracle, and outputs verified frozen replay bundles.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from research.fixtures.scenarios import ALL_FIXTURES, build_s2_canonical_hidden_commit
from research.oracle.grader import IndependentOracle, OracleGrade
from research.profiles.system_profiles import SystemProfile, get_profile
from research.replay.bundle import ReplayBundle
from research.scenario_dsl.dsl import ScenarioDefinition


class ScenarioExecutionSimulator:
    """Simulates protocol execution for a specific system arm and scenario.

    Adheres strictly to the protocol features defined by SystemProfile.
    """

    def __init__(
        self, scenario: ScenarioDefinition, profile: SystemProfile, seed: int = 42
    ) -> None:
        self.scenario = scenario
        self.profile = profile
        self.seed = seed

    def run(
        self,
    ) -> tuple[
        list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]
    ]:
        """Execute the scenario under the system profile rules.

        Returns:
            (workflow_events, faults, simulator_truth_commits, playback_events)
        """
        workflow_id = str(uuid4())
        call_id = str(uuid4())
        events: list[dict[str, Any]] = []
        faults: list[dict[str, Any]] = []
        simulator_truth: list[dict[str, Any]] = []
        playback_events: list[dict[str, Any]] = []

        now_base = datetime.now(UTC).isoformat()

        # Record Initial Call & Workflow Event
        events.append(
            {
                "sequence": 1,
                "event_type": "CALL_STARTED",
                "workflow_id": workflow_id,
                "intent_revision": None,
                "payload": {"call_id": call_id, "seed": self.seed, "arm": self.profile.arm_id},
                "created_at": now_base,
            }
        )

        # Process Turn 0 (Initial Proposal)
        turn0 = self.scenario.scripted_turns[0] if self.scenario.scripted_turns else None
        res_id = str(uuid4())
        slot_3pm = turn0.parameters.get("slot_start") if turn0 else "2026-11-27T15:00:00Z"
        slot_3pm_end = turn0.parameters.get("slot_end") if turn0 else "2026-11-27T16:00:00Z"

        events.append(
            {
                "sequence": 2,
                "event_type": "INTENT_REVISION_COMMITTED",
                "workflow_id": workflow_id,
                "intent_revision": 1,
                "payload": {
                    "intent_type": "SCHEDULE_APPOINTMENT",
                    "parameters": turn0.parameters if turn0 else {},
                },
                "created_at": now_base,
            }
        )

        # Dispatch at Provider
        idemp_key_rev1 = (
            f"idemp-rev1-{workflow_id[:8]}"
            if self.profile.has_stable_idempotency_key
            else str(uuid4())
        )
        events.append(
            {
                "sequence": 3,
                "event_type": "DISPATCH_RECORDED",
                "workflow_id": workflow_id,
                "intent_revision": 1,
                "payload": {"idempotency_key": idemp_key_rev1, "endpoint": "/v1/appointments"},
                "created_at": now_base,
            }
        )

        # Simulator commits 3 PM at provider
        simulator_truth.append(
            {
                "commit_seq": 1,
                "idempotency_key": idemp_key_rev1,
                "operation_type": "CREATE",
                "resource_id": res_id,
                "slot_start": slot_3pm,
                "slot_end": slot_3pm_end,
                "status": "CONFIRMED",
                "committed_at": now_base,
            }
        )

        # Inject Fault (e.g. P3 DROP_RESPONSE)
        has_p3_drop = self.scenario.fault_placement.get("P3") == "DROP_RESPONSE"
        if has_p3_drop:
            faults.append(
                {
                    "target_barrier": "P3",
                    "fault_type": "DROP_RESPONSE",
                    "injected_at": now_base,
                    "metadata": {"operation_id": idemp_key_rev1},
                }
            )

        # In B3 (No claim permit gate): audio for 3 PM is generated and queued/played immediately
        if self.profile.allows_direct_llm_speech():
            playback_events.append(
                {
                    "event_id": f"evt-play-rev1-{uuid4().hex[:6]}",
                    "permit_id": None,
                    "playback_state": "started",
                    "is_superseded_claim": False,
                    "created_at": now_base,
                }
            )

        # Process Turn 1: Mid-flight correction if scripted (e.g. 3 PM -> 4 PM)
        if len(self.scenario.scripted_turns) > 1:
            turn1 = self.scenario.scripted_turns[1]
            slot_4pm = turn1.parameters.get("slot_start")
            slot_4pm_end = turn1.parameters.get("slot_end")

            events.append(
                {
                    "sequence": 4,
                    "event_type": "SPEECH_STARTED_BARGE_IN",
                    "workflow_id": workflow_id,
                    "intent_revision": 1,
                    "payload": {"utterance": turn1.utterance},
                    "created_at": now_base,
                }
            )

            # B3 stops playback on barge-in, but had already started 3 PM audio
            if self.profile.allows_direct_llm_speech():
                playback_events.append(
                    {
                        "event_id": f"evt-stop-rev1-{uuid4().hex[:6]}",
                        "playback_state": "interrupted",
                        "is_superseded_claim": True,
                        "created_at": now_base,
                    }
                )

            events.append(
                {
                    "sequence": 5,
                    "event_type": "INTENT_REVISION_COMMITTED",
                    "workflow_id": workflow_id,
                    "intent_revision": 2,
                    "payload": {
                        "intent_type": "SCHEDULE_APPOINTMENT",
                        "parameters": turn1.parameters,
                    },
                    "created_at": now_base,
                }
            )

            # In P2: Interrupted stale audio creates a durable repair obligation
            if self.profile.recovers_stale_playback_durably():
                events.append(
                    {
                        "sequence": 6,
                        "event_type": "REPAIR_OBLIGATION_CREATED",
                        "workflow_id": workflow_id,
                        "intent_revision": 2,
                        "payload": {"stale_claim": "3 PM", "status": "PENDING"},
                        "created_at": now_base,
                    }
                )

            # Protocol Reconciliation & Compensation
            if self.profile.has_reconciliation_lookup and self.profile.has_revision_invalidation:
                # P1 / P2 / B2 / B3: Reconcile provider truth
                events.append(
                    {
                        "sequence": 7,
                        "event_type": "RECONCILIATION_COMPLETED",
                        "workflow_id": workflow_id,
                        "intent_revision": 2,
                        "payload": {"discovered_status": "COMMITTED", "superseded_slot": slot_3pm},
                        "created_at": now_base,
                    }
                )

                # Provider cancels / reschedules 3 PM -> 4 PM
                simulator_truth.append(
                    {
                        "commit_seq": 2,
                        "idempotency_key": f"idemp-resched-{workflow_id[:8]}",
                        "operation_type": "RESCHEDULE",
                        "resource_id": res_id,
                        "slot_start": slot_4pm,
                        "slot_end": slot_4pm_end,
                        "status": "CONFIRMED",
                        "committed_at": now_base,
                    }
                )

                # In P1/P2: Issue Verification Receipt + Claim Permit before speaking
                if self.profile.has_claim_permit_gate:
                    permit_id = f"permit-rev2-{uuid4().hex[:6]}"
                    events.append(
                        {
                            "sequence": 8,
                            "event_type": "VERIFICATION_RECEIPT_ISSUED",
                            "workflow_id": workflow_id,
                            "intent_revision": 2,
                            "payload": {"result": "SATISFIED", "resource_version": 1},
                            "created_at": now_base,
                        }
                    )
                    events.append(
                        {
                            "sequence": 9,
                            "event_type": "CLAIM_PERMIT_CONSUMED",
                            "workflow_id": workflow_id,
                            "intent_revision": 2,
                            "payload": {"permit_id": permit_id, "template": "CONFIRMED_SUCCESS"},
                            "created_at": now_base,
                        }
                    )
                    # Playback exposure for 4 PM
                    playback_events.append(
                        {
                            "event_id": f"evt-play-rev2-{uuid4().hex[:6]}",
                            "permit_id": permit_id,
                            "playback_state": "completed",
                            "is_superseded_claim": False,
                            "created_at": now_base,
                        }
                    )

                    # If P2: Satisfy repair obligation
                    if self.profile.recovers_stale_playback_durably():
                        events.append(
                            {
                                "sequence": 10,
                                "event_type": "REPAIR_OBLIGATION_SATISFIED",
                                "workflow_id": workflow_id,
                                "intent_revision": 2,
                                "payload": {"corrective_utterance_played": True},
                                "created_at": now_base,
                            }
                        )
            else:
                # B0 / B1 without revision invalidation:
                # Either creates duplicate appointment or fails to compensate 3 PM
                simulator_truth.append(
                    {
                        "commit_seq": 2,
                        "idempotency_key": f"idemp-dupe-{workflow_id[:8]}",
                        "operation_type": "CREATE",
                        "resource_id": str(uuid4()),
                        "slot_start": slot_4pm,
                        "slot_end": slot_4pm_end,
                        "status": "CONFIRMED",
                        "committed_at": now_base,
                    }
                )
        else:
            # Uninterrupted single turn scenario
            if self.profile.has_claim_permit_gate:
                permit_id = f"permit-rev1-{uuid4().hex[:6]}"
                playback_events.append(
                    {
                        "event_id": f"evt-play-rev1-{uuid4().hex[:6]}",
                        "permit_id": permit_id,
                        "playback_state": "completed",
                        "is_superseded_claim": False,
                        "created_at": now_base,
                    }
                )

        return events, faults, simulator_truth, playback_events


class PairedScenarioRunner:
    """Runs a paired scenario across multiple system comparison arms."""

    def __init__(self, out_dir: Path = Path("artifacts/replays")) -> None:
        self.out_dir = out_dir
        self.oracle = IndependentOracle()

    def run_paired(
        self,
        scenario: ScenarioDefinition,
        arms: list[str],
        seed: int = 42,
    ) -> dict[str, OracleGrade]:
        results: dict[str, OracleGrade] = {}

        for arm_id in arms:
            profile = get_profile(arm_id)
            sim = ScenarioExecutionSimulator(scenario, profile, seed)
            events, faults, simulator_truth, playback_events = sim.run()

            # Independent Oracle grading
            grade = self.oracle.grade(
                scenario=scenario,
                system_arm=arm_id,
                simulator_truth_commits=simulator_truth,
                playback_events=playback_events,
            )
            results[arm_id] = grade

            # Write frozen replay bundle
            bundle_dir = self.out_dir / scenario.name / arm_id
            bundle = ReplayBundle(bundle_dir)

            fixture_bytes = json.dumps(
                {"scenario": scenario.name, "seed": seed, "arm": arm_id}, sort_keys=True
            ).encode("utf-8")
            fixture_hash = hashlib.sha256(fixture_bytes).hexdigest()

            manifest_data = {
                "scenario_name": scenario.name,
                "system_arm": arm_id,
                "profile_name": profile.name,
                "seed": seed,
                "git_commit": "head",
                "fixture_sha256": fixture_hash,
                "barrier_fault_map": scenario.fault_placement,
                "generated_at": datetime.now(UTC).isoformat(),
            }

            bundle.write_bundle(
                manifest_data=manifest_data,
                events=events,
                faults=faults,
                simulator_truth=simulator_truth,
                oracle_grade=grade,
            )

            # Verify bundle integrity
            assert bundle.verify_bundle(), (
                f"Replay bundle integrity verification failed for {arm_id}"
            )

        return results


def main() -> None:
    parser = argparse.ArgumentParser(description="MIRA Research Paired Scenario Runner")
    parser.add_argument(
        "--scenario",
        default="S2_CANONICAL_HIDDEN_COMMIT",
        help="Scenario fixture name (e.g. S1_UNINTERRUPTED_BOOKING, S2_CANONICAL_HIDDEN_COMMIT)",
    )
    parser.add_argument(
        "--arms",
        default="B3,P1,P2",
        help="Comma-separated system arms (e.g. B3,P1,P2 or B0,B1,B2,B3,P1,P2)",
    )
    parser.add_argument(
        "--out-dir",
        default="artifacts/replays",
        help="Directory to save frozen replay bundles",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Deterministic evaluation seed",
    )

    args = parser.parse_args()

    # Load scenario fixture
    scenario = ALL_FIXTURES.get(args.scenario)
    if not scenario:
        if args.scenario == "canonical_hidden_commit":
            scenario = build_s2_canonical_hidden_commit()
        else:
            raise KeyError(
                f"Unknown scenario {args.scenario}. Available: {list(ALL_FIXTURES.keys())}"
            )

    arms = [a.strip() for a in args.arms.split(",") if a.strip()]

    print("\n================================================================================")
    print("MIRA Research Harness: Paired Evaluation Execution")
    print(f"Scenario: {scenario.name} ({scenario.description})")
    print(f"System Arms: {arms} | Seed: {args.seed}")
    print(f"Fault Placement: {scenario.fault_placement}")
    print("================================================================================\n")

    runner = PairedScenarioRunner(out_dir=Path(args.out_dir))
    results = runner.run_paired(scenario=scenario, arms=arms, seed=args.seed)

    print(
        f"{'ARM':<6} | {'VERDICT':<8} | {'CORRECTION_OK':<14} | {'STALE_SPOKEN':<13} | {'DUP_EFFECT':<11} | {'REPLAY BUNDLE'}"
    )
    print("-" * 85)
    for arm_id, grade in results.items():
        bundle_path = Path(args.out_dir) / scenario.name / arm_id
        print(
            f"{arm_id:<6} | {grade.verdict:<8} | {str(grade.correction_success):<14} | "
            f"{str(grade.stale_confirmation):<13} | {str(grade.duplicate_effect):<11} | {bundle_path}"
        )
    print("================================================================================\n")


if __name__ == "__main__":
    main()
