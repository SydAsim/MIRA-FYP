"""Receipt applicability, freshness, and ClaimPermit validation.

ZERO framework or LLM SDK imports.
"""

from dataclasses import dataclass
from datetime import UTC, datetime

from domain.enums import ClaimPermitState, VerificationResult
from domain.models import VerificationReceipt


@dataclass(frozen=True)
class ReceiptEvaluation:
    """Outcome of evaluating a VerificationReceipt's applicability and freshness."""

    applicable: bool
    reason: str


@dataclass(frozen=True)
class PermitValidationResult:
    """Outcome of validating a ClaimPermit prior to publication or playback."""

    valid: bool
    reason: str


def evaluate_receipt_applicability(
    receipt: VerificationReceipt,
    workflow_current_revision: int,
    current_resource_version: int,
    now: datetime | None = None,
) -> ReceiptEvaluation:
    """Evaluate all 5 mandatory applicability and freshness conditions (Invariant 5 & 6).

    Conditions:
    1. receipt.result == SATISFIED
    2. workflow_current_revision == receipt.intent_revision
    3. receipt.observed_resource_version == current_resource_version
    4. receipt.valid_until > now
    5. receipt.invalidated_at is None
    """
    check_time = now or datetime.now(UTC)

    if receipt.invalidated_at is not None:
        return ReceiptEvaluation(
            applicable=False,
            reason=f"Receipt {receipt.id} was invalidated at {receipt.invalidated_at.isoformat()}",
        )

    if receipt.result != VerificationResult.SATISFIED:
        return ReceiptEvaluation(
            applicable=False,
            reason=f"Receipt {receipt.id} result is {receipt.result}, expected SATISFIED",
        )

    if receipt.intent_revision != workflow_current_revision:
        return ReceiptEvaluation(
            applicable=False,
            reason=(
                f"Receipt intent_revision {receipt.intent_revision} does not match "
                f"workflow current_revision {workflow_current_revision}"
            ),
        )

    if receipt.observed_resource_version != current_resource_version:
        return ReceiptEvaluation(
            applicable=False,
            reason=(
                f"Receipt observed_resource_version {receipt.observed_resource_version} "
                f"does not match current_resource_version {current_resource_version}"
            ),
        )

    if receipt.valid_until <= check_time:
        return ReceiptEvaluation(
            applicable=False,
            reason=f"Receipt {receipt.id} expired at {receipt.valid_until.isoformat()}",
        )

    return ReceiptEvaluation(
        applicable=True, reason="Receipt is SATISFIED, fresh, and revision-bound"
    )


def validate_claim_permit(
    permit_state: ClaimPermitState,
    permit_intent_revision: int,
    permit_expires_at: datetime,
    permit_invalidated_at: datetime | None,
    receipt: VerificationReceipt,
    workflow_current_revision: int,
    current_resource_version: int,
    now: datetime | None = None,
) -> PermitValidationResult:
    """Revalidate a ClaimPermit immediately before audio publication or playback start."""
    check_time = now or datetime.now(UTC)

    if permit_invalidated_at is not None or permit_state == ClaimPermitState.INVALIDATED:
        return PermitValidationResult(valid=False, reason="ClaimPermit has been invalidated")

    if permit_state == ClaimPermitState.CONSUMED:
        return PermitValidationResult(valid=False, reason="ClaimPermit has already been consumed")

    if permit_state not in (
        ClaimPermitState.AUTHORIZED,
        ClaimPermitState.QUEUED,
        ClaimPermitState.PUBLISHED,
    ):
        return PermitValidationResult(
            valid=False, reason=f"Unexpected permit state: {permit_state}"
        )

    if permit_expires_at <= check_time:
        return PermitValidationResult(valid=False, reason="ClaimPermit has expired")

    if permit_intent_revision != workflow_current_revision:
        return PermitValidationResult(
            valid=False,
            reason=(
                f"ClaimPermit intent_revision {permit_intent_revision} != "
                f"workflow current_revision {workflow_current_revision}"
            ),
        )

    receipt_eval = evaluate_receipt_applicability(
        receipt=receipt,
        workflow_current_revision=workflow_current_revision,
        current_resource_version=current_resource_version,
        now=check_time,
    )
    if not receipt_eval.applicable:
        return PermitValidationResult(
            valid=False, reason=f"Backing receipt invalid: {receipt_eval.reason}"
        )

    return PermitValidationResult(valid=True, reason="ClaimPermit is valid and authorized")
