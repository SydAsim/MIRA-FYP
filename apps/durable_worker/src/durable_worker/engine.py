"""Durable execution engine: DISPATCH_RECORDED before send, UNKNOWN recovery, and reconciliation."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID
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
                retry_delay_seconds=0.1
                if job_type in {"VERIFY_OPERATION", "RECONCILE_OPERATION"}
                else 5.0,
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
                SELECT o.id, o.idempotency_key, o.request_hash, o.operation_type,
                       o.intent_revision, o.applicability, o.processing_phase,
                       o.target_appointment_id, w.resident_id
                FROM operations o
                JOIN workflows w ON w.id = o.workflow_id
                WHERE o.id = $1
                FOR UPDATE OF o;
                """,
                operation_id,
            )
            if not op_row:
                return

            # A reclaimed DISPATCH_RECORDED operation is ambiguous; reconcile, never resend.
            if op_row["processing_phase"] == "DISPATCH_RECORDED":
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
                return

            # Guard against dispatching superseded or non-READY operations.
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
            resident_id: UUID = op_row["resident_id"]
            slot_start = datetime.fromisoformat(
                params.get("slot_start", params.get("new_slot_start", "2026-09-24T15:00:00+05:00"))
            )
            slot_end = datetime.fromisoformat(
                params.get("slot_end", params.get("new_slot_end", "2026-09-24T15:30:00+05:00"))
            )
            contractor_id = UUID(
                params.get("contractor_id", "00000000-0000-0000-0000-000000000099")
            )
            external_booking_id: UUID | None = None

            if op_row["operation_type"] != "CREATE_APPOINTMENT":
                target = await conn.fetchrow(
                    """
                    SELECT provider_booking_id, status, lock_version
                    FROM appointments
                    WHERE id = $1 AND resident_id = $2
                    FOR UPDATE;
                    """,
                    op_row["target_appointment_id"],
                    resident_id,
                )
                if (
                    not target
                    or not target["provider_booking_id"]
                    or target["status"] != "CONFIRMED"
                    or target["lock_version"] != params.get("expected_resource_version")
                ):
                    await conn.execute(
                        """
                        UPDATE operations
                        SET processing_phase = 'TERMINAL',
                            effect_knowledge = 'ABSENT',
                            speech_eligibility = 'BLOCKED',
                            updated_at = clock_timestamp()
                        WHERE id = $1;
                        """,
                        operation_id,
                    )
                    return
                external_booking_id = target["provider_booking_id"]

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
            endpoint_url = {
                "CREATE_APPOINTMENT": "/api/v1/appointments",
                "RESCHEDULE_APPOINTMENT": "/api/v1/appointments/{id}/reschedule",
                "CANCEL_APPOINTMENT": "/api/v1/appointments/{id}/cancel",
            }.get(op_row["operation_type"], "/api/v1/appointments")
            attempt = await conn.fetchrow(
                """
                INSERT INTO operation_attempts (operation_id, attempt_no, endpoint_url, request_payload)
                VALUES ($1, 1, $2, $3)
                ON CONFLICT (operation_id, attempt_no) DO NOTHING
                RETURNING id, started_at;
                """,
                operation_id,
                endpoint_url,
                json.dumps(
                    {
                        "idempotency_key": idempotency_key,
                        "resident_id": str(resident_id),
                        "provider_booking_id": (
                            str(external_booking_id) if external_booking_id else None
                        ),
                        "slot_start": slot_start.isoformat(),
                        "slot_end": slot_end.isoformat(),
                        "clinic_doctor": params.get("clinic_doctor"),
                        "clinic_intent": params.get("clinic_intent"),
                    }
                ),
            )
        # TX 1 committed; zero DB locks held during HTTP request

        # Network I/O (Outside all database transactions/locks)
        operation_type = op_row["operation_type"]
        if operation_type == "CREATE_APPOINTMENT":
            dispatch_res = await self.provider_adapter.dispatch_create(
                idempotency_key=idempotency_key,
                resident_id=resident_id,
                contractor_id=contractor_id,
                slot_start=slot_start,
                slot_end=slot_end,
                service_type=str(params.get("category", "PLUMBING")),
                clinic_doctor=(
                    str(params["clinic_doctor"]) if params.get("clinic_doctor") else None
                ),
                patient_name=(
                    str(params["patient_name"]) if params.get("patient_name") else None
                ),
                clinic_intent=(
                    str(params["clinic_intent"]) if params.get("clinic_intent") else None
                ),
                call_id=str(params["call_id"]) if params.get("call_id") else None,
            )
        elif operation_type == "RESCHEDULE_APPOINTMENT" and external_booking_id:
            dispatch_res = await self.provider_adapter.dispatch_reschedule(
                idempotency_key=idempotency_key,
                resident_id=resident_id,
                external_id=external_booking_id,
                new_start=slot_start,
                new_end=slot_end,
            )
        elif operation_type == "CANCEL_APPOINTMENT" and external_booking_id:
            dispatch_res = await self.provider_adapter.dispatch_cancel(
                idempotency_key=idempotency_key,
                resident_id=resident_id,
                external_id=external_booking_id,
            )
        else:
            raise ValueError(f"Unsupported operation dispatch: {operation_type}")

        # TX 2: Persist provider outcome or UNKNOWN recovery state
        async with conn.transaction():
            if attempt:
                await conn.execute(
                    """
                    UPDATE operation_attempts
                    SET response_status = $1, response_body = $2,
                        error_message = $3, finished_at = clock_timestamp()
                    WHERE id = $4;
                    """,
                    200 if dispatch_res.status == "SUCCESS" else 500,
                    json.dumps(dispatch_res.payload),
                    dispatch_res.error_message,
                    attempt["id"],
                )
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
            elif dispatch_res.effect_knowledge == EffectKnowledge.ABSENT:
                await conn.execute(
                    """
                    UPDATE operations
                    SET processing_phase = 'TERMINAL',
                        effect_knowledge = 'ABSENT',
                        speech_eligibility = 'BLOCKED',
                        updated_at = clock_timestamp()
                    WHERE id = $1;
                    """,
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
                SELECT o.id, o.idempotency_key, o.applicability, o.intent_revision,
                       o.operation_type, w.resident_id
                FROM operations o
                JOIN workflows w ON w.id = o.workflow_id
                WHERE o.id = $1;
                """,
                operation_id,
            )
            if not op_row:
                return

            idempotency_key: str = op_row["idempotency_key"]
            applicability: str = op_row["applicability"]
            op_intent_revision: int = op_row["intent_revision"]
            resident_id: UUID = op_row["resident_id"]

        # Network I/O 1: Query external provider status (no DB lock)
        status_res = await self.provider_adapter.lookup_by_idempotency(idempotency_key)

        if status_res.error_message:
            raise RuntimeError(f"Provider reconciliation lookup failed: {status_res.error_message}")
        if status_res.found and status_res.resident_id != resident_id:
            raise RuntimeError(
                "Provider reconciliation returned a booking owned by another resident"
            )

        # Reconcile a superseded commit without resending the original mutation.
        if (
            status_res.found
            and applicability == "SUPERSEDED"
            and status_res.external_id
            and status_res.status != "CANCELLED"
        ):
            cancel_result = await self.provider_adapter.dispatch_cancel(
                idempotency_key=f"comp-{idempotency_key}",
                resident_id=resident_id,
                external_id=status_res.external_id,
            )
            # Always inspect postconditions after compensation, including ambiguous responses.
            status_res = await self.provider_adapter.lookup_appointment(status_res.external_id)
            if status_res.error_message or status_res.status != "CANCELLED":
                raise RuntimeError(
                    "Provider compensation remains ambiguous; reconciliation will retry safely"
                )
            if cancel_result.effect_knowledge == EffectKnowledge.ABSENT:
                raise RuntimeError("Provider rejected compensation before the effect was applied")

        async with conn.transaction():
            if applicability == "SUPERSEDED":
                current = await conn.fetchrow(
                    """
                    SELECT w.current_revision, ir.intent_type, ir.parameters
                    FROM workflows w
                    LEFT JOIN intent_revisions ir
                      ON ir.workflow_id = w.id AND ir.revision_no = w.current_revision
                    WHERE w.id = $1
                    FOR UPDATE OF w;
                    """,
                    workflow_id,
                )
                if current:
                    await conn.fetch(
                        """
                        SELECT id FROM operations
                        WHERE workflow_id = $1
                          AND (
                              id = $2
                              OR (
                                  intent_revision = $3
                                  AND operation_type IN ('CANCEL_APPOINTMENT', 'CREATE_APPOINTMENT')
                              )
                          )
                        ORDER BY id
                        FOR UPDATE;
                        """,
                        workflow_id,
                        operation_id,
                        current["current_revision"],
                    )
                await conn.execute(
                    """
                    UPDATE operations
                    SET processing_phase = 'TERMINAL',
                        effect_knowledge = $1,
                        speech_eligibility = 'BLOCKED',
                        reconciliation_required = false,
                        updated_at = clock_timestamp()
                    WHERE id = $2;
                    """,
                    "COMPENSATED" if status_res.found else "ABSENT",
                    operation_id,
                )

                if status_res.found and status_res.external_id and current:
                    old_params_raw = await conn.fetchval(
                        """
                        SELECT parameters FROM intent_revisions
                        WHERE workflow_id = $1 AND revision_no = $2;
                        """,
                        workflow_id,
                        op_intent_revision,
                    )
                    old_params: dict[str, Any] = (
                        json.loads(old_params_raw) if old_params_raw else {}
                    )
                    old_ticket_id = old_params.get("ticket_id")
                    if not old_ticket_id:
                        raise RuntimeError("Superseded booking has no linked maintenance ticket")
                    old_appointment_id: UUID = await conn.fetchval(
                        """
                        INSERT INTO appointments (
                            ticket_id, resident_id, contractor_id, slot_start, slot_end,
                            iana_timezone, status, provider_booking_id
                        )
                        VALUES ($1, $2, $3, $4, $5, $6, 'CANCELLED', $7)
                        ON CONFLICT (provider_booking_id) WHERE provider_booking_id IS NOT NULL
                        DO UPDATE SET status = 'CANCELLED',
                                      lock_version = appointments.lock_version + 1,
                                      updated_at = clock_timestamp()
                        RETURNING id;
                        """,
                        UUID(old_ticket_id),
                        resident_id,
                        status_res.contractor_id,
                        status_res.slot_start,
                        status_res.slot_end,
                        old_params.get("timezone", "Asia/Karachi"),
                        status_res.external_id,
                    )
                    await conn.execute(
                        """
                        UPDATE maintenance_tickets
                        SET status = 'OPEN', updated_at = clock_timestamp()
                        WHERE id = $1;
                        """,
                        UUID(old_ticket_id),
                    )
                    await conn.execute(
                        """
                        INSERT INTO effect_ledger (
                            workflow_id, operation_id, entity_type, entity_id,
                            effect_action, before_state, after_state
                        )
                        VALUES ($1, $2, 'PROVIDER_APPOINTMENT', $3, 'COMPENSATED', $4, $5);
                        """,
                        workflow_id,
                        operation_id,
                        old_appointment_id,
                        json.dumps({"status": "CONFIRMED"}),
                        json.dumps({"status": "CANCELLED"}),
                    )
                    if current["intent_type"] == "CANCEL_APPOINTMENT":
                        await self._satisfy_reconciled_cancellation(
                            conn,
                            workflow_id,
                            current["current_revision"],
                            old_appointment_id,
                            status_res,
                        )
                    elif current["intent_type"] in {"BOOK_APPOINTMENT", "RESCHEDULE_APPOINTMENT"}:
                        await self._queue_current_replacement(
                            conn,
                            workflow_id,
                            current["current_revision"],
                            status_res.external_id,
                        )

                elif not status_res.found and current:
                    if current["intent_type"] in {"BOOK_APPOINTMENT", "RESCHEDULE_APPOINTMENT"}:
                        await self._queue_current_replacement(
                            conn,
                            workflow_id,
                            current["current_revision"],
                            None,
                        )
                    elif current["intent_type"] == "CANCEL_APPOINTMENT":
                        await conn.execute(
                            """
                            UPDATE operations
                            SET processing_phase = 'TERMINAL',
                                effect_knowledge = 'ABSENT',
                                applicability = 'CURRENT',
                                speech_eligibility = 'BLOCKED',
                                reconciliation_required = false,
                                updated_at = clock_timestamp()
                            WHERE workflow_id = $1 AND intent_revision = $2
                              AND operation_type = 'CANCEL_APPOINTMENT';
                            """,
                            workflow_id,
                            current["current_revision"],
                        )
                return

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

                await conn.execute(
                    """
                    UPDATE operations
                    SET processing_phase = 'VERIFYING',
                        effect_knowledge = 'PRESENT',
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
                await conn.execute(
                    """
                    UPDATE operations
                    SET processing_phase = 'READY',
                        effect_knowledge = 'ABSENT',
                        reconciliation_required = false,
                        updated_at = clock_timestamp()
                    WHERE id = $1;
                    """,
                    operation_id,
                )
                await conn.execute(
                    """
                    INSERT INTO reconciliation_jobs (job_type, workflow_id, operation_id, status)
                    VALUES ('DISPATCH_OPERATION', $1, $2, 'PENDING');
                    """,
                    workflow_id,
                    operation_id,
                )

    async def _queue_current_replacement(
        self,
        conn: asyncpg.Connection,
        workflow_id: UUID,
        current_revision: int,
        superseded_booking_id: UUID | None,
    ) -> UUID:
        """Reactivate the already-created current revision operation after reconciliation."""
        new_op_id: UUID | None = await conn.fetchval(
            """
            UPDATE operations
            SET processing_phase = 'READY',
                effect_knowledge = 'NOT_ATTEMPTED',
                applicability = 'CURRENT',
                speech_eligibility = 'BLOCKED',
                updated_at = clock_timestamp()
            WHERE workflow_id = $1 AND intent_revision = $2
              AND operation_type = 'CREATE_APPOINTMENT'
            RETURNING id;
            """,
            workflow_id,
            current_revision,
        )
        if not new_op_id:
            raise RuntimeError("Current revision has no prepared replacement operation")

        params_raw = await conn.fetchval(
            """
            SELECT parameters FROM intent_revisions
            WHERE workflow_id = $1 AND revision_no = $2;
            """,
            workflow_id,
            current_revision,
        )
        params = json.loads(params_raw) if params_raw else {}
        if superseded_booking_id:
            params["superseded_provider_booking_id"] = str(superseded_booking_id)
            await conn.execute(
                "UPDATE intent_revisions SET parameters = $1 WHERE workflow_id = $2 AND revision_no = $3;",
                json.dumps(params),
                workflow_id,
                current_revision,
            )
        await conn.execute(
            """
            INSERT INTO reconciliation_jobs (job_type, workflow_id, operation_id, status)
            VALUES ('DISPATCH_OPERATION', $1, $2, 'PENDING');
            """,
            workflow_id,
            new_op_id,
        )
        return new_op_id

    async def _satisfy_reconciled_cancellation(
        self,
        conn: asyncpg.Connection,
        workflow_id: UUID,
        current_revision: int,
        appointment_id: UUID,
        provider_state: Any,
    ) -> None:
        """Record a revision-bound cancellation receipt after provider postcondition inspection."""
        op_id = await conn.fetchval(
            """
            UPDATE operations
            SET processing_phase = 'TERMINAL',
                effect_knowledge = 'PRESENT',
                applicability = 'CURRENT',
                speech_eligibility = 'CLAIM_PERMITTED',
                target_appointment_id = $1,
                updated_at = clock_timestamp()
            WHERE workflow_id = $2 AND intent_revision = $3
              AND operation_type = 'CANCEL_APPOINTMENT'
            RETURNING id;
            """,
            appointment_id,
            workflow_id,
            current_revision,
        )
        if not op_id:
            raise RuntimeError("Current cancellation operation was not prepared")
        observed_version = await conn.fetchval(
            "SELECT lock_version FROM appointments WHERE id = $1;",
            appointment_id,
        )
        now = datetime.now(UTC)
        receipt_id: UUID = await conn.fetchval(
            """
            INSERT INTO verification_receipts (
                workflow_id, operation_id, intent_revision, result,
                observed_resource_version, evidence_source, valid_from, valid_until
            )
            VALUES ($1, $2, $3, 'SATISFIED', $4, 'PROVIDER_RECONCILIATION', $5, $6)
            RETURNING id;
            """,
            workflow_id,
            op_id,
            current_revision,
            observed_version or provider_state.version or 1,
            now,
            now + timedelta(seconds=300),
        )
        query_hash = hashlib.sha256(
            f"provider_booking_cancelled:{provider_state.external_id}".encode()
        ).hexdigest()
        await conn.execute(
            """
            INSERT INTO evidence_items (
                receipt_id, predicate_type, query_hash, source_version, observed_state
            )
            VALUES ($1, 'PROVIDER_BOOKING_CANCELLED', $2, $3, $4);
            """,
            receipt_id,
            query_hash,
            provider_state.version or 1,
            json.dumps(
                {
                    "provider_booking_id": str(provider_state.external_id),
                    "resident_id": str(provider_state.resident_id),
                    "status": provider_state.status,
                }
            ),
        )
        await conn.execute(
            """
            UPDATE maintenance_tickets
            SET status = 'CLOSED', updated_at = clock_timestamp()
            WHERE id = (
                SELECT ticket_id FROM appointments WHERE id = $1
            );
            """,
            appointment_id,
        )
        await conn.execute(
            """
            INSERT INTO effect_ledger (
                workflow_id, operation_id, entity_type, entity_id,
                effect_action, before_state, after_state
            )
            VALUES ($1, $2, 'APPOINTMENT', $3, 'CANCELLED', $4, $5);
            """,
            workflow_id,
            op_id,
            appointment_id,
            json.dumps({"status": "CONFIRMED"}),
            json.dumps({"status": "CANCELLED"}),
        )
        await conn.execute(
            """
            INSERT INTO workflow_events (
                workflow_id, workflow_sequence, event_type, intent_revision, operation_id, payload
            )
            VALUES (
                $1,
                (SELECT COALESCE(MAX(workflow_sequence), 0) + 1
                 FROM workflow_events WHERE workflow_id = $1),
                'VERIFICATION_RECEIPT_CREATED',
                $2,
                $3,
                $4
            );
            """,
            workflow_id,
            current_revision,
            op_id,
            json.dumps({"receipt_id": str(receipt_id), "result": "SATISFIED"}),
        )
        await conn.execute(
            """
            INSERT INTO reconciliation_jobs (job_type, workflow_id, operation_id, status)
            VALUES ('AUTHORIZE_CLAIM', $1, $2, 'PENDING');
            """,
            workflow_id,
            op_id,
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
                SELECT o.id, o.idempotency_key, o.intent_revision, o.operation_type,
                       o.applicability, o.target_appointment_id, o.processing_phase,
                       w.resident_id
                FROM operations o
                JOIN workflows w ON w.id = o.workflow_id
                WHERE o.id = $1;
                """,
                operation_id,
            )
            if not op_row:
                return
            if op_row["processing_phase"] == "TERMINAL":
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
        resident_id: UUID = op_row["resident_id"]

        # Network I/O outside transaction/locks
        status_res = await self.provider_adapter.lookup_by_idempotency(idempotency_key)
        query_hash = hashlib.sha256(f"lookup_by_idempotency:{idempotency_key}".encode()).hexdigest()
        superseded_booking_state = None
        superseded_booking_id = desired_params.get("superseded_provider_booking_id")
        if superseded_booking_id:
            superseded_booking_state = await self.provider_adapter.lookup_appointment(
                UUID(superseded_booking_id)
            )

        # Evaluate postconditions -> SATISFIED | VIOLATED | UNKNOWN
        if status_res.error_message:
            result = VerificationResult.UNKNOWN
            observed_version = status_res.version or 0
            observed_state: dict[str, Any] = {"error": status_res.error_message}
        elif not status_res.found:
            result = VerificationResult.UNKNOWN
            observed_version = status_res.version or 0
            observed_state = {"found": False}
        elif status_res.resident_id != resident_id:
            result = VerificationResult.UNKNOWN
            observed_version = status_res.version or 0
            observed_state = {"error": "Provider booking owner did not match workflow resident"}
        elif op_row["operation_type"] == "CANCEL_APPOINTMENT":
            result = (
                VerificationResult.SATISFIED
                if status_res.status == "CANCELLED"
                else VerificationResult.VIOLATED
            )
            observed_version = status_res.version or 0
            observed_state = {
                "provider_booking_id": str(status_res.external_id)
                if status_res.external_id
                else None,
                "resident_id": str(status_res.resident_id),
                "status": status_res.status,
            }
        elif status_res.status == "CONFIRMED":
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
            old_booking_is_cancelled = not superseded_booking_id or (
                superseded_booking_state is not None
                and not superseded_booking_state.error_message
                and superseded_booking_state.status == "CANCELLED"
                and superseded_booking_state.resident_id == resident_id
            )
            result = (
                VerificationResult.SATISFIED
                if slot_matches and old_booking_is_cancelled
                else VerificationResult.UNKNOWN
                if superseded_booking_id and not old_booking_is_cancelled
                else VerificationResult.VIOLATED
            )
            observed_version = status_res.version or 1
            observed_state = {
                "provider_booking_id": (
                    str(status_res.external_id) if status_res.external_id else None
                ),
                "resident_id": str(status_res.resident_id),
                "status": status_res.status,
                "slot_start": status_res.slot_start.isoformat() if status_res.slot_start else None,
                "slot_end": status_res.slot_end.isoformat() if status_res.slot_end else None,
                "superseded_booking_status": (
                    superseded_booking_state.status if superseded_booking_state else None
                ),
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
                """
                SELECT intent_revision, applicability, operation_type, target_appointment_id,
                       processing_phase
                FROM operations WHERE id = $1 FOR UPDATE;
                """,
                operation_id,
            )
            if not wf_row or not op_locked:
                return
            if op_locked["processing_phase"] == "TERMINAL":
                return

            superseded = (
                wf_row["current_revision"] != op_locked["intent_revision"]
                or op_locked["applicability"] != "CURRENT"
            )
            invalidated_at = now if superseded else None

            local_appointment_id = op_locked["target_appointment_id"]
            if result == VerificationResult.SATISFIED:
                try:
                    if status_res.slot_start is None or status_res.slot_end is None:
                        raise ValueError("Verified booking is missing provider slot details")
                    verified_slot_start = status_res.slot_start
                    verified_slot_end = status_res.slot_end
                    verified_provider_id = status_res.external_id
                    if verified_provider_id is None:
                        raise ValueError("Verified booking is missing its provider ID")
                    if op_locked["operation_type"] == "CREATE_APPOINTMENT":
                        ticket_raw = desired_params.get("ticket_id")
                        if not ticket_raw or status_res.contractor_id is None:
                            raise ValueError("Verified booking is missing its ticket or contractor")
                        local_appointment_id = await conn.fetchval(
                            """
                            INSERT INTO appointments (
                                ticket_id, resident_id, contractor_id, slot_start, slot_end,
                                iana_timezone, status, provider_booking_id
                            )
                            VALUES ($1, $2, $3, $4, $5, $6, 'CONFIRMED', $7)
                            ON CONFLICT (provider_booking_id) WHERE provider_booking_id IS NOT NULL
                            DO UPDATE SET status = 'CONFIRMED',
                                          slot_start = EXCLUDED.slot_start,
                                          slot_end = EXCLUDED.slot_end,
                                          lock_version = appointments.lock_version + CASE
                                              WHEN appointments.status IS DISTINCT FROM EXCLUDED.status
                                                OR appointments.slot_start IS DISTINCT FROM EXCLUDED.slot_start
                                                OR appointments.slot_end IS DISTINCT FROM EXCLUDED.slot_end
                                              THEN 1 ELSE 0
                                          END,
                                          updated_at = clock_timestamp()
                            RETURNING id;
                            """,
                            UUID(ticket_raw),
                            resident_id,
                            status_res.contractor_id,
                            verified_slot_start,
                            verified_slot_end,
                            desired_params.get("timezone", "Asia/Karachi"),
                            verified_provider_id,
                        )
                        await conn.execute(
                            """
                            UPDATE maintenance_tickets
                            SET status = 'SCHEDULED', updated_at = clock_timestamp()
                            WHERE id = $1;
                            """,
                            UUID(ticket_raw),
                        )
                    elif op_locked["operation_type"] == "RESCHEDULE_APPOINTMENT":
                        local_appointment_id = await conn.fetchval(
                            """
                            UPDATE appointments
                            SET slot_start = $1, slot_end = $2, status = 'CONFIRMED',
                                lock_version = lock_version + 1, updated_at = clock_timestamp()
                            WHERE id = $3 AND resident_id = $4
                              AND provider_booking_id = $5
                              AND lock_version = $6
                            RETURNING id;
                            """,
                            verified_slot_start,
                            verified_slot_end,
                            op_locked["target_appointment_id"],
                            resident_id,
                            verified_provider_id,
                            desired_params.get("expected_resource_version"),
                        )
                    else:
                        local_appointment_id = await conn.fetchval(
                            """
                            UPDATE appointments
                            SET status = 'CANCELLED',
                                lock_version = lock_version + 1,
                                updated_at = clock_timestamp()
                            WHERE id = $1 AND resident_id = $2
                              AND provider_booking_id = $3
                              AND status = 'CONFIRMED'
                              AND lock_version = $4
                            RETURNING id;
                            """,
                            op_locked["target_appointment_id"],
                            resident_id,
                            verified_provider_id,
                            desired_params.get("expected_resource_version"),
                        )
                        if local_appointment_id:
                            await conn.execute(
                                """
                                UPDATE maintenance_tickets
                                SET status = 'CLOSED', updated_at = clock_timestamp()
                                WHERE id = (
                                    SELECT ticket_id FROM appointments WHERE id = $1
                                );
                                """,
                                local_appointment_id,
                            )
                    if not local_appointment_id:
                        raise ValueError(
                            "Appointment version or ownership changed before verification"
                        )
                    before_state: dict[str, Any] | None = None
                    after_state: dict[str, Any]
                    if op_locked["operation_type"] == "CREATE_APPOINTMENT":
                        after_state = {
                            "status": "CONFIRMED",
                            "provider_booking_id": str(verified_provider_id),
                            "slot_start": verified_slot_start.isoformat(),
                            "slot_end": verified_slot_end.isoformat(),
                        }
                        effect_action = "CREATED"
                    elif op_locked["operation_type"] == "RESCHEDULE_APPOINTMENT":
                        before_state = {
                            "status": "CONFIRMED",
                            "slot_start": desired_params.get("prior_slot_start"),
                            "slot_end": desired_params.get("prior_slot_end"),
                        }
                        after_state = {
                            "status": "CONFIRMED",
                            "slot_start": verified_slot_start.isoformat(),
                            "slot_end": verified_slot_end.isoformat(),
                        }
                        effect_action = "MODIFIED"
                    else:
                        before_state = {"status": "CONFIRMED"}
                        after_state = {"status": "CANCELLED"}
                        effect_action = "CANCELLED"
                    await conn.execute(
                        """
                        INSERT INTO effect_ledger (
                            workflow_id, operation_id, entity_type, entity_id,
                            effect_action, before_state, after_state
                        )
                        VALUES ($1, $2, 'APPOINTMENT', $3, $4, $5, $6);
                        """,
                        workflow_id,
                        operation_id,
                        local_appointment_id,
                        effect_action,
                        json.dumps(before_state) if before_state else None,
                        json.dumps(after_state),
                    )
                    await conn.execute(
                        "UPDATE operations SET target_appointment_id = $1 WHERE id = $2;",
                        local_appointment_id,
                        operation_id,
                    )
                except ValueError as exc:
                    result = VerificationResult.UNKNOWN
                    observed_state["local_materialization_error"] = str(exc)

            if result == VerificationResult.SATISFIED and local_appointment_id is not None:
                local_resource_version = await conn.fetchval(
                    "SELECT lock_version FROM appointments WHERE id = $1;",
                    local_appointment_id,
                )
                if local_resource_version is None:
                    result = VerificationResult.UNKNOWN
                    observed_state["local_materialization_error"] = (
                        "Verified appointment is missing from the authoritative database"
                    )
                else:
                    observed_version = local_resource_version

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
            if superseded_booking_id and superseded_booking_state:
                old_query_hash = hashlib.sha256(
                    f"lookup_appointment:{superseded_booking_id}".encode()
                ).hexdigest()
                await conn.execute(
                    """
                    INSERT INTO evidence_items (
                        receipt_id, predicate_type, query_hash, source_version, observed_state
                    )
                    VALUES ($1, 'SUPERSEDED_BOOKING_CANCELLED', $2, $3, $4);
                    """,
                    receipt_id,
                    old_query_hash,
                    superseded_booking_state.version or 0,
                    json.dumps(
                        {
                            "provider_booking_id": superseded_booking_id,
                            "resident_id": str(superseded_booking_state.resident_id),
                            "status": superseded_booking_state.status,
                        }
                    ),
                )

            await conn.execute(
                """
                INSERT INTO workflow_events (
                    workflow_id, workflow_sequence, event_type, intent_revision,
                    operation_id, payload
                )
                VALUES (
                    $1,
                    (SELECT COALESCE(MAX(workflow_sequence), 0) + 1
                     FROM workflow_events WHERE workflow_id = $1),
                    'VERIFICATION_RECEIPT_CREATED',
                    $2,
                    $3,
                    $4
                );
                """,
                workflow_id,
                op_locked["intent_revision"],
                operation_id,
                json.dumps({"receipt_id": str(receipt_id), "result": result.value}),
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
                await conn.execute(
                    """
                    INSERT INTO reconciliation_jobs (
                        job_type, workflow_id, operation_id, status, next_run_at
                    )
                    VALUES (
                        'RECONCILE_OPERATION', $1, $2, 'PENDING',
                        clock_timestamp() + interval '100 milliseconds'
                    );
                    """,
                    workflow_id,
                    operation_id,
                )
            else:
                await conn.execute(
                    """
                    UPDATE operations
                    SET processing_phase = 'TERMINAL',
                        effect_knowledge = 'PRESENT',
                        reconciliation_required = false,
                        speech_eligibility = 'BLOCKED',
                        updated_at = clock_timestamp()
                    WHERE id = $1;
                    """,
                    operation_id,
                )
                call_id = await conn.fetchval(
                    "SELECT call_session_id FROM workflows WHERE id = $1;",
                    workflow_id,
                )
                if call_id:
                    await conn.execute(
                        """
                        INSERT INTO handoffs (
                            workflow_id, call_session_id, reason, status, priority,
                            known_facts, unknown_facts
                        )
                        VALUES ($1, $2, 'Provider postcondition did not match accepted intent',
                                'PENDING', 'URGENT', $3, $4);
                        """,
                        workflow_id,
                        call_id,
                        json.dumps(observed_state),
                        json.dumps({"verification_result": "VIOLATED"}),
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
                SELECT intent_revision, operation_type, effect_knowledge, applicability,
                       target_appointment_id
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
                WHERE a.id = $1;
                """,
                op_row["target_appointment_id"],
            )
            current_resource_version = (
                local_apt_ver if local_apt_ver is not None else receipt.observed_resource_version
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
            language = latest_params.get("speech_language", "ENGLISH")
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
                template_id = {
                    "URDU": SpeechTemplateId.COMPENSATED_UR_V1,
                    "ROMAN_URDU": SpeechTemplateId.COMPENSATED_ROMAN_UR_V1,
                    "PASHTO": SpeechTemplateId.COMPENSATED_PS_V1,
                }.get(language, SpeechTemplateId.COMPENSATED_V1)
                allowed_vars = {
                    "old_local_time": old_local_time,
                    "new_local_time": new_local_time,
                }
            elif op_row["operation_type"] == "CANCEL_APPOINTMENT":
                template_id = {
                    "URDU": SpeechTemplateId.CANCELLED_UR_V1,
                    "ROMAN_URDU": SpeechTemplateId.CANCELLED_ROMAN_UR_V1,
                    "PASHTO": SpeechTemplateId.CANCELLED_PS_V1,
                }.get(language, SpeechTemplateId.CANCELLED_V1)
                allowed_vars = {}
            elif op_row["operation_type"] == "RESCHEDULE_APPOINTMENT":
                template_id = {
                    "URDU": SpeechTemplateId.RESCHEDULED_UR_V1,
                    "ROMAN_URDU": SpeechTemplateId.RESCHEDULED_ROMAN_UR_V1,
                    "PASHTO": SpeechTemplateId.RESCHEDULED_PS_V1,
                }.get(language, SpeechTemplateId.RESCHEDULED_V1)
                allowed_vars = {
                    "local_time": new_local_time,
                    "local_date": new_local_date,
                    "iana_timezone": tz_name,
                }
            else:
                template_id = {
                    "URDU": SpeechTemplateId.SATISFIED_UR_V1,
                    "ROMAN_URDU": SpeechTemplateId.SATISFIED_ROMAN_UR_V1,
                    "PASHTO": SpeechTemplateId.SATISFIED_PS_V1,
                }.get(language, SpeechTemplateId.SATISFIED_V1)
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
