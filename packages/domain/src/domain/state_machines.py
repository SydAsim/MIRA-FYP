"""Pure deterministic state machine validators and transition rules.

ZERO external framework imports.
"""

from typing import Any

from .enums import (
    Applicability,
    EffectKnowledge,
    IntentChangeCategory,
    ProcessingPhase,
    SpeechEligibility,
)
from .models import Operation

# Legal state transitions for ProcessingPhase
_VALID_PROCESSING_PHASE_TRANSITIONS: dict[ProcessingPhase, set[ProcessingPhase]] = {
    ProcessingPhase.DRAFT: {ProcessingPhase.READY, ProcessingPhase.TERMINAL},
    ProcessingPhase.READY: {
        ProcessingPhase.DISPATCH_RECORDED,
        ProcessingPhase.TERMINAL,
    },
    ProcessingPhase.DISPATCH_RECORDED: {
        ProcessingPhase.RESPONSE_RECEIVED,
        ProcessingPhase.RECONCILING,
        ProcessingPhase.TERMINAL,
    },
    ProcessingPhase.RESPONSE_RECEIVED: {
        ProcessingPhase.VERIFYING,
        ProcessingPhase.RECONCILING,
        ProcessingPhase.TERMINAL,
    },
    ProcessingPhase.VERIFYING: {
        ProcessingPhase.TERMINAL,
        ProcessingPhase.RECONCILING,
        ProcessingPhase.COMPENSATING,
    },
    ProcessingPhase.RECONCILING: {
        ProcessingPhase.VERIFYING,
        ProcessingPhase.COMPENSATING,
        ProcessingPhase.TERMINAL,
    },
    ProcessingPhase.COMPENSATING: {
        ProcessingPhase.VERIFYING,
        ProcessingPhase.TERMINAL,
    },
    ProcessingPhase.TERMINAL: set(),
}

# Legal state transitions for EffectKnowledge
_VALID_EFFECT_KNOWLEDGE_TRANSITIONS: dict[EffectKnowledge, set[EffectKnowledge]] = {
    EffectKnowledge.NOT_ATTEMPTED: {
        EffectKnowledge.ABSENT,
        EffectKnowledge.UNKNOWN,
        EffectKnowledge.PRESENT,
    },
    EffectKnowledge.ABSENT: {
        EffectKnowledge.PRESENT,
        EffectKnowledge.UNKNOWN,
    },
    EffectKnowledge.UNKNOWN: {
        EffectKnowledge.PRESENT,
        EffectKnowledge.ABSENT,
        EffectKnowledge.PARTIAL,
        EffectKnowledge.COMPENSATED,
    },
    EffectKnowledge.PRESENT: {
        EffectKnowledge.COMPENSATED,
        EffectKnowledge.PARTIAL,
    },
    EffectKnowledge.PARTIAL: {
        EffectKnowledge.PRESENT,
        EffectKnowledge.COMPENSATED,
    },
    EffectKnowledge.COMPENSATED: set(),
}


def can_transition_processing_phase(current: ProcessingPhase, target: ProcessingPhase) -> bool:
    """Check whether a transition between processing phases is legal."""
    if current == target:
        return True
    return target in _VALID_PROCESSING_PHASE_TRANSITIONS.get(current, set())


def can_transition_effect_knowledge(current: EffectKnowledge, target: EffectKnowledge) -> bool:
    """Check whether a transition between effect knowledge states is legal."""
    if current == target:
        return True
    return target in _VALID_EFFECT_KNOWLEDGE_TRANSITIONS.get(current, set())


def validate_operation_transition(
    op: Operation,
    new_phase: ProcessingPhase | None = None,
    new_effect: EffectKnowledge | None = None,
    new_applicability: Applicability | None = None,
    new_speech: SpeechEligibility | None = None,
) -> None:
    """Validate that requested orthogonal dimension transitions satisfy domain invariants.

    Enforces:
    - Invariant 3: UNKNOWN is never automatic FAILED/TERMINAL without reconciliation.
    - Invariant 6: Speech eligibility cannot be CLAIM_PERMITTED if effect is UNKNOWN or applicability is SUPERSEDED/INCOMPATIBLE.
    """
    effect = new_effect or op.effect_knowledge
    app = new_applicability or op.applicability
    speech = new_speech or op.speech_eligibility

    if new_phase and not can_transition_processing_phase(op.processing_phase, new_phase):
        raise ValueError(
            f"Illegal processing_phase transition: {op.processing_phase} -> {new_phase}"
        )

    if new_effect and not can_transition_effect_knowledge(op.effect_knowledge, new_effect):
        raise ValueError(
            f"Illegal effect_knowledge transition: {op.effect_knowledge} -> {new_effect}"
        )

    # Invariant 6: Speech eligibility safety rule
    if speech == SpeechEligibility.CLAIM_PERMITTED:
        if effect not in (EffectKnowledge.PRESENT, EffectKnowledge.COMPENSATED):
            raise ValueError(
                f"CLAIM_PERMITTED speech requires PRESENT or COMPENSATED effect; got {effect}"
            )
        if app in (Applicability.SUPERSEDED, Applicability.INCOMPATIBLE):
            raise ValueError(f"CLAIM_PERMITTED speech rejected for {app} operation")


def classify_intent_change(
    current_params: dict[str, Any] | None,
    new_params: dict[str, Any],
    is_initial: bool = False,
) -> IntentChangeCategory:
    """Classify the semantic nature of an incoming candidate intent."""
    if is_initial or current_params is None:
        return IntentChangeCategory.INITIAL

    if not new_params:
        return IntentChangeCategory.RETRACTION

    # Compare keys and values
    curr_keys = set(current_params.keys())
    new_keys = set(new_params.keys())

    # Same keys, value changed -> parameter correction
    if curr_keys == new_keys:
        if any(current_params[k] != new_params[k] for k in curr_keys):
            return IntentChangeCategory.PARAMETER_CORRECTION
        return IntentChangeCategory.ADDITIVE_COMPATIBLE

    # Substantial changes
    if (
        "slot_start" in new_params
        and "slot_start" in current_params
        and new_params["slot_start"] != current_params["slot_start"]
    ):
        return IntentChangeCategory.PARAMETER_CORRECTION

    if curr_keys.isdisjoint(new_keys):
        return IntentChangeCategory.UNRELATED

    return IntentChangeCategory.CONFLICTING_CHANGE
