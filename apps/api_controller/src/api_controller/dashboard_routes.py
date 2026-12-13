"""Live dashboard projections and clinic receptionist slot commands."""

import json
import os
import time
from collections import defaultdict
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote
from zoneinfo import ZoneInfo

import asyncpg
import httpx
from fastapi import APIRouter, Depends, HTTPException

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://mira_user:mira_password@localhost:15432/mira_db",
).replace("+asyncpg", "")
PROVIDER_SIMULATOR_URL = os.getenv(
    "PROVIDER_SIMULATOR_URL", "http://localhost:8010"
).rstrip("/")

router = APIRouter(prefix="/v1/dashboard", tags=["dashboard"])
CLINIC_TIMEZONE = ZoneInfo("Asia/Karachi")

CALL_ROWS_SQL = """
SELECT
    cs.id AS call_id,
    cs.status AS call_status,
    cs.conversation_phase,
    cs.started_at,
    cs.ended_at,
    r.first_name,
    r.last_name,
    r.phone,
    w.id AS workflow_id,
    w.current_revision,
    rev.revision_no,
    rev.intent_type,
    rev.change_category,
    rev.parameters AS revision_parameters,
    rev.created_at AS revision_created_at,
    op.id AS operation_id,
    op.target_appointment_id,
    op.intent_revision AS operation_revision,
    op.processing_phase,
    op.effect_knowledge,
    op.applicability,
    op.created_at AS operation_created_at,
    op.updated_at AS operation_updated_at,
    appt.provider_booking_id,
    vr.id AS receipt_id,
    vr.intent_revision AS receipt_revision,
    vr.result AS receipt_result,
    vr.observed_resource_version,
    vr.evidence_source,
    vr.valid_from AS receipt_valid_from,
    vr.valid_until AS receipt_valid_until,
    vr.invalidated_at AS receipt_invalidated_at,
    vr.created_at AS receipt_created_at,
    cp.state AS permit_state,
    cp.intent_revision AS permit_revision
FROM call_sessions cs
JOIN residents r ON r.id = cs.resident_id
LEFT JOIN LATERAL (
    SELECT id, current_revision
    FROM workflows
    WHERE call_session_id = cs.id
    ORDER BY created_at DESC
    LIMIT 1
) w ON true
LEFT JOIN LATERAL (
    SELECT revision_no, intent_type, change_category, parameters, created_at
    FROM intent_revisions
    WHERE workflow_id = w.id AND revision_no = w.current_revision
    LIMIT 1
) rev ON true
LEFT JOIN LATERAL (
    SELECT id, intent_revision, target_appointment_id, processing_phase, effect_knowledge, applicability,
           created_at, updated_at
    FROM operations
    WHERE workflow_id = w.id
    ORDER BY intent_revision DESC, created_at DESC
    LIMIT 1
) op ON true
LEFT JOIN appointments appt ON appt.id = op.target_appointment_id
LEFT JOIN LATERAL (
    SELECT id, intent_revision, result, observed_resource_version, evidence_source,
           valid_from, valid_until, invalidated_at, created_at
    FROM verification_receipts
    WHERE operation_id = op.id
    ORDER BY created_at DESC
    LIMIT 1
) vr ON true
LEFT JOIN LATERAL (
    SELECT state, intent_revision
    FROM claim_permits
    WHERE receipt_id = vr.id
    ORDER BY created_at DESC
    LIMIT 1
) cp ON true
ORDER BY cs.started_at DESC;
"""

UTTERANCES_SQL = """
SELECT id, call_session_id, speaker, transcript, created_at
FROM utterances
WHERE call_session_id = ANY($1::uuid[])
  AND is_final = true
ORDER BY call_session_id, created_at, id;
"""

EVIDENCE_SQL = """
SELECT receipt_id, predicate_type, query_hash, source_version, observed_state
FROM evidence_items
WHERE receipt_id = ANY($1::uuid[])
ORDER BY receipt_id, created_at, id;
"""

