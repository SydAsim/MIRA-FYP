from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from datetime import datetime
from hashlib import sha256
from typing import Any
from zoneinfo import ZoneInfo


class ToolInvocationDeduplicator:
    """Share one in-flight result for matching tool calls within a caller turn."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._tasks: dict[tuple[str, str, str], asyncio.Task[str]] = {}

    async def run(
        self,
        *,
        turn_id: str,
        tool_name: str,
        parameters: dict[str, Any],
        operation: Callable[[], Awaitable[str]],
    ) -> str:
        canonical_parameters = json.dumps(
            parameters,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            default=str,
        )
        key = (turn_id, tool_name, sha256(canonical_parameters.encode()).hexdigest())

        async with self._lock:
            stale_keys = [
                task_key
                for task_key, task in self._tasks.items()
                if task_key[0] != turn_id and task.done()
            ]
            for task_key in stale_keys:
                del self._tasks[task_key]

            task = self._tasks.get(key)
            if task is None:

                async def execute() -> str:
                    return await operation()

                task = asyncio.create_task(execute())
                self._tasks[key] = task

        return await asyncio.shield(task)


class PendingClaimPlayback:
    def __init__(self, audio_segment_id: str, rendered_text: str, duration_ms: int) -> None:
        self.audio_segment_id = audio_segment_id
        self.rendered_text = rendered_text
        self.duration_ms = duration_ms
        self.matched = False
        self.interrupted = False


def claim_playback_event_fields(
    playback: PendingClaimPlayback,
) -> tuple[str, int, bool]:
    if playback.interrupted:
        return "INTERRUPTED", 0, True
    if playback.matched:
        return "COMPLETED", playback.duration_ms, False
    return "PARTLY_PLAYED", 0, True


class ClaimPlaybackTracker:
    """Match permit-rendered tool replies to the AgentSession playout lifecycle."""

    def __init__(self) -> None:
        self._pending: list[PendingClaimPlayback] = []
        self._active: PendingClaimPlayback | None = None
        self._agent_speaking = False

    def add(self, audio_segment_id: str, rendered_text: str, duration_ms: int) -> None:
        playback = PendingClaimPlayback(audio_segment_id, rendered_text, duration_ms)
        self._pending.append(playback)
        if self._agent_speaking and self._active is None:
            self._active = playback

    def note_assistant_text(self, text: str) -> None:
        normalized_text = " ".join(text.split())
        for playback in self._pending:
            if normalized_text == " ".join(playback.rendered_text.split()):
                playback.matched = True
                return

    def note_user_speaking(self) -> None:
        if self._agent_speaking and self._active is not None:
            self._active.interrupted = True

    def note_agent_state(self, state: str) -> PendingClaimPlayback | None:
        if state == "speaking":
            self._agent_speaking = True
            if self._active is None and self._pending:
                self._active = self._pending[0]
            return None

        if not self._agent_speaking:
            return None
        self._agent_speaking = False
        playback = self._active
        self._active = None
        if playback is not None:
            self._pending.remove(playback)
        return playback


async def wait_for_caller_audio_track(
    track_subscribed: asyncio.Event,
    session_closed: asyncio.Event,
    *,
    settle_seconds: float = 0.3,
) -> bool:
    """Wait for subscribed caller audio, then allow media time to settle."""
    track_waiter = asyncio.create_task(track_subscribed.wait())
    close_waiter = asyncio.create_task(session_closed.wait())
    waiters = (track_waiter, close_waiter)
    try:
        await asyncio.wait(waiters, return_when=asyncio.FIRST_COMPLETED)
        if not track_subscribed.is_set():
            return False
        await asyncio.sleep(settle_seconds)
        return not session_closed.is_set()
    finally:
        for waiter in waiters:
            if not waiter.done():
                waiter.cancel()
        await asyncio.gather(*waiters, return_exceptions=True)


async def poll_until_claim_permit(
    fetch_resolution: Callable[[], Awaitable[dict[str, Any]]],
    *,
    expected_revision: int,
    timeout_seconds: float = 3.5,
    poll_interval_seconds: float = 0.1,
) -> dict[str, Any]:
    """Wait for a current revision's permit without exposing transient worker phases."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_seconds
    while loop.time() < deadline:
        remaining = deadline - loop.time()
        try:
            resolution = await asyncio.wait_for(
                fetch_resolution(),
                timeout=min(0.5, remaining),
            )
        except TimeoutError:
            continue

        if (
            resolution.get("current_revision") != expected_revision
            or resolution.get("intent_revision") != expected_revision
        ):
            return {"status": "SUPERSEDED"}

        if resolution.get("claim_permit"):
            return {"status": "READY", "resolution": resolution}

        receipt = resolution.get("receipt") or {}
        if resolution.get("processing_phase") == "TERMINAL" and receipt.get("result") == "VIOLATED":
            return {
                "status": "UNAVAILABLE",
                "alternative_slots": [],
                "spoken": False,
            }
        await asyncio.sleep(min(poll_interval_seconds, max(0.0, deadline - loop.time())))
    return {
        "status": "VERIFICATION_DELAYED",
        "spoken": False,
        "instruction": (
            "Say once that you cannot confirm the outcome yet. Do not retry, promise a later "
            "notification, or claim success or failure."
        ),
    }


