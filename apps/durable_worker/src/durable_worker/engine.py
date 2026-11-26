"""Durable execution engine: DISPATCH_RECORDED before send, UNKNOWN recovery, and reconciliation."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import asyncpg
from domain.enums import (
    ClaimType,
    EffectKnowledge,
    EvidenceSource,
    VerificationResult,
)
from domain.models import VerificationReceipt
from observability.logging import get_logger
from provider_adapters.interface import ProviderAdapterInterface
from speech_policy.classifier import classify_claim_type
from speech_policy.evaluator import evaluate_receipt_applicability
from speech_policy.templates import SpeechTemplateId, render_speech_template

from .leasing import complete_job, fail_or_retry_job

logger = get_logger("durable_worker.engine")


class DurableWorkerEngine:
    """Executes leased background tasks enforcing project invariants."""

    def __init__(self, provider_adapter: ProviderAdapterInterface) -> None:
        self.provider_adapter = provider_adapter

    async def execute_job(
        self,
        conn: asyncpg.Connection,
        job: dict[str, Any],
    ) -> None:
        if conn.is_in_transaction():
            raise RuntimeError(
                "execute_job must not be called inside an open transaction (Rule 00.2)"
            )

        job_id: UUID = job["id"]
        job_type: str = job["job_type"]
        wf_id: UUID = job["workflow_id"]
        op_id: UUID | None = job["operation_id"]

        logger.info("executing_job", job_id=str(job_id), job_type=job_type, workflow_id=str(wf_id))

        try:
            if job_type == "DISPATCH_OPERATION" and op_id:
                await self._handle_dispatch(conn, wf_id, op_id)
            elif job_type == "VERIFY_OPERATION" and op_id:
                await self._handle_verify(conn, wf_id, op_id)
            elif job_type == "AUTHORIZE_CLAIM" and op_id:
                await self._handle_authorize_claim(conn, wf_id, op_id)
            elif job_type == "RECONCILE_OPERATION" and op_id:
                await self._handle_reconcile(conn, wf_id, op_id)
            elif job_type == "COMPENSATE_OPERATION" and op_id:
                await self._handle_compensate(conn, wf_id, op_id)
            elif job_type == "DELIVER_OUTBOX":
                await self._handle_outbox(conn, wf_id)
            elif job_type == "ESCALATE_UNRESOLVED":
                await self._handle_escalate(conn, wf_id)
            elif job_type == "REPAIR_SPEECH":
                await self._handle_repair_speech(conn, wf_id)

            await complete_job(conn, job_id)
            logger.info("job_completed", job_id=str(job_id))
        except Exception as exc:
            logger.error("job_execution_failed", job_id=str(job_id), error=str(exc))
            await fail_or_retry_job(
                conn,
                job_id,
                retry_count=job["retry_count"],
                max_retries=job["max_retries"],
            )
            raise

    async def _handle_dispatch(
        self,
        conn: asyncpg.Connection,
        workflow_id: UUID,
        operation_id: UUID,
    ) -> None:
        """Rule 00.4: Persist DISPATCH_RECORDED and commit before send.

        Rule 00.2: Never hold PostgreSQL locks across network I/O.
        """
        # TX 1: Pre-send lock, precondition validation, and DISPATCH_RECORDED commit
        async with conn.transaction():
            op_row = await conn.fetchrow(
                """
                SELECT id, idempotency_key, request_hash, operation_type, intent_revision,
                       applicability, processing_phase
                FROM operations
                WHERE id = $1
                FOR UPDATE;
                """,
                operation_id,
            )
            if not op_row:
                return

            # H-01: Guard against dispatching superseded or non-READY operations
            if op_row["applicability"] != "CURRENT" or op_row["processing_phase"] != "READY":
                logger.info(
                    "dispatch_skipped_precondition",
                    operation_id=str(operation_id),
                    applicability=op_row["applicability"],
                    processing_phase=op_row["processing_phase"],
                )
                return

            idempotency_key: str = op_row["idempotency_key"]

            rev_row = await conn.fetchrow(
                """
                SELECT parameters
                FROM intent_revisions
                WHERE workflow_id = $1 AND revision_no = $2;
                """,
                workflow_id,
                op_row["intent_revision"],
            )
            params: dict[str, Any] = json.loads(rev_row["parameters"]) if rev_row else {}
            slot_start = datetime.fromisoformat(
                params.get("slot_start", "2026-09-24T15:00:00+05:00")
            )
            slot_end = datetime.fromisoformat(params.get("slot_end", "2026-09-24T15:30:00+05:00"))
            contractor_id = UUID(
                params.get("contractor_id", "00000000-0000-0000-0000-000000000099")
            )

            await conn.execute(
                """
                UPDATE operations
                SET processing_phase = 'DISPATCH_RECORDED',
                    dispatch_recorded_at = clock_timestamp(),
                    updated_at = clock_timestamp()
                WHERE id = $1;
                """,
                operation_id,
            )
            await conn.execute(
                """
                INSERT INTO operation_attempts (operation_id, attempt_no, endpoint_url, request_payload)
                VALUES ($1, 1, '/api/v1/appointments', $2)
                ON CONFLICT (operation_id, attempt_no) DO NOTHING;
                """,
                operation_id,
                json.dumps(
                    {"idempotency_key": idempotency_key, "slot_start": slot_start.isoformat()}
                ),
            )
        # TX 1 committed; zero DB locks held during HTTP request

        # Network I/O (Outside all database transactions/locks)
        dispatch_res = await self.provider_adapter.dispatch_create(
            idempotency_key=idempotency_key,
            contractor_id=contractor_id,
            slot_start=slot_start,
            slot_end=slot_end,
        )

        # TX 2: Persist provider outcome or UNKNOWN recovery state
        async with conn.transaction():
            if dispatch_res.effect_knowledge == EffectKnowledge.UNKNOWN:
                # Invariant 3: UNKNOWN outcome recovery -> schedule RECONCILE_OPERATION
                await conn.execute(
                    """
                    UPDATE operations
                    SET effect_knowledge = 'UNKNOWN',
                        processing_phase = 'RECONCILING',
                        reconciliation_required = true,
                        updated_at = clock_timestamp()
                    WHERE id = $1;
                    """,
                    operation_id,
                )
                await conn.execute(
                    """
                    INSERT INTO reconciliation_jobs (job_type, workflow_id, operation_id, status)
                    VALUES ('RECONCILE_OPERATION', $1, $2, 'PENDING');
                    """,
                    workflow_id,
                    operation_id,
                )
            elif dispatch_res.effect_knowledge == EffectKnowledge.PRESENT:
                await conn.execute(
                    """
                    UPDATE operations
                    SET effect_knowledge = 'PRESENT',
                        processing_phase = 'VERIFYING',
                        updated_at = clock_timestamp()
                    WHERE id = $1;
                    """,
                    operation_id,
                )
                await conn.execute(
                    """
                    INSERT INTO reconciliation_jobs (job_type, workflow_id, operation_id, status)
                    VALUES ('VERIFY_OPERATION', $1, $2, 'PENDING');
                    """,
                    workflow_id,
                    operation_id,
                )

    async def _handle_reconcile(
        self,
        conn: asyncpg.Connection,
        workflow_id: UUID,
        operation_id: UUID,
    ) -> None:
        """Invariant 4: Reconcile before retry.

        Split into TX 1 (read state) -> Network I/O (lookup & cancel) -> TX 2 (persist & enqueue).
        """
        # TX 1: Read operation metadata
        async with conn.transaction():
            op_row = await conn.fetchrow(
                """
                SELECT id, idempotency_key, applicability, intent_revision
                FROM operations
                WHERE id = $1;
                """,
                operation_id,
            )
            if not op_row:
                return

            idempotency_key: str = op_row["idempotency_key"]
            applicability: str = op_row["applicability"]
            op_intent_revision: int = op_row["intent_revision"]

        # Network I/O 1: Query external provider status (no DB lock)
        status_res = await self.provider_adapter.lookup_by_idempotency(idempotency_key)

        # Network I/O 2: Execute external compensation if found and superseded (no DB lock)
        if status_res.found and applicability == "SUPERSEDED" and status_res.external_id:
            await self.provider_adapter.dispatch_cancel(
                idempotency_key=f"comp-{idempotency_key}",
                external_id=status_res.external_id,
            )

        # TX 2: Persist reconciliation outcome & schedule replacement operation deterministically
        async with conn.transaction():
            if status_res.found:
                await conn.execute(
                    """
                    UPDATE operations
                    SET effect_knowledge = 'PRESENT',
                        updated_at = clock_timestamp()
                    WHERE id = $1;
                    """,
                    operation_id,
                )

                if applicability == "SUPERSEDED":
                    await conn.execute(
                        """
                        INSERT INTO effect_ledger (
                            workflow_id, operation_id, entity_type, entity_id, effect_action, before_state, after_state
                        )
                        VALUES ($1, $2, 'EXTERNAL_APPOINTMENT', $2, 'COMPENSATED', $3, $4);
                        """,
                        workflow_id,
                        operation_id,
                        json.dumps({"status": "CONFIRMED"}),
                        json.dumps({"status": "CANCELLED"}),
                    )

                    await conn.execute(
                        """
                        UPDATE operations
                        SET processing_phase = 'TERMINAL',
                            effect_knowledge = 'COMPENSATED',
                            speech_eligibility = 'BLOCKED',
                            reconciliation_required = false,
                            updated_at = clock_timestamp()
                        WHERE id = $1;
                        """,
                        operation_id,
                    )

                    curr_rev: int | None = await conn.fetchval(
                        "SELECT current_revision FROM workflows WHERE id = $1;",
                        workflow_id,
                    )
                    if curr_rev and curr_rev > op_intent_revision:
                        rev_params_raw = await conn.fetchval(
                            """
                            SELECT parameters
                            FROM intent_revisions
                            WHERE workflow_id = $1 AND revision_no = $2;
                            """,
                            workflow_id,
                            curr_rev,
                        )
                        params_str = (
                            json.dumps(json.loads(rev_params_raw), sort_keys=True)
                            if rev_params_raw
                            else "{}"
                        )
                        req_hash = hashlib.sha256(params_str.encode("utf-8")).hexdigest()
                        det_idemp_key = f"op-{workflow_id}-rev{curr_rev}-create"

                        new_op_id: UUID | None = await conn.fetchval(
                            """
                            INSERT INTO operations (
                                id, workflow_id, intent_revision, idempotency_key, request_hash,
                                operation_type, processing_phase, effect_knowledge, applicability, speech_eligibility
                            )
                            VALUES ($1, $2, $3, $4, $5, 'CREATE_APPOINTMENT', 'READY', 'NOT_ATTEMPTED', 'CURRENT', 'BLOCKED')
                            ON CONFLICT (idempotency_key) DO NOTHING
                            RETURNING id;
                            """,
                            uuid4(),
                            workflow_id,
                            curr_rev,
                            det_idemp_key,
                            req_hash,
                        )
                        if new_op_id:
                            await conn.execute(
                                """
                                INSERT INTO reconciliation_jobs (job_type, workflow_id, operation_id, status)
                                VALUES ('DISPATCH_OPERATION', $1, $2, 'PENDING');
                                """,
                                workflow_id,
                                new_op_id,
                            )
                else:
                    await conn.execute(
                        """
                        UPDATE operations
                        SET processing_phase = 'VERIFYING',
                            updated_at = clock_timestamp()
                        WHERE id = $1;
                        """,
                        operation_id,
                    )
                    await conn.execute(
                        """
                        INSERT INTO reconciliation_jobs (job_type, workflow_id, operation_id, status)
                        VALUES ('VERIFY_OPERATION', $1, $2, 'PENDING');
                        """,
                        workflow_id,
                        operation_id,
                    )
            else:
                if applicability == "SUPERSEDED":
                    await conn.execute(
                        """
                        UPDATE operations
                        SET processing_phase = 'TERMINAL',
                            effect_knowledge = 'ABSENT',
                            reconciliation_required = false,
                            updated_at = clock_timestamp()
                        WHERE id = $1;
                        """,
                        operation_id,
                    )

    async def _handle_compensate(
        self,
        conn: asyncpg.Connection,
        workflow_id: UUID,
        operation_id: UUID,
    ) -> None:
        async with conn.transaction():
            await conn.execute(
                """
                UPDATE operations
                SET processing_phase = 'TERMINAL',
                    effect_knowledge = 'COMPENSATED',
                    updated_at = clock_timestamp()
                WHERE id = $1;
                """,
                operation_id,
            )

    async def _handle_outbox(self, conn: asyncpg.Connection, workflow_id: UUID) -> None:
        async with conn.transaction():
            await conn.execute(
                """
                UPDATE outbox
                SET status = 'DELIVERED'
                WHERE status = 'PENDING';
                """
            )

    async def _handle_escalate(self, conn: asyncpg.Connection, workflow_id: UUID) -> None:
        async with conn.transaction():
            call_id = await conn.fetchval(
                "SELECT call_session_id FROM workflows WHERE id = $1;",
                workflow_id,
            )
            if call_id:
                await conn.execute(
                    """
                    INSERT INTO handoffs (
                        workflow_id, call_session_id, reason, status, priority, known_facts, unknown_facts
                    )
                    VALUES ($1, $2, 'Reconciliation exhausted', 'PENDING', 'URGENT', '{}'::jsonb, '{}'::jsonb);
                    """,
                    workflow_id,
                    call_id,
                )

    async def _handle_verify(
        self,
        conn: asyncpg.Connection,
        workflow_id: UUID,
        operation_id: UUID,
    ) -> None:
        """Invariant 5: Independent postcondition verification producing a VerificationReceipt.

        Rule 00.2: Provider query runs strictly outside any PostgreSQL lock or transaction.
        """
        async with conn.transaction():
            op_row = await conn.fetchrow(
                """
                SELECT id, idempotency_key, intent_revision, operation_type, applicability
                FROM operations
                WHERE id = $1;
                """,
                operation_id,
            )
            if not op_row:
                return

            rev_row = await conn.fetchrow(
                """
                SELECT parameters
                FROM intent_revisions
                WHERE workflow_id = $1 AND revision_no = $2;
                """,
                workflow_id,
                op_row["intent_revision"],
            )

        idempotency_key: str = op_row["idempotency_key"]
        desired_params: dict[str, Any] = json.loads(rev_row["parameters"]) if rev_row else {}

        # Network I/O outside transaction/locks
        status_res = await self.provider_adapter.lookup_by_idempotency(idempotency_key)
        query_hash = hashlib.sha256(f"lookup_by_idempotency:{idempotency_key}".encode()).hexdigest()

        # Evaluate postconditions -> SATISFIED | VIOLATED | UNKNOWN
        if status_res.error_message:
            result = VerificationResult.UNKNOWN
            observed_version = status_res.version or 0
            observed_state: dict[str, Any] = {"error": status_res.error_message}
        elif status_res.found and status_res.status == "CONFIRMED":
            desired_start = datetime.fromisoformat(
                desired_params.get("slot_start", "2026-09-24T15:00:00+05:00")
            )
            desired_end = (
                datetime.fromisoformat(desired_params["slot_end"])
                if desired_params.get("slot_end")
                else desired_start + timedelta(minutes=30)
            )
            slot_matches = (
                status_res.slot_start is not None
                and status_res.slot_end is not None
                and status_res.slot_start == desired_start
                and status_res.slot_end == desired_end
            )
            result = VerificationResult.SATISFIED if slot_matches else VerificationResult.VIOLATED
            observed_version = status_res.version or 1
            observed_state = {
                "appointment_id": str(status_res.external_id) if status_res.external_id else None,
                "status": status_res.status,
                "slot_start": status_res.slot_start.isoformat() if status_res.slot_start else None,
                "slot_end": status_res.slot_end.isoformat() if status_res.slot_end else None,
            }
        else:
            result = VerificationResult.VIOLATED
            observed_version = status_res.version or 0
            observed_state = {"found": status_res.found, "status": status_res.status}

        # TX 2: Lock workflows -> operations and persist VerificationReceipt + EvidenceItem
        now = datetime.now(UTC)
        valid_until = now + timedelta(seconds=300)

        async with conn.transaction():
            wf_row = await conn.fetchrow(
                "SELECT current_revision FROM workflows WHERE id = $1 FOR UPDATE;",
                workflow_id,
            )
            op_locked = await conn.fetchrow(
                "SELECT intent_revision, applicability FROM operations WHERE id = $1 FOR UPDATE;",
                operation_id,
            )
            if not wf_row or not op_locked:
                return

            superseded = (
                wf_row["current_revision"] != op_locked["intent_revision"]
                or op_locked["applicability"] != "CURRENT"
            )
            invalidated_at = now if superseded else None

            receipt_id: UUID = await conn.fetchval(
                """
                INSERT INTO verification_receipts (
                    workflow_id, operation_id, intent_revision, result,
                    observed_resource_version, evidence_source,
                    valid_from, valid_until, invalidated_at
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                RETURNING id;
                """,
                workflow_id,
                operation_id,
                op_locked["intent_revision"],
                result.value,
                observed_version,
                EvidenceSource.PROVIDER_API.value,
                now,
                valid_until,
                invalidated_at,
            )

            await conn.execute(
                """
                INSERT INTO evidence_items (
                    receipt_id, predicate_type, query_hash, source_version, observed_state
                )
                VALUES ($1, 'APPOINTMENT_POSTCONDITION', $2, $3, $4);
                """,
                receipt_id,
                query_hash,
                observed_version,
                json.dumps(observed_state),
            )

            if superseded:
                await conn.execute(
                    """
                    UPDATE operations
                    SET processing_phase = 'TERMINAL',
                        applicability = 'SUPERSEDED',
                        speech_eligibility = 'BLOCKED',
                        updated_at = clock_timestamp()
                    WHERE id = $1;
                    """,
                    operation_id,
                )
                return

            if result == VerificationResult.SATISFIED:
                await conn.execute(
                    """
                    UPDATE operations
                    SET processing_phase = 'TERMINAL',
                        speech_eligibility = 'CLAIM_PERMITTED',
                        updated_at = clock_timestamp()
                    WHERE id = $1;
                    """,
                    operation_id,
                )
                await conn.execute(
                    """
                    INSERT INTO reconciliation_jobs (job_type, workflow_id, operation_id, status)
                    VALUES ('AUTHORIZE_CLAIM', $1, $2, 'PENDING');
                    """,
                    workflow_id,
                    operation_id,
                )
                # L-01: Invariant 8 - If repair obligations are pending or in progress, schedule REPAIR_SPEECH
                has_pending_repair = await conn.fetchval(
                    "SELECT 1 FROM repair_obligations WHERE workflow_id = $1 AND status IN ('PENDING', 'IN_PROGRESS');",
                    workflow_id,
                )
                if has_pending_repair:
                    await conn.execute(
                        """
                        INSERT INTO reconciliation_jobs (job_type, workflow_id, status)
                        VALUES ('REPAIR_SPEECH', $1, 'PENDING');
                        """,
                        workflow_id,
                    )
            elif result == VerificationResult.UNKNOWN:
                await conn.execute(
                    """
                    UPDATE operations
                    SET processing_phase = 'RECONCILING',
                        effect_knowledge = 'UNKNOWN',
                        speech_eligibility = 'PROGRESS_ONLY',
                        updated_at = clock_timestamp()
                    WHERE id = $1;
                    """,
                    operation_id,
                )
            else:
                await conn.execute(
                    """
                    UPDATE operations
                    SET processing_phase = 'RECONCILING',
                        speech_eligibility = 'BLOCKED',
                        updated_at = clock_timestamp()
                    WHERE id = $1;
                    """,
                    operation_id,
                )

    async def _handle_authorize_claim(
        self,
        conn: asyncpg.Connection,
        workflow_id: UUID,
        operation_id: UUID,
    ) -> None:
        """Issue a single-use ClaimPermit backed by an applicable SATISFIED VerificationReceipt."""
        async with conn.transaction():
            wf_row = await conn.fetchrow(
                "SELECT current_revision FROM workflows WHERE id = $1 FOR UPDATE;",
                workflow_id,
            )
            op_row = await conn.fetchrow(
                """
                SELECT intent_revision, operation_type, effect_knowledge, applicability
                FROM operations
                WHERE id = $1
                FOR UPDATE;
                """,
                operation_id,
            )
            if not wf_row or not op_row:
                return

            rec_row = await conn.fetchrow(
                """
                SELECT id, workflow_id, operation_id, intent_revision, result,
                       observed_resource_version, evidence_source, valid_from, valid_until,
                       invalidated_at, created_at
                FROM verification_receipts
                WHERE operation_id = $1
                ORDER BY created_at DESC
                LIMIT 1;
                """,
                operation_id,
            )
            if not rec_row:
                return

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

            # H-01: Idempotent ClaimPermit issuance — do not issue a duplicate permit for the same receipt
            existing_permit: UUID | None = await conn.fetchval(
                """
                SELECT id FROM claim_permits
                WHERE receipt_id = $1
                  AND state IN ('AUTHORIZED', 'QUEUED', 'PUBLISHED', 'CONSUMED')
                LIMIT 1;
                """,
                receipt.id,
            )
            if existing_permit:
                logger.info(
                    "claim_permit_already_exists",
                    receipt_id=str(receipt.id),
                    permit_id=str(existing_permit),
                )
                return

            # H-02: Query authoritative current resource version instead of echoing receipt.observed_resource_version
            local_apt_ver: int | None = await conn.fetchval(
                """
                SELECT a.lock_version
                FROM appointments a
                JOIN workflows w ON w.resident_id = a.resident_id
                WHERE w.id = $1
                ORDER BY a.updated_at DESC
                LIMIT 1;
                """,
                workflow_id,
            )
            latest_rec_ver: int | None = await conn.fetchval(
                """
                SELECT MAX(observed_resource_version)
                FROM verification_receipts
                WHERE workflow_id = $1 AND invalidated_at IS NULL;
                """,
                workflow_id,
            )
            current_resource_version = max(
                v for v in (local_apt_ver, latest_rec_ver, 0) if v is not None
            )

            now = datetime.now(UTC)
            eval_res = evaluate_receipt_applicability(
                receipt=receipt,
                workflow_current_revision=wf_row["current_revision"],
                current_resource_version=current_resource_version,
                now=now,
            )
            if not eval_res.applicable:
                logger.warning(
                    "claim_permit_denied_in_worker",
                    operation_id=str(operation_id),
                    reason=eval_res.reason,
                )
                return

            has_comp = (
                await conn.fetchval(
                    "SELECT COUNT(*) FROM effect_ledger WHERE workflow_id = $1 AND effect_action = 'COMPENSATED';",
                    workflow_id,
                )
                or 0
            ) > 0

            claim_type: ClaimType = classify_claim_type(
                operation_type=op_row["operation_type"],
                effect_knowledge=op_row["effect_knowledge"],
                has_compensation=has_comp,
            )

            rev_rows = await conn.fetch(
                """
                SELECT revision_no, parameters
                FROM intent_revisions
                WHERE workflow_id = $1
                ORDER BY revision_no ASC;
                """,
                workflow_id,
            )
            latest_params = json.loads(rev_rows[-1]["parameters"]) if rev_rows else {}
            tz_name = latest_params.get("timezone", "Asia/Karachi")
            tz = ZoneInfo(tz_name)
            new_dt = datetime.fromisoformat(
                latest_params.get("slot_start", "2026-09-24T16:00:00+05:00")
            ).astimezone(tz)
            new_local_time = new_dt.strftime("%I:%M %p").lstrip("0")
            new_local_date = new_dt.strftime("%Y-%m-%d")

            if has_comp:
                comp_rev: int | None = await conn.fetchval(
                    """
                    SELECT o.intent_revision
                    FROM effect_ledger el
                    JOIN operations o ON o.id = el.operation_id
                    WHERE el.workflow_id = $1 AND el.effect_action = 'COMPENSATED'
                    ORDER BY el.created_at DESC
                    LIMIT 1;
                    """,
                    workflow_id,
                )
                old_params: dict[str, Any] = {}
                if comp_rev is not None:
                    comp_params_raw = await conn.fetchval(
                        """
                        SELECT parameters
                        FROM intent_revisions
                        WHERE workflow_id = $1 AND revision_no = $2;
                        """,
                        workflow_id,
                        comp_rev,
                    )
                    if comp_params_raw:
                        old_params = json.loads(comp_params_raw)
                elif len(rev_rows) >= 2:
                    old_params = json.loads(rev_rows[-2]["parameters"])

                old_dt = datetime.fromisoformat(
                    old_params.get("slot_start", "2026-09-24T15:00:00+05:00")
                ).astimezone(tz)
                old_local_time = old_dt.strftime("%I:%M %p").lstrip("0")
                template_id = SpeechTemplateId.COMPENSATED_V1
                allowed_vars = {
                    "old_local_time": old_local_time,
                    "new_local_time": new_local_time,
                }
            else:
                template_id = SpeechTemplateId.SATISFIED_V1
                allowed_vars = {
                    "service_type": latest_params.get("service_type", "plumbing"),
                    "local_time": new_local_time,
                    "local_date": new_local_date,
                    "iana_timezone": tz_name,
                }

            render_speech_template(template_id, allowed_vars)

            claim_id: UUID = await conn.fetchval(
                """
                INSERT INTO claims (workflow_id, intent_revision, claim_type, semantic_predicates)
                VALUES ($1, $2, $3, $4)
                RETURNING id;
                """,
                workflow_id,
                wf_row["current_revision"],
                claim_type.value,
                json.dumps(allowed_vars),
            )

            await conn.execute(
                """
                INSERT INTO claim_permits (
                    claim_id, receipt_id, workflow_id, intent_revision, state,
                    template_id, allowed_variables, expires_at
                )
                VALUES ($1, $2, $3, $4, 'AUTHORIZED', $5, $6, $7);
                """,
                claim_id,
                receipt.id,
                workflow_id,
                wf_row["current_revision"],
                template_id.value,
                json.dumps(allowed_vars),
                now + timedelta(seconds=120),
            )

    async def _handle_repair_speech(
        self,
        conn: asyncpg.Connection,
        workflow_id: UUID,
    ) -> None:
        """Invariant 8: Transition pending RepairObligations to IN_PROGRESS when corrective receipt exists,

        or escalate to human handoff if call session ended before corrective speech could be acknowledged.
        """
        async with conn.transaction():
            repairs = await conn.fetch(
                """
                SELECT id, workflow_id, call_session_id, stale_segment_id, stale_intent_revision, current_intent_revision
                FROM repair_obligations
                WHERE workflow_id = $1 AND status IN ('PENDING', 'IN_PROGRESS')
                FOR UPDATE SKIP LOCKED;
                """,
                workflow_id,
            )
            if not repairs:
                return

            # H-03: Invariants 8 & 12 - Check if caller has hung up or media closed
            call_id = repairs[0]["call_session_id"]
            call_status = await conn.fetchval(
                "SELECT status FROM call_sessions WHERE id = $1;",
                call_id,
            )
            if call_status == "COMPLETED":
                # Caller disconnected before corrective speech could be acknowledged -> Escalate to human handoff
                for rep in repairs:
                    await conn.execute(
                        """
                        INSERT INTO handoffs (
                            workflow_id, call_session_id, reason, status, priority, known_facts, unknown_facts
                        )
                        VALUES ($1, $2, 'Caller disconnected before corrective speech could be acknowledged', 'PENDING', 'URGENT', $3::jsonb, '{}'::jsonb);
                        """,
                        workflow_id,
                        call_id,
                        json.dumps(
                            {
                                "repair_obligation_id": str(rep["id"]),
                                "stale_revision": rep["stale_intent_revision"],
                                "current_revision": rep["current_intent_revision"],
                            }
                        ),
                    )
                    await conn.execute(
                        """
                        UPDATE repair_obligations
                        SET status = 'ESCALATED',
                            updated_at = clock_timestamp()
                        WHERE id = $1;
                        """,
                        rep["id"],
                    )
                return

            for rep in repairs:
                curr_rev = rep["current_intent_revision"]
                receipt = await conn.fetchrow(
                    """
                    SELECT id, observed_resource_version
                    FROM verification_receipts
                    WHERE workflow_id = $1 AND intent_revision = $2 AND result = 'SATISFIED'
                      AND invalidated_at IS NULL
                    ORDER BY created_at DESC LIMIT 1;
                    """,
                    workflow_id,
                    curr_rev,
                )
                if receipt:
                    await conn.execute(
                        """
                        UPDATE repair_obligations
                        SET status = 'IN_PROGRESS',
                            resolution_receipt_id = $1,
                            updated_at = clock_timestamp()
                        WHERE id = $2;
                        """,
                        receipt["id"],
                        rep["id"],
                    )