VERIFIED_BOOKING_IDS_SQL = """
SELECT DISTINCT a.provider_booking_id
FROM claim_permits cp
JOIN verification_receipts vr ON vr.id = cp.receipt_id
JOIN workflows w ON w.id = vr.workflow_id
JOIN operations o ON o.id = vr.operation_id
JOIN appointments a ON a.id = o.target_appointment_id
WHERE cp.state = 'CONSUMED'
  AND cp.intent_revision = w.current_revision
  AND cp.intent_revision = vr.intent_revision
  AND o.intent_revision = w.current_revision
  AND vr.intent_revision = w.current_revision
  AND vr.result = 'SATISFIED'
  AND vr.invalidated_at IS NULL
  AND vr.valid_from <= clock_timestamp()
  AND vr.valid_until > clock_timestamp()
  AND o.applicability IN ('CURRENT', 'REUSABLE')
  AND EXISTS (
      SELECT 1 FROM evidence_items ei WHERE ei.receipt_id = vr.id
  );
"""


async def get_dashboard_db_conn() -> AsyncGenerator[asyncpg.Connection, None]:
    conn = await asyncpg.connect(DATABASE_URL)
    try:
        yield conn
    finally:
        await conn.close()


def _json_object(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        parsed = json.loads(value)
        if isinstance(parsed, dict):
            return parsed
    return {}


def _has_urdu(value: str) -> bool:
    return any("\u0600" <= character <= "\u06ff" for character in value)


def _language_for_text(text: str) -> str:
    return "ur" if _has_urdu(text) else "en"


def _call_language(utterances: list[asyncpg.Record]) -> str:
    language_set = {_language_for_text(item["transcript"]) for item in utterances}
    if len(language_set) > 1:
        return "Bilingual"
    if language_set == {"ur"}:
        return "Urdu"
    if language_set == {"en"}:
        return "English"
    return "Unknown"


def _time_label(value: datetime) -> str:
    return value.astimezone(CLINIC_TIMEZONE).strftime("%I:%M %p").lstrip("0")


def _row_preview(value: Any) -> dict[str, str | int | float | None]:
    parsed = _json_object(value)
    preview: dict[str, str | int | float | None] = {}
    for key, item in parsed.items():
        if isinstance(item, bool):
            preview[key] = int(item)
        elif isinstance(item, (str, int, float)) or item is None:
            preview[key] = item
        else:
            preview[key] = json.dumps(item, ensure_ascii=False, sort_keys=True)
    return preview


def _trace_steps(
    row: asyncpg.Record,
    *,
    outcome: str | None,
    utterances: list[asyncpg.Record],
) -> list[dict[str, Any]]:
    now = datetime.now(UTC)
    call_started: datetime = row["started_at"]
    revision_time = row["revision_created_at"] or call_started
    first_utterance_time = utterances[0]["created_at"] if utterances else call_started
    operation_time = row["operation_created_at"] or first_utterance_time
    receipt_time = row["receipt_created_at"] or operation_time
    completion_time = row["ended_at"]
    if completion_time is None:
        completion_time = (
            now
            if row["call_status"] == "ACTIVE"
            else utterances[-1]["created_at"]
            if utterances
            else call_started
        )
    if row["effect_knowledge"] == "UNKNOWN":
        recovery_time = row["operation_updated_at"] or now
        recovery_status = "pending"
    elif outcome == "recovered":
        recovery_time = receipt_time
        recovery_status = "recovered"
    else:
        recovery_time = receipt_time
        recovery_status = "skipped"

    definitions = [
        ("Plan", revision_time, "verified" if row["revision_no"] else "skipped",
         "Committed appointment intent revision."),
        ("Observe", first_utterance_time, "verified" if utterances else "pending",
         "Read the persisted caller and receptionist utterances."),
        ("Execute", operation_time, "verified" if row["operation_id"] else "skipped",
         "Tracked the durable appointment operation."),
        ("Verify", receipt_time, "verified" if outcome in {"verified", "recovered"} else
         "failed" if outcome == "failed" else "pending",
         "Evaluated the revision-bound verification receipt."),
        ("Recover", recovery_time, recovery_status,
         "Recovery was recorded by the current revision." if outcome == "recovered" else
         "No recovery transition is recorded."),
        ("Complete", completion_time, "verified" if outcome in {"verified", "recovered"} else
         "failed" if outcome == "failed" else "pending",
         "The final state is backed by persisted evidence." if outcome else
         "No decisive verified outcome is available."),
    ]

    steps: list[dict[str, Any]] = []
    previous_time = call_started
    for stage, timestamp, status, summary in definitions:
        elapsed_ms = max(0, int((timestamp - previous_time).total_seconds() * 1000))
        steps.append(
            {
                "stage": stage,
                "status": status,
                "durationMs": elapsed_ms,
                "timestamp": timestamp.isoformat(),
                "summary": summary,
                "clinicNote": summary,
                "payload": json.dumps(
                    {
                        "operation_id": str(row["operation_id"]) if row["operation_id"] else None,
                        "receipt_id": str(row["receipt_id"]) if row["receipt_id"] else None,
                        "intent_revision": row["revision_no"],
                        "effect_knowledge": row["effect_knowledge"],
                    },
                    ensure_ascii=False,
                ),
            }
        )
        previous_time = timestamp
    return steps


def _transcript(
    started_at: datetime,
    utterances: list[asyncpg.Record],
    outcome: str | None,
) -> list[dict[str, Any]]:
    turns: list[dict[str, Any]] = []
    for utterance in utterances:
        if utterance["speaker"] == "SYSTEM":
            continue
        timestamp_sec = max(
            0.0,
            (utterance["created_at"] - started_at).total_seconds(),
        )
        seconds = int(timestamp_sec)
        turns.append(
            {
                "id": str(utterance["id"]),
                "speaker": "caller" if utterance["speaker"] == "CALLER" else "mira",
                "language": _language_for_text(utterance["transcript"]),
                "text": utterance["transcript"],
                "timestampSec": timestamp_sec,
                "timeLabel": f"{seconds // 60:02d}:{seconds % 60:02d}",
                "stageTag": "Observe" if utterance["speaker"] == "CALLER" else "Execute",
                "verificationNote": (
                    "Outcome speech was backed by persisted verification and a consumed claim permit."
                    if outcome in {"verified", "recovered"}
                    and utterance["speaker"] == "ASSISTANT"
                    else None
                ),
            }
        )
    return turns


def _intent_details(row: asyncpg.Record) -> tuple[dict[str, Any], str, str]:
    parameters = _json_object(row["revision_parameters"])
    intent = str(
        parameters.get("clinic_intent")
        or parameters.get("intent")
        or row["intent_type"]
        or (
            "Intent not captured"
            if row["revision_no"] is None
            else "Clinic appointment"
        )
    )
    doctor = str(parameters.get("clinic_doctor") or "Clinic receptionist")
    return parameters, intent, doctor


def _call_outcome(row: asyncpg.Record, evidence_count: int, now: datetime) -> str | None:
    if (
        row["receipt_id"] is None
        or evidence_count == 0
        or row["receipt_invalidated_at"] is not None
        or row["receipt_valid_from"] > now
        or row["receipt_valid_until"] <= now
        or row["receipt_revision"] != row["current_revision"]
        or row["operation_revision"] != row["current_revision"]
        or row["applicability"] not in {"CURRENT", "REUSABLE"}
    ):
        return None
    if row["receipt_result"] == "VIOLATED":
        if (
            row["permit_state"] == "CONSUMED"
            and row["permit_revision"] == row["current_revision"]
        ):
            return "failed"
        return None
    if (
        row["receipt_result"] != "SATISFIED"
        or row["permit_state"] != "CONSUMED"
        or row["permit_revision"] != row["current_revision"]
    ):
        return None
    if row["revision_no"] and row["revision_no"] > 1:
        return "recovered"
    return "verified"


def _postcondition(
    row: asyncpg.Record,
    evidence_rows: list[asyncpg.Record],
    *,
    latency_ms: float,
    executed_at: datetime,
    outcome: str | None,
) -> dict[str, Any]:
    preview = _row_preview(evidence_rows[0]["observed_state"]) if evidence_rows else {}
    return {
        "queryId": str(row["receipt_id"]) if row["receipt_id"] else None,
        "database": "mira-primary-postgres",
        "sql": EVIDENCE_SQL.strip(),
        "executedAt": executed_at.isoformat(),
        "latencyMs": round(latency_ms, 2),
        "initialCheck": {
            "status": (
                "SATISFIED"
                if outcome in {"verified", "recovered"}
                else "VIOLATED"
                if outcome == "failed"
                else "UNKNOWN"
            ),
            "passed": (
                True
                if outcome in {"verified", "recovered"}
                else False
                if outcome == "failed"
                else None
            ),
            "rowsMatched": len(evidence_rows),
            "reason": (
                "The current revision has applicable persisted verification evidence."
                if outcome in {"verified", "recovered"}
                else "The current revision has an applicable violated verification receipt."
                if outcome == "failed"
                else "No current applicable verification receipt authorizes a definitive outcome."
            ),
            "rowPreview": preview,
        },
    }


def _call_record(
    row: asyncpg.Record,
    utterances: list[asyncpg.Record],
    evidence_rows: list[asyncpg.Record],
    *,
    evidence_latency_ms: float,
    evidence_executed_at: datetime,
    now: datetime,
) -> dict[str, Any]:
    outcome = _call_outcome(row, len(evidence_rows), now)

    parameters, intent, doctor = _intent_details(row)
    caller_name = f"{row['first_name']} {row['last_name']}".strip()
    started_at: datetime = row["started_at"]
    duration_sec = (
        max(
            0,
            int(((row["ended_at"] or now) - started_at).total_seconds()),
        )
        if row["ended_at"] is not None or row["call_status"] == "ACTIVE"
        else None
    )
    local_started = started_at.astimezone(CLINIC_TIMEZONE)
    language = _call_language(utterances)
    slot_assigned: str | None = None
    requested_start = parameters.get("slot_start") or parameters.get("new_slot_start")
    if isinstance(requested_start, str):
        try:
            slot_start = datetime.fromisoformat(requested_start)
            slot_assigned = f"{_time_label(slot_start)} ({doctor})"
        except ValueError:
            slot_assigned = None

    outcome_labels = {
        "verified": "Booking verified",
        "recovered": "Recovered & verified",
        "failed": "Verification failed",
        "pending": "Call in progress",
        "unknown": "Outcome unknown",
    }
    display_status = outcome or (
        "pending" if row["call_status"] == "ACTIVE" else "unknown"
    )
    if outcome:
        summary = (
            f"Receipt {row['receipt_result']} for revision {row['receipt_revision']}; "
            f"claim permit state: {row['permit_state'] or 'not consumed'}."
        )
    elif display_status == "pending":
        summary = "This call is active. No verified appointment outcome is available yet."
    else:
        summary = (
            "This call has no current applicable verification receipt. "
            "Its appointment outcome remains unknown."
        )
    return {
        "id": str(row["call_id"]),
        "source": "live",
        "callerName": caller_name or "Unknown caller",
        "callerNameIsUrdu": _has_urdu(caller_name),
        "phoneNumber": row["phone"] or "",
        "language": language,
        "intent": intent,
        "clinicDoctor": doctor,
        "finalState": (
            "Recover"
            if outcome == "recovered"
            else "Verify"
            if outcome in {"failed", "unknown"}
            else "Observe"
            if display_status == "pending"
            else "Complete"
        ),
        "verifiedStatus": display_status,
        "verifiedLabel": outcome_labels[display_status],
        "durationSec": duration_sec,
        "durationLabel": (
            f"{duration_sec // 60}:{duration_sec % 60:02d}"
            if duration_sec is not None
            else "Unavailable"
        ),
        "timeLabel": _time_label(local_started),
        "callDayLabel": local_started.strftime("%A"),
        "callDateLabel": local_started.strftime("%b %d, %Y"),
        "calendarDateIso": local_started.date().isoformat(),
        "sortTimestamp": int(started_at.timestamp()),
        "slotAssigned": slot_assigned,
        "outcomeSummary": summary,
        "steps": _trace_steps(row, outcome=outcome, utterances=utterances),
        "transcript": _transcript(started_at, utterances, outcome),
        "postCondition": _postcondition(
            row,
            evidence_rows,
            latency_ms=evidence_latency_ms,
            executed_at=evidence_executed_at,
            outcome=outcome,
        ),
    }


def _live_session(
    row: asyncpg.Record,
    utterances: list[asyncpg.Record],
) -> dict[str, Any]:
    last_utterance = utterances[-1]["transcript"] if utterances else ""
    started_at: datetime = row["started_at"]
    phase_map = {
        "LISTENING": "Observe",
        "INTERPRETING": "Plan",
        "CLARIFYING": "Plan",
        "SPEAKING_PROGRESS": "Execute",
        "SPEAKING_OUTCOME": "Verify",
        "YIELDING": "Recover",
        "CLOSED": "Complete",
    }
    _, intent, _ = _intent_details(row)
    language = _call_language(utterances)
    return {
        "id": str(row["call_id"]),
        "callerName": f"{row['first_name']} {row['last_name']}".strip() or "Unknown caller",
        "callerNameIsUrdu": _has_urdu(f"{row['first_name']} {row['last_name']}"),
        "phoneNumber": row["phone"] or "",
        "language": language,
        "intent": intent,
        "currentStage": phase_map.get(row["conversation_phase"], "Observe"),
        "elapsedSec": max(0, int((datetime.now(UTC) - started_at).total_seconds())),
        "audioLevels": [],
        "lastUtterance": last_utterance,
        "lastUtteranceIsUrdu": _has_urdu(last_utterance),
        "steps": _trace_steps(row, outcome=None, utterances=utterances),
    }


def _public_slot(
    value: dict[str, Any],
    verified_booking_ids: set[str] | None = None,
) -> dict[str, Any]:
    status = value["status"]
    provider_booking_id = value.get("providerBookingId")
    pending_status = value.get("pendingStatus")
    if (
        value.get("source") == "VOICE"
        and pending_status in {"verified", "recovered"}
    ):
        if (
            isinstance(provider_booking_id, str)
            and verified_booking_ids is not None
            and provider_booking_id in verified_booking_ids
        ):
            status = pending_status
        else:
            status = "unknown"
    return {
        "id": value["id"],
        "dateIso": value["dateIso"],
        "startHour": value["startHour"],
        "startTimeLabel": value["startTimeLabel"],
        "durationMin": value["durationMin"],
        "doctor": value["doctor"],
        "patientName": value["patientName"],
        "patientNameIsUrdu": value.get("patientNameIsUrdu", False),
        "intent": value["intent"],
        "status": status,
        **({"callId": value["callId"]} if value.get("callId") else {}),
    }


async def _simulator_request(
    method: str,
    path: str,
    *,
    payload: dict[str, Any] | None = None,
) -> Any:
    try:
        async with httpx.AsyncClient(
            base_url=PROVIDER_SIMULATOR_URL,
            timeout=httpx.Timeout(4.0),
        ) as client:
            response = await client.request(method, path, json=payload)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Provider simulator unavailable: {exc}",
        ) from exc
    if response.status_code >= 400:
        try:
            body = response.json()
        except ValueError:
            body = response.text
        raise HTTPException(status_code=response.status_code, detail=body)
    try:
        return response.json()
    except ValueError as exc:
        raise HTTPException(
            status_code=502,
            detail="Provider simulator returned invalid JSON",
        ) from exc


