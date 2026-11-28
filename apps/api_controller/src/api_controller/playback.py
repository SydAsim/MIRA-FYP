"""Playback telemetry ingestion, exposure tracking, and repair obligation triggers.

Enforces Invariant 7 (Playback measured separately from generation) and
Invariant 8 (Stale decisive audio creates durable repair).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import asyncpg


async def record_playback_event(
    conn: asyncpg.Connection,
    call_session_id: UUID,
    audio_segment_id: UUID,
    event_type: str,
    played_ms: int,
    frame_index: int | None = None,
    word_index: int | None = None,
    event_id: str | None = None,
    client_timestamp: datetime | None = None,
    exposure_unknown: bool = False,
) -> dict[str, Any]:
    """Ingest playback exposure telemetry with idempotency deduplication.

    Triggers RepairObligation creation if a stale decisive outcome span
    was exposed to the caller before interruption.
    """
    if not conn.is_in_transaction():
        raise RuntimeError(
            "record_playback_event must be executed within an active transaction block"
        )

    # 1. Idempotency check via event_id
    if event_id:
        existing = await conn.fetchrow(
            """
            SELECT id, audio_segment_id, call_session_id, event_type, played_ms,
                   frame_index, word_index, event_id, client_timestamp, exposure_unknown,
                   created_at
            FROM playback_events
            WHERE event_id = $1;
            """,
            event_id,
        )
        if existing:
            return dict(existing)

    # L-02: Precondition check - verify audio_segment exists and belongs to call_session
    segment = await conn.fetchrow(
        """
        SELECT id, call_session_id, claim_permit_id, segment_type, rendered_text, duration_ms
        FROM audio_segments
        WHERE id = $1;
        """,
        audio_segment_id,
    )
    if not segment:
        raise ValueError(f"Audio segment {audio_segment_id} not found")
    if segment["call_session_id"] != call_session_id:
        raise ValueError(
            f"Audio segment {audio_segment_id} belongs to session {segment['call_session_id']}, not {call_session_id}"
        )

    ts = client_timestamp or datetime.now(UTC)

    # 2. Insert playback event
    row = await conn.fetchrow(
        """
        INSERT INTO playback_events (
            id, audio_segment_id, call_session_id, event_type,
            played_ms, frame_index, word_index, event_id, client_timestamp, exposure_unknown
        ) VALUES (
            gen_random_uuid(), $1, $2, $3,
            $4, $5, $6, $7, $8, $9
        )
        RETURNING id, audio_segment_id, call_session_id, event_type, played_ms,
                  frame_index, word_index, event_id, client_timestamp, exposure_unknown, created_at;
        """,
        audio_segment_id,
        call_session_id,
        event_type,
        played_ms,
        frame_index,
        word_index,
        event_id,
        ts,
        exposure_unknown,
    )

    # 3. Check for Stale Decisive Audio Exposure & Invariant 8
    if segment["claim_permit_id"]:
        permit = await conn.fetchrow(
            """
            SELECT id, workflow_id, intent_revision, receipt_id
            FROM claim_permits
            WHERE id = $1;
            """,
            segment["claim_permit_id"],
        )

        if permit:
            # M-03: Lock workflow row FOR UPDATE to serialize repair checks and prevent races
            wf = await conn.fetchrow(
                "SELECT id, current_revision FROM workflows WHERE id = $1 FOR UPDATE;",
                permit["workflow_id"],
            )

            if wf:
                stale_rev: int = permit["intent_revision"]
                curr_rev: int = wf["current_revision"]

                # If this segment belonged to a superseded revision
                if stale_rev < curr_rev:
                    # Check if decisive span was exposed (>= 1000ms or word >= 4 in a decisive segment)
                    decisive_heard = segment["segment_type"] in ("DECISIVE_OUTCOME", "REPAIR") and (
                        exposure_unknown
                        or played_ms >= 1000
                        or (word_index is not None and word_index >= 4)
                    )

                    # C-01: Include COMPLETED alongside PARTLY_PLAYED, INTERRUPTED, and STARTED
                    if decisive_heard and event_type in (
                        "PARTLY_PLAYED",
                        "INTERRUPTED",
                        "STARTED",
                        "COMPLETED",
                    ):
                        # Invariant 8: Persist RepairObligation in PostgreSQL
                        existing_repair = await conn.fetchrow(
                            """
                            SELECT id FROM repair_obligations
                            WHERE workflow_id = $1 AND stale_segment_id = $2
                              AND status IN ('PENDING', 'IN_PROGRESS');
                            """,
                            permit["workflow_id"],
                            audio_segment_id,
                        )

                        if not existing_repair:
                            repair_id = await conn.fetchval(
                                """
                                INSERT INTO repair_obligations (
                                    id, workflow_id, call_session_id, stale_segment_id,
                                    stale_intent_revision, current_intent_revision,
                                    reason, status
                                ) VALUES (
                                    gen_random_uuid(), $1, $2, $3,
                                    $4, $5, $6, 'PENDING'
                                ) RETURNING id;
                                """,
                                permit["workflow_id"],
                                call_session_id,
                                audio_segment_id,
                                stale_rev,
                                curr_rev,
                                f"Stale decisive audio heard before interruption: rev {stale_rev} vs current {curr_rev}",
                            )
                            # Queue repair worker job
                            await conn.execute(
                                """
                                INSERT INTO reconciliation_jobs (job_type, workflow_id, status)
                                VALUES ('REPAIR_SPEECH', $1, 'PENDING');
                                """,
                                permit["workflow_id"],
                            )
                            await conn.execute(
                                """
                                INSERT INTO workflow_events (
                                    workflow_id, workflow_sequence, event_type, intent_revision, payload
                                ) VALUES (
                                    $1,
                                    (SELECT COALESCE(MAX(workflow_sequence), 0) + 1 FROM workflow_events WHERE workflow_id = $1),
                                    'REPAIR_OBLIGATION_CREATED',
                                    $2,
                                    $3::jsonb
                                );
                                """,
                                permit["workflow_id"],
                                curr_rev,
                                f'{{"repair_obligation_id": "{repair_id}", "stale_segment_id": "{audio_segment_id}"}}',
                            )

                # H-02 & M-01: If this is completion of a corrective segment (current revision)
                elif stale_rev == curr_rev and event_type == "COMPLETED":
                    # Mark any pending repair obligations where stale_intent_revision < curr_rev as RESOLVED
                    pending_repairs = await conn.fetch(
                        """
                        SELECT id FROM repair_obligations
                        WHERE workflow_id = $1 AND stale_intent_revision < $2
                          AND status IN ('PENDING', 'IN_PROGRESS')
                        FOR UPDATE;
                        """,
                        permit["workflow_id"],
                        curr_rev,
                    )
                    if pending_repairs:
                        # M-01: Use claim_permit's receipt_id directly or find latest non-invalidated receipt
                        receipt_id = permit["receipt_id"]
                        if not receipt_id:
                            receipt_id = await conn.fetchval(
                                """
                                SELECT id FROM verification_receipts
                                WHERE workflow_id = $1 AND intent_revision = $2 AND result = 'SATISFIED'
                                  AND invalidated_at IS NULL
                                ORDER BY created_at DESC LIMIT 1;
                                """,
                                permit["workflow_id"],
                                curr_rev,
                            )
                        for prep in pending_repairs:
                            await conn.execute(
                                """
                                UPDATE repair_obligations
                                SET status = 'RESOLVED',
                                    resolution_receipt_id = $1,
                                    resolved_at = clock_timestamp(),
                                    updated_at = clock_timestamp()
                                WHERE id = $2;
                                """,
                                receipt_id,
                                prep["id"],
                            )
                            await conn.execute(
                                """
                                INSERT INTO workflow_events (
                                    workflow_id, workflow_sequence, event_type, intent_revision, payload
                                ) VALUES (
                                    $1,
                                    (SELECT COALESCE(MAX(workflow_sequence), 0) + 1 FROM workflow_events WHERE workflow_id = $1),
                                    'REPAIR_OBLIGATION_RESOLVED',
                                    $2,
                                    $3::jsonb
                                );
                                """,
                                permit["workflow_id"],
                                curr_rev,
                                f'{{"repair_obligation_id": "{prep["id"]}", "receipt_id": "{receipt_id}"}}',
                            )

    return dict(row)


async def get_call_timeline(
    conn: asyncpg.Connection,
    call_session_id: UUID,
) -> list[dict[str, Any]]:
    """Retrieve chronological unified timeline for a call session."""
    events: list[dict[str, Any]] = []

    # 1. Utterances
    utts = await conn.fetch(
        """
        SELECT id, speaker, transcript, confidence, created_at
        FROM utterances
        WHERE call_session_id = $1
        ORDER BY created_at ASC;
        """,
        call_session_id,
    )
    for u in utts:
        events.append(
            {
                "id": str(u["id"]),
                "type": "UTTERANCE",
                "speaker": u["speaker"],
                "text": u["transcript"],
                "confidence": float(u["confidence"]) if u["confidence"] is not None else 1.0,
                "created_at": u["created_at"].isoformat(),
            }
        )

    # 2. Audio Segments
    segs = await conn.fetch(
        """
        SELECT id, claim_permit_id, segment_type, rendered_text, duration_ms, created_at
        FROM audio_segments
        WHERE call_session_id = $1
        ORDER BY created_at ASC;
        """,
        call_session_id,
    )
    for s in segs:
        events.append(
            {
                "id": str(s["id"]),
                "type": "AUDIO_SEGMENT",
                "segment_type": s["segment_type"],
                "rendered_text": s["rendered_text"],
                "duration_ms": s["duration_ms"],
                "claim_permit_id": str(s["claim_permit_id"]) if s["claim_permit_id"] else None,
                "created_at": s["created_at"].isoformat(),
            }
        )

    # 3. Playback Events
    pbe = await conn.fetch(
        """
        SELECT id, audio_segment_id, event_type, played_ms, frame_index, word_index,
               event_id, client_timestamp, exposure_unknown, created_at
        FROM playback_events
        WHERE call_session_id = $1
        ORDER BY created_at ASC;
        """,
        call_session_id,
    )
    for p in pbe:
        events.append(
            {
                "id": str(p["id"]),
                "type": "PLAYBACK_EVENT",
                "audio_segment_id": str(p["audio_segment_id"]),
                "event_type": p["event_type"],
                "played_ms": p["played_ms"],
                "frame_index": p["frame_index"],
                "word_index": p["word_index"],
                "event_id": p["event_id"],
                "exposure_unknown": p["exposure_unknown"],
                "client_timestamp": p["client_timestamp"].isoformat(),
                "created_at": p["created_at"].isoformat(),
            }
        )

    # 4. Repair Obligations
    repairs = await conn.fetch(
        """
        SELECT id, workflow_id, stale_segment_id, stale_intent_revision,
               current_intent_revision, reason, status, resolution_receipt_id,
               resolved_at, created_at
        FROM repair_obligations
        WHERE call_session_id = $1
        ORDER BY created_at ASC;
        """,
        call_session_id,
    )
    for r in repairs:
        events.append(
            {
                "id": str(r["id"]),
                "type": "REPAIR_OBLIGATION",
                "workflow_id": str(r["workflow_id"]),
                "stale_segment_id": str(r["stale_segment_id"]),
                "stale_revision": r["stale_intent_revision"],
                "current_revision": r["current_intent_revision"],
                "reason": r["reason"],
                "status": r["status"],
                "resolution_receipt_id": str(r["resolution_receipt_id"])
                if r["resolution_receipt_id"]
                else None,
                "resolved_at": r["resolved_at"].isoformat() if r["resolved_at"] else None,
                "created_at": r["created_at"].isoformat(),
            }
        )

    # Sort chronological
    events.sort(key=lambda x: str(x["created_at"]))
    return events
