"""Semantic claim classifier for decisive vs. non-decisive speech.

ZERO framework or LLM SDK imports.
"""

from domain.enums import ClaimType, EffectKnowledge, OperationType


def classify_claim_type(
    operation_type: OperationType | str,
    effect_knowledge: EffectKnowledge | str,
    has_compensation: bool = False,
) -> ClaimType:
    """Classify the semantic claim type for an operation outcome."""
    op_type = str(operation_type)
    eff = str(effect_knowledge)

    if eff == EffectKnowledge.UNKNOWN.value:
        return ClaimType.UNCERTAINTY_DISCLOSURE

    if eff == EffectKnowledge.NOT_ATTEMPTED.value:
        return ClaimType.PROGRESS_UPDATE

    if has_compensation and eff == EffectKnowledge.PRESENT.value:
        return ClaimType.APPOINTMENT_RESCHEDULED

    if (
        op_type == OperationType.CANCEL_APPOINTMENT.value
        or eff == EffectKnowledge.COMPENSATED.value
    ):
        return ClaimType.APPOINTMENT_CANCELLED

    if op_type == OperationType.RESCHEDULE_APPOINTMENT.value:
        return ClaimType.APPOINTMENT_RESCHEDULED

    if eff == EffectKnowledge.PRESENT.value:
        return ClaimType.APPOINTMENT_CONFIRMATION

    return ClaimType.PROGRESS_UPDATE


def is_decisive_claim(claim_type: ClaimType) -> bool:
    """Return True if the claim asserts a consequential outcome requiring a ClaimPermit."""
    return claim_type in (
        ClaimType.APPOINTMENT_CONFIRMATION,
        ClaimType.APPOINTMENT_RESCHEDULED,
        ClaimType.APPOINTMENT_CANCELLED,
    )
