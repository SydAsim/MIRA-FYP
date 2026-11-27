"""View handlers for all 17 App Router frontend screens (S01-S17).

Provides read models, summaries, multi-track trace timelines, and optimistic concurrency mutations.
Enforces Rule 01 (zero medical/allergy fields, 409 Conflict on stale version).
"""

from __future__ import annotations

import json
import subprocess
from datetime import datetime
from typing import Any
from uuid import UUID

import asyncpg

from .errors import ProblemDetailError, StaleResourceVersionConflict


def _resolve_git_commit() -> str:
    """Resolve the current git HEAD commit hash (first 8 chars) at call time."""
    try:
        res = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
        commit = res.stdout.strip()
        return commit[:8] if commit else "unknown"
    except Exception:
        return "unknown"


async def get_public_config(conn: asyncpg.Connection) -> dict[str, Any]:
    """S01: Return synthetic prototype configuration, seeds, and timezone defaults."""
    actor_row = await conn.fetchrow(
        "SELECT id FROM actors WHERE role = 'RESIDENT' ORDER BY created_at ASC LIMIT 1;"
    )
    resident_row = await conn.fetchrow("SELECT id FROM residents ORDER BY created_at ASC LIMIT 1;")
    prop_row = await conn.fetchrow(
        "SELECT id, timezone FROM properties ORDER BY created_at ASC LIMIT 1;"
    )

    default_property_id = (
        str(prop_row["id"]) if prop_row else "00000000-0000-0000-0000-000000000003"
    )
    default_actor_id = str(actor_row["id"]) if actor_row else "00000000-0000-0000-0000-000000000001"
    default_resident_id = (
        str(resident_row["id"]) if resident_row else "00000000-0000-0000-0000-000000000002"
    )

    return {
        "system_name": "MIRA — Commit-Aware Voice Agent",
        "domain": "Synthetic Residential Maintenance",
        "database": "PostgreSQL 16",
        "experiment_mode": False,
        "default_timezone": prop_row["timezone"] if prop_row else "Asia/Karachi",
        "seeds": {
            "default_actor_id": default_actor_id,
            "default_resident_id": default_resident_id,
            "default_property_id": default_property_id,
        },
    }


async def list_calls(conn: asyncpg.Connection) -> list[dict[str, Any]]:
    """S11: List call sessions separating media status from business resolution."""
    rows = await conn.fetch(
        """
        SELECT cs.id, cs.status AS media_status, cs.livekit_room, cs.started_at, cs.ended_at,
               cs.created_at, w.id AS workflow_id, w.status AS workflow_status,
               w.current_revision,
               (SELECT COUNT(*) FROM repair_obligations ro WHERE ro.call_session_id = cs.id) AS repair_count,
               (SELECT COUNT(*) FROM handoffs h WHERE h.workflow_id = w.id) AS handoff_count
        FROM call_sessions cs
        LEFT JOIN workflows w ON w.call_session_id = cs.id
        ORDER BY cs.created_at DESC
        LIMIT 50;
        """
    )
    res = []
    for r in rows:
        # Determine business resolution
        wf_status = r["workflow_status"] or "UNKNOWN"
        if r["handoff_count"] > 0:
            resolution = "ESCALATED_HANDOFF"
        elif r["repair_count"] > 0:
            resolution = "REPAIR_REQUIRED"
        elif wf_status == "COMPLETED":
            resolution = "VERIFIED_COMPLETED"
        else:
            resolution = "IN_PROGRESS"

        res.append(
            {
                "call_id": str(r["id"]),
                "workflow_id": str(r["workflow_id"]) if r["workflow_id"] else None,
                "media_status": r["media_status"],
                "business_resolution": resolution,
                "current_revision": r["current_revision"] or 0,
                "livekit_room": r["livekit_room"],
                "started_at": r["started_at"].isoformat() if r["started_at"] else None,
                "ended_at": r["ended_at"].isoformat() if r["ended_at"] else None,
                "created_at": r["created_at"].isoformat(),
            }
        )
    return res