@router.get("/doctors")
async def dashboard_doctors() -> list[dict[str, str]]:
    payload = await _simulator_request("GET", "/dashboard/doctors")
    if not isinstance(payload, list):
        raise HTTPException(status_code=502, detail="Invalid clinic doctor response")
    return payload


@router.get("/slots")
async def dashboard_slots(
    conn: asyncpg.Connection = Depends(get_dashboard_db_conn),  # noqa: B008
) -> list[dict[str, Any]]:
    payload = await _simulator_request("GET", "/dashboard/slots")
    if not isinstance(payload, list) or not all(isinstance(slot, dict) for slot in payload):
        raise HTTPException(status_code=502, detail="Invalid clinic slot response")
    verified_booking_rows = await conn.fetch(VERIFIED_BOOKING_IDS_SQL)
    verified_booking_ids = {str(row["provider_booking_id"]) for row in verified_booking_rows}
    return [_public_slot(slot, verified_booking_ids) for slot in payload]


@router.get("/state")
async def dashboard_state(
    conn: asyncpg.Connection = Depends(get_dashboard_db_conn),  # noqa: B008
) -> dict[str, Any]:
    rows = await conn.fetch(CALL_ROWS_SQL)
    call_ids = [row["call_id"] for row in rows]
    utterances_by_call: dict[str, list[asyncpg.Record]] = defaultdict(list)
    evidence_by_receipt: dict[str, list[asyncpg.Record]] = defaultdict(list)
    if call_ids:
        utterances = await conn.fetch(UTTERANCES_SQL, call_ids)
        for utterance in utterances:
            utterances_by_call[str(utterance["call_session_id"])].append(utterance)

        receipt_ids = [row["receipt_id"] for row in rows if row["receipt_id"]]
        evidence_started = time.perf_counter()
        evidence_executed_at = datetime.now(UTC)
        evidence_rows = (
            await conn.fetch(EVIDENCE_SQL, receipt_ids) if receipt_ids else []
        )
        evidence_latency_ms = (time.perf_counter() - evidence_started) * 1000
        for evidence in evidence_rows:
            evidence_by_receipt[str(evidence["receipt_id"])].append(evidence)
    else:
        evidence_executed_at = datetime.now(UTC)
        evidence_latency_ms = 0.0

    now = datetime.now(UTC)
    verified_booking_rows = await conn.fetch(VERIFIED_BOOKING_IDS_SQL)
    verified_booking_ids = {str(row["provider_booking_id"]) for row in verified_booking_rows}
    calls: list[dict[str, Any]] = []
    live_sessions: list[dict[str, Any]] = []
    for row in rows:
        call_id = str(row["call_id"])
        utterances = utterances_by_call[call_id]
        receipt_id = str(row["receipt_id"]) if row["receipt_id"] else ""
        evidence = evidence_by_receipt[receipt_id]
        call = _call_record(
            row,
            utterances,
            evidence,
            evidence_latency_ms=evidence_latency_ms,
            evidence_executed_at=evidence_executed_at,
            now=now,
        )
        calls.append(call)
        if row["call_status"] == "ACTIVE":
            live_sessions.append(_live_session(row, utterances))

    simulator_slots = await _simulator_request("GET", "/dashboard/slots")
    if not isinstance(simulator_slots, list) or not all(
        isinstance(slot, dict) for slot in simulator_slots
    ):
        raise HTTPException(status_code=502, detail="Invalid clinic slot response")
    return {
        "calls": calls,
        "liveSessions": live_sessions,
        "clinicSlots": [
            _public_slot(slot, verified_booking_ids) for slot in simulator_slots
        ],
    }


@router.post("/slots", status_code=201)
async def dashboard_create_slot(payload: dict[str, Any]) -> dict[str, Any]:
    created = await _simulator_request("POST", "/dashboard/slots", payload=payload)
    if not isinstance(created, dict):
        raise HTTPException(status_code=502, detail="Invalid created clinic slot response")
    return _public_slot(created)


@router.patch("/slots/{slot_id}")
async def dashboard_update_slot(
    slot_id: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    updated = await _simulator_request(
        "PATCH",
        f"/dashboard/slots/{quote(slot_id, safe='')}",
        payload=payload,
    )
    if not isinstance(updated, dict):
        raise HTTPException(status_code=502, detail="Invalid updated clinic slot response")
    return _public_slot(updated)


@router.delete("/slots/{slot_id}")
async def dashboard_release_slot(slot_id: str) -> dict[str, Any]:
    released = await _simulator_request(
        "DELETE",
        f"/dashboard/slots/{quote(slot_id, safe='')}",
    )
    if not isinstance(released, dict):
        raise HTTPException(status_code=502, detail="Invalid released clinic slot response")
    return _public_slot(released)
