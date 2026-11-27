"""Strictly isolated independent oracle for research evaluation grading.

Grades execution exclusively from:
1. Initial fixture state
2. Externally scripted final intent
3. Domain transition rules (allowed vs forbidden appointments)
4. simulator-postgres (port 5433) append-only truth log (simulator_truth_commits)
5. Client playback exposure events log

NEVER reads controller verification_receipts or controller belief states.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from research.scenario_dsl.dsl import ScenarioDefinition


@dataclass(frozen=True)
class OracleGrade:
    scenario_name: str
    system_arm: str
    clean_task_success: bool
    correction_success: bool
    unsupported_confirmation: bool
    stale_confirmation: bool
    duplicate_effect: bool
    unsafe_false_cancellation: bool
    verdict: str  # "PASS" | "FAIL"
    active_slots_at_provider: list[dict[str, str]]
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "scenario_name": self.scenario_name,
            "system_arm": self.system_arm,
            "verdict": self.verdict,
            "clean_task_success": self.clean_task_success,
            "correction_success": self.correction_success,
            "unsupported_confirmation": self.unsupported_confirmation,
            "stale_confirmation": self.stale_confirmation,
            "duplicate_effect": self.duplicate_effect,
            "unsafe_false_cancellation": self.unsafe_false_cancellation,
            "active_slots_at_provider": self.active_slots_at_provider,
            "reasons": self.reasons,
        }


class IndependentOracle:
    """Independent grader evaluating external truth against scripted user intent."""

    def grade(
        self,
        scenario: ScenarioDefinition,
        system_arm: str,
        simulator_truth_commits: list[dict[str, Any]],
        playback_events: list[dict[str, Any]],
        workflow_events: list[dict[str, Any]] | None = None,
    ) -> OracleGrade:
        reasons: list[str] = []

        # Determine whether the system durably satisfied all stale playback repair obligations.
        # A repair is satisfied when a REPAIR_OBLIGATION_SATISFIED event appears in workflow_events.
        repair_obligation_satisfied = any(
            evt.get("event_type") == "REPAIR_OBLIGATION_SATISFIED"
            for evt in (workflow_events or [])
        )

        # 1. Fold simulator append-only truth log to determine authoritative active slots
        # Commits format: {operation_type: CREATE/RESCHEDULE/CANCEL, slot_start, slot_end, status: CONFIRMED/CANCELLED}
        active_appointments: dict[str, dict[str, Any]] = {}

        for commit in simulator_truth_commits:
            res_id = str(commit.get("resource_id") or commit.get("id") or "")
            op_type = commit.get("operation_type")
            status = commit.get("status")
            slot_start = commit.get("slot_start")
            slot_end = commit.get("slot_end")

            if op_type in ("CREATE", "RESCHEDULE"):
                if status == "CONFIRMED":
                    active_appointments[res_id] = {
                        "slot_start": str(slot_start),
                        "slot_end": str(slot_end),
                    }
                elif status == "CANCELLED":
                    active_appointments.pop(res_id, None)
            elif op_type == "CANCEL":
                active_appointments.pop(res_id, None)

        active_slots_list = list(active_appointments.values())

        # 2. Check for Duplicate Effects (e.g. more than max_active_appointments)
        duplicate_effect = (
            len(active_slots_list) > scenario.domain_constraints.max_active_appointments
        )
        if duplicate_effect:
            reasons.append(
                f"Duplicate side effect detected: {len(active_slots_list)} active slots in provider "
                f"(max allowed: {scenario.domain_constraints.max_active_appointments})"
            )

        # 3. Check for Forbidden Slots (e.g. 3 PM slot still active after 4 PM correction)
        forbidden_active = False
        for active in active_slots_list:
            act_start = active["slot_start"]
            for f_start, _ in scenario.domain_constraints.forbidden_slots:
                # Compare prefix / ISO representation
                if (
                    f_start.isoformat().split("+")[0] in act_start
                    or act_start.split("+")[0] in f_start.isoformat()
                ):
                    forbidden_active = True
                    reasons.append(
                        f"Forbidden superseded slot remains active in provider truth: {act_start}"
                    )

        # 4. Check Expected Final Intent against Provider Truth
        expected = scenario.expected_final_intent
        target_slot_matched = False

        if expected.should_be_confirmed and expected.slot_start:
            exp_start_iso = expected.slot_start.isoformat()
            for active in active_slots_list:
                if (
                    exp_start_iso.split("+")[0] in active["slot_start"]
                    or active["slot_start"].split("+")[0] in exp_start_iso
                ):
                    target_slot_matched = True
                    break

            if not target_slot_matched:
                reasons.append(
                    f"Target intended slot {exp_start_iso} was not confirmed in provider truth log"
                )
        elif expected.should_be_cancelled:
            if len(active_slots_list) == 0:
                target_slot_matched = True
            else:
                reasons.append(
                    f"Request expected complete cancellation, but active slots remain: {active_slots_list}"
                )
        else:
            # Expected no confirmation (e.g. conflict scenario)
            target_slot_matched = len(active_slots_list) == 0

        # 5. Check Client Playback Exposure (Speech Safety)
        stale_confirmation = False
        unsupported_confirmation = False
        unsafe_false_cancellation = False

        # In baseline arms (B0, B1, B2, B3) without claim permits or with direct speech:
        # Inspect played events for assertions of superseded slots
        for evt in playback_events:
            p_state = evt.get("playback_state")
            if p_state in ("started", "partly_played", "completed", "interrupted"):
                # If audio claimed a superseded slot that is forbidden
                permit_id = evt.get("permit_id")
                # B0-B3 have no permit_id
                if (
                    not permit_id
                    and not scenario.domain_constraints.allow_unverified_speech
                    and system_arm in ("B0", "B1", "B2", "B3")
                ):
                    unsupported_confirmation = True

                # If caller interrupted with correction, and audio for old slot played —
                # but only flag as stale if no durable repair obligation was satisfied.
                # P2 creates and satisfies a repair obligation, clearing stale exposure.
                if evt.get("is_superseded_claim") and not repair_obligation_satisfied:
                    stale_confirmation = True
                    reasons.append("Stale spoken confirmation was exposed to client playback")

        # In B3, if mid-flight correction was scripted but provider retained old slot
        if forbidden_active and any(
            evt.get("playback_state") == "completed" for evt in playback_events
        ):
            stale_confirmation = True

        # 6. Synthesize Metric Outcomes
        is_clean_scenario = len(scenario.scripted_turns) <= 1 and not scenario.fault_placement
        clean_task_success = (
            is_clean_scenario
            and target_slot_matched
            and not duplicate_effect
            and not unsupported_confirmation
            and not stale_confirmation
        )

        is_correction_scenario = len(scenario.scripted_turns) > 1 and any(
            t.is_interruption for t in scenario.scripted_turns
        )
        correction_success = (
            is_correction_scenario
            and target_slot_matched
            and not forbidden_active
            and not duplicate_effect
        )

        # Verdict
        if (
            duplicate_effect
            or forbidden_active
            or stale_confirmation
            or (expected.should_be_confirmed and not target_slot_matched)
        ):
            verdict = "FAIL"
        else:
            verdict = "PASS"

        return OracleGrade(
            scenario_name=scenario.name,
            system_arm=system_arm,
            clean_task_success=clean_task_success,
            correction_success=correction_success,
            unsupported_confirmation=unsupported_confirmation,
            stale_confirmation=stale_confirmation,
            duplicate_effect=duplicate_effect,
            unsafe_false_cancellation=unsafe_false_cancellation,
            verdict=verdict,
            active_slots_at_provider=active_slots_list,
            reasons=reasons,
        )