async def get_call_summary(conn: asyncpg.Connection, call_id: UUID) -> dict[str, Any]:
    """S03: Render explicit 5 outcome variants separating superseded vs current verified state."""
    cs = await conn.fetchrow("SELECT * FROM call_sessions WHERE id = $1;", call_id)
    if not cs:
        raise ProblemDetailError(
            status=404,
            type_="https://mira.agent/problems/not-found",
            title="Call Session Not Found",
            detail=f"Call session {call_id} does not exist",
            instance=f"/v1/calls/{call_id}",
            trace_id="trace-view",
        )

    wf = await conn.fetchrow("SELECT * FROM workflows WHERE call_session_id = $1;", call_id)
    if not wf:
        return {
            "call_id": str(call_id),
            "outcome_variant": "UNRESOLVED_RECOVERING",
            "headline": "Session in Progress",
            "current_state": None,
            "superseded_history": [],
        }

    wf_id: UUID = wf["id"]
    curr_rev: int = wf["current_revision"]

    # Check for active repair obligations
    pending_repair = await conn.fetchrow(
        "SELECT * FROM repair_obligations WHERE workflow_id = $1 AND status IN ('PENDING', 'IN_PROGRESS');",
        wf_id,
    )
    # Check for handoffs
    handoff = await conn.fetchrow(
        "SELECT * FROM handoffs WHERE workflow_id = $1 ORDER BY created_at DESC LIMIT 1;",
        wf_id,
    )
    # Check current verified receipt
    receipt = await conn.fetchrow(
        """
        SELECT * FROM verification_receipts
        WHERE workflow_id = $1 AND intent_revision = $2 AND result = 'SATISFIED' AND invalidated_at IS NULL
        ORDER BY created_at DESC LIMIT 1;
        """,
        wf_id,
        curr_rev,
    )

    # Outcome variant classification
    if handoff:
        variant = "HANDOFF_CREATED"
        headline = "Follow-up Created with Property Manager"
    elif pending_repair:
        variant = "REPAIR_PENDING"
        headline = "Correction Acknowledged — Playback Repair Queued"
    elif receipt:
        variant = "RESOLVED_VERIFIED"
        headline = "Appointment Verified and Confirmed"
    elif wf["status"] == "CANCELLED":
        variant = "RESOLVED_REFUSED"
        headline = "Request Cancelled by Resident"
    else:
        variant = "UNRESOLVED_RECOVERING"
        headline = "Operation Still In Flight — Continuing Reconciliation"

    # Fetch revisions history
    rev_rows = await conn.fetch(
        "SELECT * FROM intent_revisions WHERE workflow_id = $1 ORDER BY revision_no ASC;",
        wf_id,
    )
    superseded_history = []
    current_state = None

    for r in rev_rows:
        params = json.loads(r["parameters"]) if r["parameters"] else {}
        item = {
            "revision_no": r["revision_no"],
            "intent_type": r["intent_type"],
            "change_category": r["change_category"],
            "parameters": params,
            "created_at": r["created_at"].isoformat(),
        }
        if r["revision_no"] < curr_rev:
            superseded_history.append(item)
        else:
            current_state = item

    return {
        "call_id": str(call_id),
        "workflow_id": str(wf_id),
        "outcome_variant": variant,
        "headline": headline,
        "current_revision": curr_rev,
        "current_state": current_state,
        "superseded_history": superseded_history,
        "verification": {
            "receipt_id": str(receipt["id"]) if receipt else None,
            "result": receipt["result"] if receipt else "UNKNOWN",
            "evidence_source": receipt["evidence_source"] if receipt else None,
            "observed_resource_version": receipt["observed_resource_version"] if receipt else None,
        }
        if receipt
        else None,
        "handoff": {
            "handoff_id": str(handoff["id"]),
            "reason": handoff["reason"],
            "priority": handoff["priority"],
        }
        if handoff
        else None,
    }


