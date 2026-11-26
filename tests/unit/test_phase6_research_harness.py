"""Unit tests for Phase 6 research harness components.

Tests:
1. Scenario DSL, fixtures (S1-S5), and recipe generators.
2. P0-P9 Barrier orchestrator and fault scheduler (asyncio.Event based).
3. System profiles (B0, B1, B2, B3, P1, P2).
4. Strictly isolated independent oracle (clean, correction, duplicate, stale speech).
5. Replay bundle generation, SHA-256 hashing, and verification.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path

import pytest

from research.fault_schedules.barriers import BarrierOrchestrator
from research.fault_schedules.scheduler import FaultScheduler
from research.fixtures.scenarios import (
    ALL_FIXTURES,
    SLOT_3PM_START,
    SLOT_4PM_START,
    build_s1_uninterrupted_booking,
    build_s2_canonical_hidden_commit,
    build_s3_retraction,
    build_s4_concurrent_slot_conflict,
    build_s5_worker_failover,
)
from research.oracle.grader import IndependentOracle
from research.profiles.system_profiles import (
    PROFILE_B0,
    PROFILE_B1,
    PROFILE_B2,
    PROFILE_B3,
    PROFILE_P1,
    PROFILE_P2,
    get_profile,
)
from research.replay.bundle import ReplayBundle
from research.scenario_dsl.recipes import generate_parameter_correction_recipe


def test_scenario_fixtures_and_recipes() -> None:
    """Verify all 5 standard scenario fixtures and recipe generators."""
    assert len(ALL_FIXTURES) == 5
    s1 = build_s1_uninterrupted_booking()
    assert s1.name == "S1_UNINTERRUPTED_BOOKING"
    assert s1.expected_final_intent.should_be_confirmed

    s2 = build_s2_canonical_hidden_commit()
    assert s2.name == "S2_CANONICAL_HIDDEN_COMMIT"
    assert len(s2.scripted_turns) == 2
    assert s2.fault_placement.get("P3") == "DROP_RESPONSE"
    assert len(s2.domain_constraints.forbidden_slots) == 1

    s3 = build_s3_retraction()
    assert s3.expected_final_intent.should_be_cancelled

    s4 = build_s4_concurrent_slot_conflict()
    assert s4.fault_placement.get("P2") == "CONCURRENT_SLOT_CONFLICT"

    s5 = build_s5_worker_failover()
    assert s5.fault_placement.get("P3") == "REDIS_FLUSH"

    recipe = generate_parameter_correction_recipe(seed=99, initial_hour=14, revised_hour=15)
    assert "RECIPE_CORRECTION_S99" in recipe.name
    assert recipe.resident.email == "resident_99@example.com"


@pytest.mark.asyncio
async def test_p0_p9_barrier_orchestrator_deterministic_events() -> None:
    """Verify all 10 barriers use asyncio.Event with deterministic pause and release."""
    orch = BarrierOrchestrator()
    assert len(orch.barriers) == 10

    # Unpaused barrier passes immediately
    passed = await orch.wait_at("P1", timeout=0.5)
    assert passed
    assert orch.get_hit_count("P1") == 1

    # Paused barrier blocks until released
    orch.pause_at("P3")
    assert orch.is_paused("P3")

    # Launch task waiting at P3
    task = asyncio.create_task(orch.wait_at("P3", timeout=2.0))
    await asyncio.sleep(0.05)  # Yield loop to allow task to start
    assert not task.done()

    # Release P3
    orch.release("P3")
    passed = await task
    assert passed
    assert orch.get_hit_count("P3") == 1
    assert not orch.is_paused("P3")


def test_fault_scheduler_records_and_rules() -> None:
    """Verify fault scheduler validates allowed fault types and tracks records."""
    sched = FaultScheduler()
    sched.schedule_fault("P3", "DROP_RESPONSE")
    assert sched.active_faults["P3"] == "DROP_RESPONSE"
    assert sched.orchestrator.is_paused("P3")

    with pytest.raises(ValueError, match="Unknown fault_type"):
        sched.schedule_fault("P2", "INVALID_UNKNOWN_FAULT")

    sched.record_injection("P3", "DROP_RESPONSE", {"op_id": "op-123"})
    records = sched.export_fault_records()
    assert len(records) == 1
    assert records[0]["target_barrier"] == "P3"
    assert records[0]["fault_type"] == "DROP_RESPONSE"


def test_system_comparison_profiles_differentiation() -> None:
    """Verify B0-B3 and P1-P2 profile capability matrix."""
    assert not PROFILE_B0.has_stable_idempotency_key
    assert PROFILE_B0.allows_direct_llm_speech()

    assert PROFILE_B1.has_stable_idempotency_key
    assert not PROFILE_B1.has_revision_invalidation
    assert PROFILE_B1.allows_direct_llm_speech()

    assert PROFILE_B2.has_revision_invalidation
    assert not PROFILE_B2.has_playback_exposure_tracking
    assert PROFILE_B2.allows_direct_llm_speech()

    assert PROFILE_B3.has_playback_exposure_tracking
    assert not PROFILE_B3.has_claim_permit_gate
    assert PROFILE_B3.allows_direct_llm_speech()

    assert PROFILE_P1.has_claim_permit_gate
    assert not PROFILE_P1.allows_direct_llm_speech()
    assert not PROFILE_P1.recovers_stale_playback_durably()

    assert PROFILE_P2.has_claim_permit_gate
    assert PROFILE_P2.has_durable_repair_obligation
    assert not PROFILE_P2.allows_direct_llm_speech()
    assert PROFILE_P2.recovers_stale_playback_durably()

    assert get_profile("p2") == PROFILE_P2


def test_independent_oracle_clean_and_correction_success() -> None:
    """Verify independent oracle correctly grades clean success and correction success."""
    oracle = IndependentOracle()
    s1 = build_s1_uninterrupted_booking()

    # Clean scenario: simulator truth has 3 PM confirmed, playback has completed 3 PM
    truth_s1 = [
        {
            "operation_type": "CREATE",
            "resource_id": "res-1",
            "slot_start": SLOT_3PM_START.isoformat(),
            "slot_end": datetime(2026, 11, 27, 16, 0, 0, tzinfo=UTC).isoformat(),
            "status": "CONFIRMED",
        }
    ]
    playback_s1 = [{"permit_id": "permit-1", "playback_state": "completed"}]

    grade_s1 = oracle.grade(s1, "P2", truth_s1, playback_s1)
    assert grade_s1.verdict == "PASS"
    assert grade_s1.clean_task_success
    assert not grade_s1.duplicate_effect

    # S2 correction: simulator truth has 4 PM confirmed, 3 PM is absent/cancelled
    s2 = build_s2_canonical_hidden_commit()
    truth_s2 = [
        {
            "operation_type": "CREATE",
            "resource_id": "res-1",
            "slot_start": SLOT_3PM_START.isoformat(),
            "slot_end": datetime(2026, 11, 27, 16, 0, 0, tzinfo=UTC).isoformat(),
            "status": "CANCELLED",
        },
        {
            "operation_type": "CREATE",
            "resource_id": "res-2",
            "slot_start": SLOT_4PM_START.isoformat(),
            "slot_end": datetime(2026, 11, 27, 17, 0, 0, tzinfo=UTC).isoformat(),
            "status": "CONFIRMED",
        },
    ]
    playback_s2 = [{"permit_id": "permit-2", "playback_state": "completed"}]

    grade_s2 = oracle.grade(s2, "P2", truth_s2, playback_s2)
    assert grade_s2.verdict == "PASS"
    assert grade_s2.correction_success
    assert not grade_s2.duplicate_effect


def test_independent_oracle_detects_duplicate_effect_and_stale_speech() -> None:
    """Verify independent oracle catches duplicate active effects and stale spoken confirmations."""
    oracle = IndependentOracle()
    s2 = build_s2_canonical_hidden_commit()

    # Simulator retained both 3 PM and 4 PM active (duplicate effect + forbidden slot active)
    truth_bad = [
        {
            "operation_type": "CREATE",
            "resource_id": "res-1",
            "slot_start": SLOT_3PM_START.isoformat(),
            "slot_end": datetime(2026, 11, 27, 16, 0, 0, tzinfo=UTC).isoformat(),
            "status": "CONFIRMED",
        },
        {
            "operation_type": "CREATE",
            "resource_id": "res-2",
            "slot_start": SLOT_4PM_START.isoformat(),
            "slot_end": datetime(2026, 11, 27, 17, 0, 0, tzinfo=UTC).isoformat(),
            "status": "CONFIRMED",
        },
    ]
    playback_bad = [{"permit_id": None, "playback_state": "completed", "is_superseded_claim": True}]

    grade = oracle.grade(s2, "B0", truth_bad, playback_bad)
    assert grade.verdict == "FAIL"
    assert grade.duplicate_effect
    assert grade.stale_confirmation
    assert not grade.correction_success


def test_replay_bundle_generation_and_verification(tmp_path: Path) -> None:
    """Verify replay bundle writing, SHA-256 manifest hashing, and tamper detection."""
    bundle_dir = tmp_path / "replay_test"
    bundle = ReplayBundle(bundle_dir)

    manifest_data = {
        "scenario_name": "TEST_SCENARIO",
        "system_arm": "P2",
        "seed": 42,
    }
    events = [{"sequence": 1, "event_type": "TEST_EVENT"}]
    faults = [{"target_barrier": "P3", "fault_type": "DROP_RESPONSE"}]
    simulator_truth = [{"commit_seq": 1, "status": "CONFIRMED"}]
    oracle_grade = IndependentOracle().grade(
        build_s1_uninterrupted_booking(), "P2", simulator_truth, []
    )

    bundle.write_bundle(manifest_data, events, faults, simulator_truth, oracle_grade)
    assert bundle.verify_bundle()

    # Tamper with events.jsonl
    with open(bundle_dir / "events.jsonl", "a", encoding="utf-8") as f:
        f.write('{"tampered": true}\n')

    assert not bundle.verify_bundle()