async def gather_call_startup(
    connect: Awaitable[Any],
    inbound_lookup: Awaitable[Any],
    initialize_session: Awaitable[Any],
) -> None:
    """Run connection, caller lookup, and realtime-session startup concurrently."""
    results = await asyncio.gather(
        connect,
        inbound_lookup,
        initialize_session,
        return_exceptions=True,
    )
    errors = [result for result in results if isinstance(result, BaseException)]
    if errors:
        raise errors[0]


def inherit_reschedule_parameters(
    appointment: dict[str, Any],
    *,
    preferred_date: str | None,
    preferred_time: str | None,
    slot_start: str | None,
) -> dict[str, Any]:
    """Keep a time-only change bound to the current verified appointment version."""
    timezone_name = str(appointment.get("iana_timezone") or "Asia/Karachi")
    local_start = datetime.fromisoformat(str(appointment["slot_start"])).astimezone(
        ZoneInfo(timezone_name)
    )
    resolved_time = preferred_time or slot_start
    return {
        **appointment_target_parameters(appointment),
        "slot_start": slot_start or resolved_time,
        "preferred_date": preferred_date or local_start.date().isoformat(),
        "preferred_time": resolved_time,
    }


def appointment_target_parameters(appointment: dict[str, Any]) -> dict[str, Any]:
    """Bind a mutation to the fresh resident-owned appointment and its current version."""
    return {
        "target_appointment_id": appointment["id"],
        "provider_booking_id": appointment["provider_booking_id"],
        "service_type": appointment["service_type"],
        "expected_resource_version": appointment["lock_version"],
        "prior_slot_start": appointment["slot_start"],
        "prior_slot_end": appointment.get("slot_end"),
        "iana_timezone": appointment.get("iana_timezone") or "Asia/Karachi",
    }


def select_active_appointment(
    appointments: list[dict[str, Any]],
    *,
    target_appointment_id: str | None = None,
    service_type: str | None = None,
) -> dict[str, Any] | None:
    """Select a unique active appointment without guessing when the caller is ambiguous."""
    candidates = appointments
    if target_appointment_id:
        candidates = [item for item in candidates if str(item.get("id")) == target_appointment_id]
    if service_type:
        requested = service_type.strip().upper().replace("-", "_").replace(" ", "_")
        requested = {
            "PLUMBER": "PLUMBING",
            "ELECTRICIAN": "ELECTRICAL",
        }.get(requested, requested)
        candidates = [
            item
            for item in candidates
            if str(item.get("service_type", "")).strip().upper().replace("-", "_").replace(" ", "_")
            == requested
        ]
    if len(candidates) != 1:
        return None
    return candidates[0]