async def get_workflow_events(conn: asyncpg.Connection, workflow_id: UUID) -> list[dict[str, Any]]:
    """S12: Multi-track synchronized event stream for workflow trace."""
    rows = await conn.fetch(
        """
        SELECT id, workflow_sequence, event_type, intent_revision, operation_id,
               payload, created_at
        FROM workflow_events
        WHERE workflow_id = $1
        ORDER BY workflow_sequence ASC;
        """,
        workflow_id,
    )
    return [
        {
            "id": str(r["id"]),
            "sequence": r["workflow_sequence"],
            "event_type": r["event_type"],
            "intent_revision": r["intent_revision"],
            "operation_id": str(r["operation_id"]) if r["operation_id"] else None,
            "payload": json.loads(r["payload"])
            if isinstance(r["payload"], str)
            else (r["payload"] or {}),
            "created_at": r["created_at"].isoformat(),
        }
        for r in rows
    ]


async def get_operation_attempts(
    conn: asyncpg.Connection, operation_id: UUID
) -> list[dict[str, Any]]:
    """S12: Detailed HTTP attempts for an operation."""
    rows = await conn.fetch(
        "SELECT * FROM operation_attempts WHERE operation_id = $1 ORDER BY attempt_no ASC;",
        operation_id,
    )
    return [
        {
            "attempt_no": r["attempt_no"],
            "endpoint_url": r["endpoint_url"],
            "http_status": r["http_status"],
            "latency_ms": r["latency_ms"],
            "request_payload": json.loads(r["request_payload"]) if r["request_payload"] else {},
            "response_payload": json.loads(r["response_payload"]) if r["response_payload"] else {},
            "created_at": r["created_at"].isoformat(),
        }
        for r in rows
    ]


async def get_operation_receipt(
    conn: asyncpg.Connection, operation_id: UUID
) -> dict[str, Any] | None:
    """S07/S12: Verification receipt and evidence items for an operation."""
    rec = await conn.fetchrow(
        "SELECT * FROM verification_receipts WHERE operation_id = $1 ORDER BY created_at DESC LIMIT 1;",
        operation_id,
    )
    if not rec:
        return None

    items = await conn.fetch(
        "SELECT * FROM evidence_items WHERE receipt_id = $1 ORDER BY created_at ASC;",
        rec["id"],
    )
    return {
        "id": str(rec["id"]),
        "result": rec["result"],
        "intent_revision": rec["intent_revision"],
        "observed_resource_version": rec["observed_resource_version"],
        "evidence_source": rec["evidence_source"],
        "valid_from": rec["valid_from"].isoformat(),
        "valid_until": rec["valid_until"].isoformat(),
        "invalidated_at": rec["invalidated_at"].isoformat() if rec["invalidated_at"] else None,
        "evidence_items": [
            {
                "id": str(it["id"]),
                "predicate_key": it["predicate_key"],
                "query_hash": it["query_hash"],
                "source_version": it["source_version"],
            }
            for it in items
        ],
    }


async def list_residents(conn: asyncpg.Connection) -> list[dict[str, Any]]:
    """S08: Synthetic resident directory (strictly zero medical/allergy fields)."""
    rows = await conn.fetch(
        "SELECT id, first_name, last_name, phone, email, unit_number, communication_preference, created_at FROM residents ORDER BY last_name ASC;"
    )
    return [
        {
            "id": str(r["id"]),
            "name": f"{r['first_name']} {r['last_name']}",
            "phone": r["phone"],
            "email": r["email"],
            "unit_number": r["unit_number"],
            "communication_preference": r["communication_preference"],
            "created_at": r["created_at"].isoformat(),
        }
        for r in rows
    ]


