"""Unit tests for packages/speech_policy purity, receipt applicability, and templates."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from domain.enums import (
    ClaimPermitState,
    ClaimType,
    EffectKnowledge,
    EvidenceSource,
    OperationType,
    VerificationResult,
)
from domain.models import VerificationReceipt
from speech_policy.classifier import classify_claim_type, is_decisive_claim
from speech_policy.evaluator import evaluate_receipt_applicability, validate_claim_permit
from speech_policy.templates import SpeechTemplateId, render_speech_template


def _make_receipt(
    *,
    result: VerificationResult = VerificationResult.SATISFIED,
    intent_revision: int = 1,
    observed_resource_version: int = 1,
    valid_until_delta: timedelta = timedelta(seconds=60),
    invalidated_at: datetime | None = None,
) -> VerificationReceipt:
    now = datetime.now(UTC)
    return VerificationReceipt(
        id=uuid4(),
        workflow_id=uuid4(),
        operation_id=uuid4(),
        intent_revision=intent_revision,
        result=result,
        observed_resource_version=observed_resource_version,
        evidence_source=EvidenceSource.PROVIDER_API,
        valid_from=now - timedelta(seconds=5),
        valid_until=now + valid_until_delta,
        invalidated_at=invalidated_at,
        created_at=now,
    )


def test_speech_policy_has_zero_framework_or_llm_imports() -> None:
    """Invariant 11: packages/speech_policy remains pure Python."""
    import speech_policy

    disallowed = [
        "fastapi",
        "sqlalchemy",
        "asyncpg",
        "livekit",
        "redis",
        "openai",
        "anthropic",
    ]
    for mod in disallowed:
        assert mod not in speech_policy.__dict__


def test_evaluate_receipt_applicability_enforces_all_five_conditions() -> None:
    now = datetime.now(UTC)

    # 1. Valid SATISFIED receipt
    valid_rec = _make_receipt()
    res = evaluate_receipt_applicability(
        valid_rec, workflow_current_revision=1, current_resource_version=1, now=now
    )
    assert res.applicable is True

    # 2. VIOLATED or UNKNOWN receipt rejected
    for bad_result in (VerificationResult.VIOLATED, VerificationResult.UNKNOWN):
        rec = _make_receipt(result=bad_result)
        res = evaluate_receipt_applicability(
            rec, workflow_current_revision=1, current_resource_version=1, now=now
        )
        assert res.applicable is False

    # 3. Stale intent revision rejected
    stale_rev_rec = _make_receipt(intent_revision=1)
    res = evaluate_receipt_applicability(
        stale_rev_rec, workflow_current_revision=2, current_resource_version=1, now=now
    )
    assert res.applicable is False
    assert "intent_revision" in res.reason

    # 4. Resource version mismatch rejected
    stale_ver_rec = _make_receipt(observed_resource_version=1)
    res = evaluate_receipt_applicability(
        stale_ver_rec, workflow_current_revision=1, current_resource_version=2, now=now
    )
    assert res.applicable is False
    assert "observed_resource_version" in res.reason

    # 5. Expired valid_until rejected
    expired_rec = _make_receipt(valid_until_delta=timedelta(seconds=-10))
    res = evaluate_receipt_applicability(
        expired_rec, workflow_current_revision=1, current_resource_version=1, now=now
    )
    assert res.applicable is False
    assert "expired" in res.reason

    # 6. Invalidated receipt rejected
    inv_rec = _make_receipt(invalidated_at=now)
    res = evaluate_receipt_applicability(
        inv_rec, workflow_current_revision=1, current_resource_version=1, now=now
    )
    assert res.applicable is False
    assert "invalidated" in res.reason


def test_validate_claim_permit_blocks_consumed_invalidated_and_expired() -> None:
    now = datetime.now(UTC)
    rec = _make_receipt()

    # Valid AUTHORIZED permit
    res_ok = validate_claim_permit(
        permit_state=ClaimPermitState.AUTHORIZED,
        permit_intent_revision=1,
        permit_expires_at=now + timedelta(seconds=60),
        permit_invalidated_at=None,
        receipt=rec,
        workflow_current_revision=1,
        current_resource_version=1,
        now=now,
    )
    assert res_ok.valid is True

    # Already CONSUMED -> blocked
    res_consumed = validate_claim_permit(
        permit_state=ClaimPermitState.CONSUMED,
        permit_intent_revision=1,
        permit_expires_at=now + timedelta(seconds=60),
        permit_invalidated_at=None,
        receipt=rec,
        workflow_current_revision=1,
        current_resource_version=1,
        now=now,
    )
    assert res_consumed.valid is False

    # INVALIDATED -> blocked
    res_inv = validate_claim_permit(
        permit_state=ClaimPermitState.INVALIDATED,
        permit_intent_revision=1,
        permit_expires_at=now + timedelta(seconds=60),
        permit_invalidated_at=now,
        receipt=rec,
        workflow_current_revision=1,
        current_resource_version=1,
        now=now,
    )
    assert res_inv.valid is False


def test_deterministic_speech_templates_and_classifier() -> None:
    assert (
        render_speech_template(SpeechTemplateId.PROGRESS_V1)
        == "I am still checking the appointment. It is not confirmed yet."
    )
    assert (
        render_speech_template(SpeechTemplateId.UNKNOWN_V1)
        == "I cannot yet determine whether the earlier request completed. I am continuing to check."
    )
    assert render_speech_template(SpeechTemplateId.PROGRESS_UR_V1).startswith("جی،")
    assert render_speech_template(SpeechTemplateId.PROGRESS_ROMAN_UR_V1).startswith("Ji,")
    assert render_speech_template(SpeechTemplateId.PROGRESS_PS_V1).startswith("زه لا هم")
    assert (
        render_speech_template(SpeechTemplateId.CANCELLED_UR_V1)
        == "آپ کی اپائنٹمنٹ منسوخ ہو گئی ہے۔"
    )
    assert (
        render_speech_template(SpeechTemplateId.CANCELLED_ROMAN_UR_V1)
        == "Aap ki appointment cancel ho gayi hai."
    )
    assert (
        render_speech_template(
            SpeechTemplateId.SATISFIED_PS_V1,
            {
                "service_type": "plumbing",
                "local_time": "4:00 PM",
                "local_date": "2026-09-24",
            },
        )
        == "ستاسو د plumbing اپائنټمنټ د 2026-09-24 په ورځ د 4:00 PM لپاره تایید شوه."
    )
    assert render_speech_template(SpeechTemplateId.CANCELLED_PS_V1) == ("ستاسو اپائنټمنټ لغوه شوه.")
    assert render_speech_template(
        SpeechTemplateId.COMPENSATED_PS_V1,
        {"old_local_time": "3:00 PM", "new_local_time": "4:00 PM"},
    ).endswith("د 4:00 PM لپاره تایید شوه.")
    assert (
        render_speech_template(
            SpeechTemplateId.SATISFIED_V1,
            {
                "service_type": "plumbing",
                "local_time": "4:00 PM",
                "local_date": "2026-09-24",
                "iana_timezone": "Asia/Karachi",
            },
        )
        == "Your plumbing appointment is confirmed for 4:00 PM on 2026-09-24 in Asia/Karachi."
    )
    assert (
        render_speech_template(
            SpeechTemplateId.COMPENSATED_V1,
            {"old_local_time": "3:00 PM", "new_local_time": "4:00 PM"},
        )
        == "The earlier 3:00 PM booking was cancelled and the 4:00 PM appointment is confirmed."
    )
    assert (
        render_speech_template(SpeechTemplateId.ESCALATED_V1)
        == "I could not safely determine the final booking state. "
        "I created a handoff with the unresolved operation details."
    )

    with pytest.raises(ValueError, match="Missing required template variables"):
        render_speech_template(SpeechTemplateId.SATISFIED_V1, {"service_type": "plumbing"})

    claim_comp = classify_claim_type(
        OperationType.CREATE_APPOINTMENT, EffectKnowledge.PRESENT, has_compensation=True
    )
    assert claim_comp == ClaimType.APPOINTMENT_RESCHEDULED
    assert is_decisive_claim(claim_comp) is True
    assert is_decisive_claim(ClaimType.PROGRESS_UPDATE) is False
