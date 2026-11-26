"""Transactional ClaimPermit issuance and single-use consumption handlers.

Deterministic Lock Order (Rule 00.1):
workflows -> verification_receipts -> claim_permits
"""

import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import asyncpg
from domain.enums import ClaimPermitState, ClaimType, EvidenceSource, VerificationResult
from domain.models import VerificationReceipt
from speech_policy.evaluator import evaluate_receipt_applicability, validate_claim_permit
from speech_policy.templates import SpeechTemplateId, render_speech_template


class PermitDeniedError(Exception):
    """Raised when a ClaimPermit cannot be issued or fails pre-publication revalidation."""


async def issue_claim_permit(
    conn: asyncpg.Connection,
    workflow_id: UUID,
    receipt_id: UUID,
    claim_type: ClaimType | str,
    template_id: SpeechTemplateId | str,
    allowed_variables: dict[str, str],
    current_resource_version: int,
    semantic_predicates: dict[str, Any] | None = None,
    ttl_seconds: int = 120,
) -> UUID:
    """Issue a single-use ClaimPermit bound to an applicable SATISFIED VerificationReceipt."""
    if not conn.is_in_transaction():
        raise RuntimeError("issue_claim_permit must be executed within an active transaction block")

    # Validate template rendering upfront before committing
    render_speech_template(template_id, allowed_variables)

    # 1. Lock workflow (Rule 00.1)
    wf_row = await conn.fetchrow(
        "SELECT current_revision FROM workflows WHERE id = $1 FOR UPDATE;",
        workflow_id,
    )
    if not wf_row:
        raise PermitDeniedError(f"Workflow {workflow_id} not found")
    current_revision: int = wf_row["current_revision"]

    # 2. Lock verification receipt
    rec_row = await conn.fetchrow(
        """
        SELECT id, workflow_id, operation_id, intent_revision, result,
               observed_resource_version, evidence_source, valid_from, valid_until,
               invalidated_at, created_at
        FROM verification_receipts
        WHERE id = $1 AND workflow_id = $2
        FOR UPDATE;
        """,
        receipt_id,
        workflow_id,
    )
    if not rec_row:
        raise PermitDeniedError(
            f"VerificationReceipt {receipt_id} not found for workflow {workflow_id}"
        )

    receipt = VerificationReceipt(
        id=rec_row["id"],
        workflow_id=rec_row["workflow_id"],
        operation_id=rec_row["operation_id"],
        intent_revision=rec_row["intent_revision"],
        result=VerificationResult(rec_row["result"]),
        observed_resource_version=rec_row["observed_resource_version"],
        evidence_source=EvidenceSource(rec_row["evidence_source"]),
        valid_from=rec_row["valid_from"],
        valid_until=rec_row["valid_until"],
        invalidated_at=rec_row["invalidated_at"],
        created_at=rec_row["created_at"],
    )

    now = datetime.now(UTC)
    eval_res = evaluate_receipt_applicability(
        receipt=receipt,
        workflow_current_revision=current_revision,
        current_resource_version=current_resource_version,
        now=now,
    )
    if not eval_res.applicable:
        raise PermitDeniedError(f"Cannot issue ClaimPermit: {eval_res.reason}")

    # 3. Insert Claim and single-use ClaimPermit
    claim_id: UUID = await conn.fetchval(
        """
        INSERT INTO claims (workflow_id, intent_revision, claim_type, semantic_predicates)
        VALUES ($1, $2, $3, $4)
        RETURNING id;
        """,
        workflow_id,
        current_revision,
        str(claim_type),
        json.dumps(semantic_predicates or {}),
    )

    expires_at = now + timedelta(seconds=ttl_seconds)
    permit_id: UUID = await conn.fetchval(
        """
        INSERT INTO claim_permits (
            claim_id, receipt_id, workflow_id, intent_revision, state,
            template_id, allowed_variables, expires_at
        )
        VALUES ($1, $2, $3, $4, 'AUTHORIZED', $5, $6, $7)
        RETURNING id;
        """,
        claim_id,
        receipt_id,
        workflow_id,
        current_revision,
        str(template_id),
        json.dumps(allowed_variables),
        expires_at,
    )

    return permit_id