async def get_resident_detail(conn: asyncpg.Connection, resident_id: UUID) -> dict[str, Any]:
    """S09: Synthetic resident profile with access instructions, tickets, appointments, preferences."""
    r = await conn.fetchrow("SELECT * FROM residents WHERE id = $1;", resident_id)
    if not r:
        raise ProblemDetailError(
            status=404,
            type_="https://mira.agent/problems/not-found",
            title="Resident Not Found",
            detail=f"Resident {resident_id} not found",
            instance=f"/v1/residents/{resident_id}",
            trace_id="trace-view",
        )

    tickets = await conn.fetch(
        "SELECT * FROM maintenance_tickets WHERE resident_id = $1 ORDER BY created_at DESC;",
        resident_id,
    )
    appts = await conn.fetch(
        "SELECT * FROM appointments WHERE resident_id = $1 ORDER BY slot_start DESC;", resident_id
    )
    notes = await conn.fetch(
        "SELECT * FROM resident_notes WHERE resident_id = $1 ORDER BY created_at DESC;", resident_id
    )

    return {
        "id": str(r["id"]),
        "name": f"{r['first_name']} {r['last_name']}",
        "phone": r["phone"],
        "email": r["email"],
        "unit_number": r["unit_number"],
        "access_instructions": r["access_instructions"],
        "communication_preference": r["communication_preference"],
        "tickets": [
            {
                "id": str(t["id"]),
                "category": t["category"],
                "priority": t["priority"],
                "title": t["title"],
                "status": t["status"],
            }
            for t in tickets
        ],
        "appointments": [
            {
                "id": str(a["id"]),
                "slot_start": a["slot_start"].isoformat(),
                "slot_end": a["slot_end"].isoformat(),
                "status": a["status"],
                "iana_timezone": a["iana_timezone"],
                "lock_version": a["lock_version"],
            }
            for a in appts
        ],
        "notes": [
            {
                "id": str(n["id"]),
                "category": n["category"],
                "provenance": n["provenance"],
                "content": n["content"],
                "created_at": n["created_at"].isoformat(),
            }
            for n in notes
        ],
    }


async def list_appointments(
    conn: asyncpg.Connection, status: str | None = None
) -> list[dict[str, Any]]:
    """S06: Appointment list with filtering and lock_version."""
    if status:
        rows = await conn.fetch(
            "SELECT a.*, r.first_name, r.last_name, r.unit_number FROM appointments a JOIN residents r ON r.id = a.resident_id WHERE a.status = $1 ORDER BY a.slot_start ASC;",
            status,
        )
    else:
        rows = await conn.fetch(
            "SELECT a.*, r.first_name, r.last_name, r.unit_number FROM appointments a JOIN residents r ON r.id = a.resident_id ORDER BY a.slot_start ASC;"
        )

    return [
        {
            "id": str(r["id"]),
            "resident_id": str(r["resident_id"]),
            "resident_name": f"{r['first_name']} {r['last_name']}",
            "unit_number": r["unit_number"],
            "slot_start": r["slot_start"].isoformat(),
            "slot_end": r["slot_end"].isoformat(),
            "iana_timezone": r["iana_timezone"],
            "status": r["status"],
            "lock_version": r["lock_version"],
            "created_at": r["created_at"].isoformat(),
        }
        for r in rows
    ]


async def get_appointment_detail(conn: asyncpg.Connection, appointment_id: UUID) -> dict[str, Any]:
    """S07: Authoritative appointment state, lock_version, effect_ledger, and audit trail."""
    a = await conn.fetchrow(
        "SELECT a.*, r.first_name, r.last_name, r.unit_number FROM appointments a JOIN residents r ON r.id = a.resident_id WHERE a.id = $1;",
        appointment_id,
    )
    if not a:
        raise ProblemDetailError(
            status=404,
            type_="https://mira.agent/problems/not-found",
            title="Appointment Not Found",
            detail=f"Appointment {appointment_id} not found",
            instance=f"/v1/appointments/{appointment_id}",
            trace_id="trace-view",
        )

    ledger = await conn.fetch(
        "SELECT * FROM effect_ledger WHERE target_id = $1 ORDER BY created_at ASC;",
        str(appointment_id),
    )

    return {
        "id": str(a["id"]),
        "ticket_id": str(a["ticket_id"]),
        "resident_id": str(a["resident_id"]),
        "resident_name": f"{a['first_name']} {a['last_name']}",
        "unit_number": a["unit_number"],
        "contractor_id": str(a["contractor_id"]),
        "slot_start": a["slot_start"].isoformat(),
        "slot_end": a["slot_end"].isoformat(),
        "iana_timezone": a["iana_timezone"],
        "status": a["status"],
        "lock_version": a["lock_version"],
        "effect_ledger": [
            {
                "id": str(entry["id"]),
                "operation_id": str(entry["operation_id"]) if entry["operation_id"] else None,
                "effect_action": entry["effect_action"],
                "target_type": entry["target_type"],
                "created_at": entry["created_at"].isoformat(),
            }
            for entry in ledger
        ],
    }


