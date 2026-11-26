"""System comparison profiles (B0-B3, P1, P2) for research evaluations.

All profiles share identical models, prompts, tools, fixtures, fault schedules,
and timeout budgets, differing strictly in protocol mechanisms.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SystemProfile:
    arm_id: str
    name: str
    description: str
    has_stable_idempotency_key: bool
    has_reconciliation_lookup: bool
    has_revision_invalidation: bool
    has_playback_exposure_tracking: bool
    has_claim_permit_gate: bool
    has_durable_repair_obligation: bool

    def allows_direct_llm_speech(self) -> bool:
        """Whether the model can directly trigger decisive speech without ClaimPermit."""
        return not self.has_claim_permit_gate

    def recovers_stale_playback_durably(self) -> bool:
        """Whether interrupted or stale playback creates a durable PostgreSQL repair obligation."""
        return self.has_durable_repair_obligation


# B0: Naive Single-Prompt Baseline
# Ordinary tool-calling agent with best-effort interruption cancellation
PROFILE_B0 = SystemProfile(
    arm_id="B0",
    name="Naive Single-Prompt Baseline",
    description="LLM tool call directly generates spoken confirmation without receipts or permits.",
    has_stable_idempotency_key=False,
    has_reconciliation_lookup=False,
    has_revision_invalidation=False,
    has_playback_exposure_tracking=False,
    has_claim_permit_gate=False,
    has_durable_repair_obligation=False,
)

# B1: Tool-Gated Linear Baseline
# Durable operation_id/idempotency_key + status lookup + verify-before-retry
PROFILE_B1 = SystemProfile(
    arm_id="B1",
    name="Tool-Gated Linear Baseline",
    description="Waits for HTTP 200 before speaking, reuses idempotency keys, but no revision invalidation.",
    has_stable_idempotency_key=True,
    has_reconciliation_lookup=True,
    has_revision_invalidation=False,
    has_playback_exposure_tracking=False,
    has_claim_permit_gate=False,
    has_durable_repair_obligation=False,
)

# B2: Revision-Aware Compensation Baseline
# B1 + revision-aware staging, atomic reschedule / linked compensation, and revision invalidation
PROFILE_B2 = SystemProfile(
    arm_id="B2",
    name="Revision-Aware Compensation Baseline",
    description="Invalidates superseded operations and schedules compensation, but no client playback tracking.",
    has_stable_idempotency_key=True,
    has_reconciliation_lookup=True,
    has_revision_invalidation=True,
    has_playback_exposure_tracking=False,
    has_claim_permit_gate=False,
    has_durable_repair_obligation=False,
)

# B3: Integrated Playout Tracking Baseline
# B2 + client playback tracking & segment stop on barge-in, but lacks ClaimPermit & RepairObligation
PROFILE_B3 = SystemProfile(
    arm_id="B3",
    name="Integrated Playout Tracking Baseline",
    description="Tracks client playback exposure and stops playout on barge-in; lacks claim permit gate.",
    has_stable_idempotency_key=True,
    has_reconciliation_lookup=True,
    has_revision_invalidation=True,
    has_playback_exposure_tracking=True,
    has_claim_permit_gate=False,
    has_durable_repair_obligation=False,
)

# P1: Commit-Aware Core Protocol
# B3 + single-use ClaimPermit bound to applicable SATISFIED receipt
PROFILE_P1 = SystemProfile(
    arm_id="P1",
    name="Commit-Aware Core Protocol",
    description="Decisive speech strictly requires single-use ClaimPermit backed by SATISFIED receipt.",
    has_stable_idempotency_key=True,
    has_reconciliation_lookup=True,
    has_revision_invalidation=True,
    has_playback_exposure_tracking=True,
    has_claim_permit_gate=True,
    has_durable_repair_obligation=False,
)

# P2: Full Commit-Aware Protocol + Durable Repair
# P1 + durable RepairObligation persisting across restarts and disconnects
PROFILE_P2 = SystemProfile(
    arm_id="P2",
    name="Full Protocol + Durable Repair",
    description="Complete protocol with single-use claim permits and durable PostgreSQL repair obligations.",
    has_stable_idempotency_key=True,
    has_reconciliation_lookup=True,
    has_revision_invalidation=True,
    has_playback_exposure_tracking=True,
    has_claim_permit_gate=True,
    has_durable_repair_obligation=True,
)

SYSTEM_PROFILES: dict[str, SystemProfile] = {
    "B0": PROFILE_B0,
    "B1": PROFILE_B1,
    "B2": PROFILE_B2,
    "B3": PROFILE_B3,
    "P1": PROFILE_P1,
    "P2": PROFILE_P2,
}


def get_profile(arm_id: str) -> SystemProfile:
    upper = arm_id.upper()
    if upper not in SYSTEM_PROFILES:
        raise KeyError(f"Unknown system arm: {arm_id}. Available: {list(SYSTEM_PROFILES.keys())}")
    return SYSTEM_PROFILES[upper]