async def consume_claim_permit_for_playback(
    conn: asyncpg.Connection,
    permit_id: UUID,
    current_resource_version: int | None = None,
) -> str:
    """Revalidate and atomically consume a single-use ClaimPermit (AUTHORIZED -> CONSUMED)."""
    if not conn.is_in_transaction():
        raise RuntimeError(
            "consume_claim_permit_for_playback must be executed within an active transaction block"
        )

    # Non-locking lookup to obtain workflow_id and receipt_id for deterministic lock ordering
    meta_row = await conn.fetchrow(
        "SELECT workflow_id, receipt_id FROM claim_permits WHERE id = $1;",
        permit_id,
    )
    if not meta_row:
        raise PermitDeniedError(f"ClaimPermit {permit_id} not found")
    wf_id: UUID = meta_row["workflow_id"]
    rec_id: UUID = meta_row["receipt_id"]

    # 1. Lock workflow (Rule 00.1: workflows -> verification_receipts -> claim_permits)
    wf_row = await conn.fetchrow(
        "SELECT current_revision FROM workflows WHERE id = $1 FOR UPDATE;",
        wf_id,
    )
    if not wf_row:
        raise PermitDeniedError(f"Workflow {wf_id} not found")
    current_revision: int = wf_row["current_revision"]

    # 2. Lock backing VerificationReceipt FOR UPDATE before locking claim_permit (M-02)
    rec_row = await conn.fetchrow(
        """
        SELECT id, workflow_id, operation_id, intent_revision, result,
               observed_resource_version, evidence_source, valid_from, valid_until,
               invalidated_at, created_at
        FROM verification_receipts
        WHERE id = $1
        FOR UPDATE;
        """,
        rec_id,
    )
    if not rec_row:
        raise PermitDeniedError("Backing VerificationReceipt not found")

    # 3. Lock claim_permit
    permit_row = await conn.fetchrow(
        """
        SELECT id, receipt_id, intent_revision, state, template_id,
               allowed_variables, expires_at, invalidated_at
        FROM claim_permits
        WHERE id = $1
        FOR UPDATE;
        """,
        permit_id,
    )
    if not permit_row:
        raise PermitDeniedError(f"ClaimPermit {permit_id} not found")

    receipt = VerificationReceipt(
        id=rec_row["id"],
        workflow_id=rec_row["workflow_id"],
        operation_id=rec_row["operation_id"],
        intent_revision=rec_row["intent_revision"],
        result=VerificationResult(rec_row["result"]),
        observed_resource_version=rec_row["observed_resource_version"],
        evidence_source=EvidenceSource(rec_row["evidence_source"]),
        valid_from=rec_row["valid_from"],
        valid_until=rec_row["valid_until"],
        invalidated_at=rec_row["invalidated_at"],
        created_at=rec_row["created_at"],
    )

    # L-01: Query authoritative resource version from DB when available
    local_apt_ver: int | None = await conn.fetchval(
        """
        SELECT a.lock_version
        FROM appointments a
        JOIN workflows w ON w.resident_id = a.resident_id
        WHERE w.id = $1
        ORDER BY a.updated_at DESC
        LIMIT 1;
        """,
        wf_id,
    )
    latest_rec_ver: int | None = await conn.fetchval(
        """
        SELECT MAX(observed_resource_version)
        FROM verification_receipts
        WHERE workflow_id = $1 AND invalidated_at IS NULL;
        """,
        wf_id,
    )
    db_version = max(v for v in (local_apt_ver, latest_rec_ver, 0) if v is not None)
    effective_resource_version = (
        max(db_version, current_resource_version)
        if current_resource_version is not None
        else db_version
    )

    now = datetime.now(UTC)
    validation = validate_claim_permit(
        permit_state=ClaimPermitState(permit_row["state"]),
        permit_intent_revision=permit_row["intent_revision"],
        permit_expires_at=permit_row["expires_at"],
        permit_invalidated_at=permit_row["invalidated_at"],
        receipt=receipt,
        workflow_current_revision=current_revision,
        current_resource_version=effective_resource_version,
        now=now,
    )
    if not validation.valid:
        raise PermitDeniedError(f"ClaimPermit revalidation failed: {validation.reason}")

    # 4. Atomically transition AUTHORIZED/QUEUED/PUBLISHED -> CONSUMED
    await conn.execute(
        """
        UPDATE claim_permits
        SET state = 'CONSUMED',
            consumed_at = clock_timestamp()
        WHERE id = $1;
        """,
        permit_id,
    )

    raw_vars = permit_row["allowed_variables"]
    variables: dict[str, str] = (
        json.loads(raw_vars) if isinstance(raw_vars, str) else dict(raw_vars)
    )
    return render_speech_template(permit_row["template_id"], variables)