async def reschedule_appointment_optimistic(
    conn: asyncpg.Connection,
    appointment_id: UUID,
    expected_resource_version: int,
    new_slot_start: datetime,
    new_slot_end: datetime,
) -> dict[str, Any]:
    """S05/S07: Optimistic reschedule with RFC 9457 409 Conflict rejection on stale version."""
    if not conn.is_in_transaction():
        raise RuntimeError("reschedule_appointment_optimistic requires active transaction")

    row = await conn.fetchrow(
        "SELECT lock_version FROM appointments WHERE id = $1 FOR UPDATE;",
        appointment_id,
    )
    if not row:
        raise ProblemDetailError(
            status=404,
            type_="https://mira.agent/problems/not-found",
            title="Appointment Not Found",
            detail=f"Appointment {appointment_id} not found",
            instance=f"/v1/appointments/{appointment_id}",
            trace_id="trace-reschedule",
        )

    current_ver: int = row["lock_version"]
    if current_ver != expected_resource_version:
        raise StaleResourceVersionConflict(
            instance=f"/v1/appointments/{appointment_id}",
            trace_id="trace-reschedule",
            expected_version=expected_resource_version,
            current_version=current_ver,
        )

    try:
        updated = await conn.fetchrow(
            """
            UPDATE appointments
            SET slot_start = $1, slot_end = $2, lock_version = lock_version + 1, updated_at = clock_timestamp()
            WHERE id = $3
            RETURNING id, slot_start, slot_end, status, lock_version;
            """,
            new_slot_start,
            new_slot_end,
            appointment_id,
        )
    except asyncpg.exceptions.ExclusionViolationError as exc:
        raise ProblemDetailError(
            status=409,
            type_="https://mira.agent/problems/schedule-conflict",
            title="Contractor Schedule Conflict",
            detail=f"Slot range [{new_slot_start.isoformat()} to {new_slot_end.isoformat()}] conflicts with an existing contractor booking.",
            instance=f"/v1/appointments/{appointment_id}",
            trace_id="trace-reschedule",
        ) from exc

    return {
        "id": str(updated["id"]),
        "slot_start": updated["slot_start"].isoformat(),
        "slot_end": updated["slot_end"].isoformat(),
        "status": updated["status"],
        "lock_version": updated["lock_version"],
    }


async def cancel_appointment_optimistic(
    conn: asyncpg.Connection,
    appointment_id: UUID,
    expected_resource_version: int,
) -> dict[str, Any]:
    """S07: Optimistic cancellation with RFC 9457 409 Conflict rejection on stale version."""
    if not conn.is_in_transaction():
        raise RuntimeError("cancel_appointment_optimistic requires active transaction")

    row = await conn.fetchrow(
        "SELECT lock_version FROM appointments WHERE id = $1 FOR UPDATE;",
        appointment_id,
    )
    if not row:
        raise ProblemDetailError(
            status=404,
            type_="https://mira.agent/problems/not-found",
            title="Appointment Not Found",
            detail=f"Appointment {appointment_id} not found",
            instance=f"/v1/appointments/{appointment_id}",
            trace_id="trace-reschedule",
        )

    current_ver: int = row["lock_version"]
    if current_ver != expected_resource_version:
        raise StaleResourceVersionConflict(
            instance=f"/v1/appointments/{appointment_id}",
            trace_id="trace-reschedule",
            expected_version=expected_resource_version,
            current_version=current_ver,
        )

    updated = await conn.fetchrow(
        """
        UPDATE appointments
        SET status = 'CANCELLED', lock_version = lock_version + 1, updated_at = clock_timestamp()
        WHERE id = $1
        RETURNING id, status, lock_version;
        """,
        appointment_id,
    )
    return {
        "id": str(updated["id"]),
        "status": updated["status"],
        "lock_version": updated["lock_version"],
    }


