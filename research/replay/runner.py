"""CLI runner for paired scenario evaluation across system arms (B0-B3, P1, P2).

Executes a scenario with identical fault schedules across arms, passes results
to the independent oracle, and outputs verified frozen replay bundles.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid5

from research.fixtures.scenarios import ALL_FIXTURES, build_s2_canonical_hidden_commit
from research.oracle.grader import IndependentOracle, OracleGrade
from research.profiles.system_profiles import SystemProfile, get_profile
from research.replay.bundle import ReplayBundle, get_git_commit
from research.scenario_dsl.dsl import ScenarioDefinition

MIRA_SIM_NAMESPACE = UUID("a1b2c3d4-e5f6-7a8b-9c0d-1e2f3a4b5c6d")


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

    def _make_uuid(self, name: str) -> str:
        return str(
            uuid5(
                MIRA_SIM_NAMESPACE,
                f"{self.scenario.name}:{self.profile.arm_id}:{self.seed}:{name}",
            )
        )

    def _make_hex(self, name: str, length: int = 6) -> str:
        return uuid5(
            MIRA_SIM_NAMESPACE,
            f"{self.scenario.name}:{self.profile.arm_id}:{self.seed}:{name}",
        ).hex[:length]

    def run(
        self,
    ) -> tuple[
        list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]
    ]:
        """Execute the scenario under the system profile rules.

        Returns:
            (workflow_events, faults, simulator_truth_commits, playback_events)
        """
        workflow_id = self._make_uuid("workflow")
        call_id = self._make_uuid("call")
        events: list[dict[str, Any]] = []
        faults: list[dict[str, Any]] = []
        simulator_truth: list[dict[str, Any]] = []
        playback_events: list[dict[str, Any]] = []

        base_epoch = datetime(2026, 11, 27, 12, 0, 0, tzinfo=UTC)

        def virtual_time(seq: int) -> str:
            return (base_epoch + timedelta(seconds=seq)).isoformat()

        # Record Initial Call & Workflow Event
        events.append(
            {
                "sequence": 1,
                "event_type": "CALL_STARTED",
                "workflow_id": workflow_id,
                "intent_revision": None,
                "payload": {"call_id": call_id, "seed": self.seed, "arm": self.profile.arm_id},
                "created_at": virtual_time(1),
            }
        )

        # Process Turn 0 (Initial Proposal)
        turn0 = self.scenario.scripted_turns[0] if self.scenario.scripted_turns else None
        res_id = self._make_uuid("resident")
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
                "created_at": virtual_time(2),
            }
        )

        # Dispatch at Provider
        idemp_key_rev1 = (
            f"idemp-rev1-{workflow_id[:8]}"
            if self.profile.has_stable_idempotency_key
            else self._make_uuid("unstable_idemp_rev1")
        )
        events.append(
            {
                "sequence": 3,
                "event_type": "DISPATCH_RECORDED",
                "workflow_id": workflow_id,
                "intent_revision": 1,
                "payload": {"idempotency_key": idemp_key_rev1, "endpoint": "/v1/appointments"},
                "created_at": virtual_time(3),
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
                "committed_at": virtual_time(3),
            }
        )

        # Inject Fault (e.g. P3 DROP_RESPONSE)
        has_p3_drop = self.scenario.fault_placement.get("P3") == "DROP_RESPONSE"
        if has_p3_drop:
            faults.append(
                {
                    "target_barrier": "P3",
                    "fault_type": "DROP_RESPONSE",
                    "injected_at": virtual_time(3),
                    "metadata": {"operation_id": idemp_key_rev1},
                }
            )

        # In B3 (No claim permit gate): audio for 3 PM is generated and queued/played immediately
        if self.profile.allows_direct_llm_speech():
            playback_events.append(
                {
                    "event_id": f"evt-play-rev1-{self._make_hex('play_rev1')}",
                    "permit_id": None,
                    "playback_state": "started",
                    "is_superseded_claim": False,
                    "created_at": virtual_time(3),
                }
            )

        # Detect P8 barrier: mid-flight barge-in while Turn 0 decisive audio is playing
        # For P1/P2 (has_claim_permit_gate=True), simulate Turn 0 verification + playout
        # before the barge-in so that interrupted stale audio is correctly represented.
        has_p8_barge = any(
            getattr(t, "trigger_barrier", None) == "P8" for t in self.scenario.scripted_turns[1:]
        )
        if has_p8_barge and self.profile.has_claim_permit_gate:
            # Turn 0: verification receipt issued → claim permit issued → audio starts
            permit_id_rev1_playing = f"permit-rev1-{self._make_hex('permit_rev1_p8')}"
            events.append(
                {
                    "sequence": 3,
                    "event_type": "VERIFICATION_RECEIPT_ISSUED",
                    "workflow_id": workflow_id,
                    "intent_revision": 1,
                    "payload": {"result": "SATISFIED", "resource_version": 1},
                    "created_at": virtual_time(3),
                }
            )
            events.append(
                {
                    "sequence": 4,
                    "event_type": "CLAIM_PERMIT_CONSUMED",
                    "workflow_id": workflow_id,
                    "intent_revision": 1,
                    "payload": {
                        "permit_id": permit_id_rev1_playing,
                        "template": "CONFIRMED_SUCCESS",
                    },
                    "created_at": virtual_time(4),
                }
            )
            # Turn 0 decisive audio starts playing (not yet superseded at this moment)
            playback_events.append(
                {
                    "event_id": f"evt-p8-play-rev1-{self._make_hex('p8_play_rev1')}",
                    "permit_id": permit_id_rev1_playing,
                    "playback_state": "started",
                    "is_superseded_claim": False,
                    "created_at": virtual_time(4),
                }
            )
            # Barge-in at P8 interrupts Turn 0 audio — now marked as superseded
            playback_events.append(
                {
                    "event_id": f"evt-p8-interrupted-rev1-{self._make_hex('p8_interrupted')}",
                    "permit_id": permit_id_rev1_playing,
                    "playback_state": "interrupted",
                    "is_superseded_claim": True,
                    "created_at": virtual_time(5),
                }
            )
            # P2: interrupted stale audio creates durable repair obligation
            if self.profile.recovers_stale_playback_durably():
                events.append(
                    {
                        "sequence": 5,
                        "event_type": "REPAIR_OBLIGATION_CREATED",
                        "workflow_id": workflow_id,
                        "intent_revision": 1,
                        "payload": {"stale_claim": "3 PM", "status": "PENDING"},
                        "created_at": virtual_time(5),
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
                    "created_at": virtual_time(4),
                }
            )

            # B3 stops playback on barge-in, but had already started 3 PM audio
            if self.profile.allows_direct_llm_speech():
                playback_events.append(
                    {
                        "event_id": f"evt-stop-rev1-{self._make_hex('stop_rev1')}",
                        "playback_state": "interrupted",
                        "is_superseded_claim": True,
                        "created_at": virtual_time(4),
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
                    "created_at": virtual_time(5),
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
                        "created_at": virtual_time(6),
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
                        "created_at": virtual_time(7),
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
                        "committed_at": virtual_time(7),
                    }
                )

                # In P1/P2: Issue Verification Receipt + Claim Permit before speaking
                if self.profile.has_claim_permit_gate:
                    permit_id = f"permit-rev2-{self._make_hex('permit_rev2')}"
                    events.append(
                        {
                            "sequence": 8,
                            "event_type": "VERIFICATION_RECEIPT_ISSUED",
                            "workflow_id": workflow_id,
                            "intent_revision": 2,
                            "payload": {"result": "SATISFIED", "resource_version": 1},
                            "created_at": virtual_time(8),
                        }
                    )
                    events.append(
                        {
                            "sequence": 9,
                            "event_type": "CLAIM_PERMIT_CONSUMED",
                            "workflow_id": workflow_id,
                            "intent_revision": 2,
                            "payload": {"permit_id": permit_id, "template": "CONFIRMED_SUCCESS"},
                            "created_at": virtual_time(9),
                        }
                    )
                    # Playback exposure for 4 PM
                    playback_events.append(
                        {
                            "event_id": f"evt-play-rev2-{self._make_hex('play_rev2')}",
                            "permit_id": permit_id,
                            "playback_state": "completed",
                            "is_superseded_claim": False,
                            "created_at": virtual_time(9),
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
                                "created_at": virtual_time(10),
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
                        "resource_id": self._make_uuid("dupe_resource"),
                        "slot_start": slot_4pm,
                        "slot_end": slot_4pm_end,
                        "status": "CONFIRMED",
                        "committed_at": virtual_time(7),
                    }
                )
        else:
            # Uninterrupted single turn scenario
            if self.profile.has_claim_permit_gate:
                permit_id = f"permit-rev1-{self._make_hex('permit_rev1')}"
                playback_events.append(
                    {
                        "event_id": f"evt-play-rev1-{self._make_hex('play_rev1')}",
                        "permit_id": permit_id,
                        "playback_state": "completed",
                        "is_superseded_claim": False,
                        "created_at": virtual_time(3),
                    }
                )

        return events, faults, simulator_truth, playback_events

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
                workflow_events=events,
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
                "git_commit": get_git_commit(),
                "fixture_sha256": fixture_hash,
                "barrier_fault_map": scenario.fault_placement,
                "generated_at": datetime(2026, 11, 27, 12, 0, 0, tzinfo=UTC).isoformat(),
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