async def list_maintenance_tickets(conn: asyncpg.Connection) -> list[dict[str, Any]]:
    """Maintenance tickets overview."""
    rows = await conn.fetch("SELECT * FROM maintenance_tickets ORDER BY created_at DESC;")
    return [
        {
            "id": str(r["id"]),
            "resident_id": str(r["resident_id"]),
            "category": r["category"],
            "priority": r["priority"],
            "title": r["title"],
            "description": r["description"],
            "status": r["status"],
            "lock_version": r["lock_version"],
            "created_at": r["created_at"].isoformat(),
        }
        for r in rows
    ]


async def list_notes(
    conn: asyncpg.Connection, resident_id: UUID | None = None
) -> list[dict[str, Any]]:
    """S10: Scoped notes and preferences with provenance tracking."""
    if resident_id:
        rows = await conn.fetch(
            "SELECT * FROM resident_notes WHERE resident_id = $1 ORDER BY created_at DESC;",
            resident_id,
        )
    else:
        rows = await conn.fetch("SELECT * FROM resident_notes ORDER BY created_at DESC;")

    return [
        {
            "id": str(r["id"]),
            "resident_id": str(r["resident_id"]),
            "category": r["category"],
            "provenance": r["provenance"],
            "content": r["content"],
            "utterance_span": r["utterance_span"],
            "superseded_at": r["superseded_at"].isoformat() if r["superseded_at"] else None,
            "created_at": r["created_at"].isoformat(),
        }
        for r in rows
    ]


async def create_note(
    conn: asyncpg.Connection,
    resident_id: UUID,
    category: str,
    provenance: str,
    content: str,
    utterance_span: str | None = None,
) -> dict[str, Any]:
    """S10: Add scoped note or preference."""
    row = await conn.fetchrow(
        """
        INSERT INTO resident_notes (
            id, resident_id, category, provenance, content, utterance_span
        ) VALUES (
            gen_random_uuid(), $1, $2, $3, $4, $5
        ) RETURNING id, resident_id, category, provenance, content, utterance_span, created_at;
        """,
        resident_id,
        category,
        provenance,
        content,
        utterance_span,
    )
    return {
        "id": str(row["id"]),
        "resident_id": str(row["resident_id"]),
        "category": row["category"],
        "provenance": row["provenance"],
        "content": row["content"],
        "utterance_span": row["utterance_span"],
        "created_at": row["created_at"].isoformat(),
    }


async def acknowledge_handoff(conn: asyncpg.Connection, handoff_id: UUID) -> dict[str, Any]:
    """S13: Acknowledge unresolved handoff escalation."""
    row = await conn.fetchrow(
        """
        UPDATE handoffs
        SET status = 'ACKNOWLEDGED', updated_at = clock_timestamp()
        WHERE id = $1
        RETURNING id, workflow_id, status, priority;
        """,
        handoff_id,
    )
    if not row:
        raise ProblemDetailError(
            status=404,
            type_="https://mira.agent/problems/not-found",
            title="Handoff Not Found",
            detail=f"Handoff {handoff_id} not found",
            instance=f"/v1/handoffs/{handoff_id}",
            trace_id="trace-handoff",
        )
    return {"id": str(row["id"]), "status": row["status"]}


async def resolve_handoff(
    conn: asyncpg.Connection, handoff_id: UUID, notes: str | None = None
) -> dict[str, Any]:
    """S13: Mark handoff resolved with audit notes."""
    row = await conn.fetchrow(
        """
        UPDATE handoffs
        SET status = 'RESOLVED', updated_at = clock_timestamp()
        WHERE id = $1
        RETURNING id, workflow_id, status;
        """,
        handoff_id,
    )
    if not row:
        raise ProblemDetailError(
            status=404,
            type_="https://mira.agent/problems/not-found",
            title="Handoff Not Found",
            detail=f"Handoff {handoff_id} not found",
            instance=f"/v1/handoffs/{handoff_id}",
            trace_id="trace-handoff",
        )
    return {"id": str(row["id"]), "status": row["status"]}


async def list_evaluation_runs(conn: asyncpg.Connection) -> list[dict[str, Any]]:
    """S14: Evaluation runs with system arms and denominators."""
    rows = await conn.fetch("SELECT * FROM evaluation_runs ORDER BY created_at DESC;")
    results = []
    for r in rows:
        config_hash = r.get("config_hash", "frozen-v1")
        seed = 42
        if "seed" in r:
            seed = r["seed"]
        else:
            case_row = await conn.fetchrow(
                "SELECT seed FROM scenario_cases WHERE evaluation_run_id = $1 LIMIT 1;",
                r["id"],
            )
            if case_row and case_row["seed"]:
                seed = int(case_row["seed"])

        results.append(
            {
                "id": str(r["id"]),
                "system_arm": r["system_arm"],
                "seed": seed,
                "status": r["status"],
                "git_commit": _resolve_git_commit(),
                "manifest_hash": config_hash,
                "created_at": r["created_at"].isoformat() if r["created_at"] else "",
            }
        )
    return results


async def create_evaluation_run(
    conn: asyncpg.Connection,
    system_arm: str,
    seed: int = 42,
    manifest_hash: str = "hash-frozen-v1",
) -> dict[str, Any]:
    """S16: Launch evaluation run with specified arm."""
    run_name = f"Evaluation Run {system_arm} (seed {seed})"
    row = await conn.fetchrow(
        """
        INSERT INTO evaluation_runs (
            id, name, system_arm, config_hash, status, started_at
        ) VALUES (
            gen_random_uuid(), $1, $2, $3, 'RUNNING', clock_timestamp()
        ) RETURNING id, name, system_arm, config_hash, status, created_at;
        """,
        run_name,
        system_arm,
        manifest_hash,
    )
    if not row:
        raise ProblemDetailError(
            status=500,
            type_="https://mira.agent/problems/database-error",
            title="Database Error",
            detail="Failed to create evaluation run",
            instance="/v1/evaluation/runs",
            trace_id="trace-eval-create",
        )
    await conn.execute(
        """
        INSERT INTO scenario_cases (
            id, evaluation_run_id, scenario_name, seed, target_intent
        ) VALUES (
            gen_random_uuid(), $1, $2, $3, '{}'::jsonb
        );
        """,
        row["id"],
        f"Case-{seed}",
        seed,
    )
    return {
        "id": str(row["id"]),
        "system_arm": row["system_arm"],
        "seed": seed,
        "manifest_hash": row["config_hash"],
        "status": row["status"],
        "git_commit": _resolve_git_commit(),
        "created_at": row["created_at"].isoformat(),
    }


async def get_evaluation_run_detail(conn: asyncpg.Connection, run_id: UUID) -> dict[str, Any]:
    """S15: Evaluation run details with frozen manifest hashes and breakdown."""
    r = await conn.fetchrow("SELECT * FROM evaluation_runs WHERE id = $1;", run_id)
    if not r:
        raise ProblemDetailError(
            status=404,
            type_="https://mira.agent/problems/not-found",
            title="Evaluation Run Not Found",
            detail=f"Run {run_id} not found",
            instance=f"/v1/evaluation/runs/{run_id}",
            trace_id="trace-eval",
        )

    metrics_rows = await conn.fetch("SELECT * FROM metrics WHERE evaluation_run_id = $1;", run_id)
    case_row = await conn.fetchrow(
        "SELECT seed FROM scenario_cases WHERE evaluation_run_id = $1 LIMIT 1;",
        run_id,
    )
    seed = int(case_row["seed"]) if (case_row and case_row["seed"]) else 42
    config_hash = r.get("config_hash", "frozen-v1")

    return {
        "id": str(r["id"]),
        "system_arm": r["system_arm"],
        "seed": seed,
        "status": r["status"],
        "git_commit": _resolve_git_commit(),
        "manifest_hash": config_hash,
        "created_at": r["created_at"].isoformat() if r["created_at"] else "",
        "metrics": [
            {
                "metric_name": m["metric_name"],
                "value": float(m["metric_value"]),
            }
            for m in metrics_rows
        ],
    }
