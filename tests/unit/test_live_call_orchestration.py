import asyncio

import pytest
from voice_worker.live_call import (
    ClaimPlaybackTracker,
    ToolInvocationDeduplicator,
    appointment_target_parameters,
    claim_playback_event_fields,
    gather_call_startup,
    inherit_reschedule_parameters,
    poll_until_claim_permit,
    select_active_appointment,
    wait_for_caller_audio_track,
)


@pytest.mark.asyncio
async def test_startup_connect_lookup_and_session_initialization_overlap() -> None:
    started = {name: asyncio.Event() for name in ("connect", "lookup", "session")}
    release = asyncio.Event()

    async def work(name: str) -> None:
        started[name].set()
        await release.wait()

    startup = asyncio.create_task(
        gather_call_startup(
            work("connect"),
            work("lookup"),
            work("session"),
        )
    )
    await asyncio.gather(*(event.wait() for event in started.values()))
    assert all(event.is_set() for event in started.values())
    release.set()
    await startup


@pytest.mark.asyncio
async def test_duplicate_tool_calls_share_one_in_flight_result_per_turn() -> None:
    deduplicator = ToolInvocationDeduplicator()
    release = asyncio.Event()
    started = asyncio.Event()
    calls = 0

    async def operation() -> str:
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()
        return "confirmed"

    arguments = {"preferred_date": "2026-11-29", "preferred_time": "12:00 PM"}
    first = asyncio.create_task(
        deduplicator.run(
            turn_id="turn-1",
            tool_name="schedule_appointment",
            parameters=arguments,
            operation=operation,
        )
    )
    await started.wait()
    second = asyncio.create_task(
        deduplicator.run(
            turn_id="turn-1",
            tool_name="schedule_appointment",
            parameters=dict(arguments),
            operation=operation,
        )
    )
    release.set()

    first_result, second_result = await asyncio.gather(first, second)
    assert first_result == second_result == "confirmed"
    assert calls == 1
    assert (
        await deduplicator.run(
            turn_id="turn-1",
            tool_name="schedule_appointment",
            parameters=arguments,
            operation=operation,
        )
        == "confirmed"
    )
    assert calls == 1
    assert (
        await deduplicator.run(
            turn_id="turn-2",
            tool_name="schedule_appointment",
            parameters=arguments,
            operation=operation,
        )
        == "confirmed"
    )
    assert calls == 2


@pytest.mark.asyncio
async def test_permit_polling_distinguishes_ready_superseded_unavailable_and_delayed() -> None:
    async def fetch_ready() -> dict[str, object]:
        return {
            "current_revision": 2,
            "intent_revision": 2,
            "claim_permit": {"id": "permit-1"},
        }

    ready = await poll_until_claim_permit(
        fetch_ready,
        expected_revision=2,
        timeout_seconds=1,
        poll_interval_seconds=0,
    )
    assert ready["status"] == "READY"

    async def fetch_superseded() -> dict[str, object]:
        return {"current_revision": 3, "intent_revision": 2}

    superseded = await poll_until_claim_permit(
        fetch_superseded,
        expected_revision=2,
        timeout_seconds=1,
        poll_interval_seconds=0,
    )
    assert superseded["status"] == "SUPERSEDED"

    async def fetch_violated() -> dict[str, object]:
        return {
            "current_revision": 2,
            "intent_revision": 2,
            "processing_phase": "TERMINAL",
            "receipt": {"result": "VIOLATED"},
        }

    unavailable = await poll_until_claim_permit(
        fetch_violated,
        expected_revision=2,
        timeout_seconds=1,
        poll_interval_seconds=0,
    )
    assert unavailable["status"] == "UNAVAILABLE"

    async def fetch_unknown() -> dict[str, object]:
        return {
            "current_revision": 2,
            "intent_revision": 2,
            "processing_phase": "VERIFYING",
            "receipt": {"result": "UNKNOWN"},
        }

    delayed = await poll_until_claim_permit(
        fetch_unknown,
        expected_revision=2,
        timeout_seconds=0,
    )
    assert delayed["status"] == "VERIFICATION_DELAYED"
    assert "Do not retry" in str(delayed["instruction"])


@pytest.mark.asyncio
async def test_greeting_wait_requires_subscribed_audio_or_session_close() -> None:
    subscribed = asyncio.Event()
    closed = asyncio.Event()
    closed.set()
    assert not await wait_for_caller_audio_track(
        subscribed,
        closed,
        settle_seconds=0,
    )

    subscribed.set()
    open_session = asyncio.Event()
    assert await wait_for_caller_audio_track(
        subscribed,
        open_session,
        settle_seconds=0,
    )


def test_claim_playback_tracker_records_only_matching_permit_text_as_completed() -> None:
    tracker = ClaimPlaybackTracker()
    tracker.add("segment-1", "Your booking is confirmed for 12 PM.", 1200)
    tracker.note_assistant_text("Your booking is confirmed for 12 PM.")
    assert tracker.note_agent_state("speaking") is None

    completed = tracker.note_agent_state("listening")
    assert completed is not None
    assert completed.matched
    assert not completed.interrupted
    assert completed.audio_segment_id == "segment-1"
    assert claim_playback_event_fields(completed) == ("COMPLETED", 1200, False)

    tracker.add("segment-2", "Your new time is confirmed.", 900)
    tracker.note_agent_state("speaking")
    tracker.note_user_speaking()
    interrupted = tracker.note_agent_state("listening")
    assert interrupted is not None
    assert interrupted.interrupted
    assert not interrupted.matched
    assert claim_playback_event_fields(interrupted) == ("INTERRUPTED", 0, True)

    tracker.add("segment-3", "A third confirmation.", 800)
    tracker.note_agent_state("speaking")
    partial = tracker.note_agent_state("listening")
    assert partial is not None
    assert not partial.matched
    assert not partial.interrupted
    assert claim_playback_event_fields(partial) == ("PARTLY_PLAYED", 0, True)


def test_time_only_reschedule_inherits_verified_appointment_context() -> None:
    inherited = inherit_reschedule_parameters(
        {
            "id": "appointment-1",
            "provider_booking_id": "provider-1",
            "service_type": "PLUMBING",
            "slot_start": "2026-11-29T10:00:00+00:00",
            "iana_timezone": "Asia/Karachi",
            "lock_version": 7,
        },
        preferred_date=None,
        preferred_time="4pm",
        slot_start=None,
    )

    assert inherited["preferred_date"] == "2026-11-29"
    assert inherited["preferred_time"] == "4pm"
    assert inherited["slot_start"] == "4pm"
    assert inherited["target_appointment_id"] == "appointment-1"
    assert inherited["provider_booking_id"] == "provider-1"
    assert inherited["service_type"] == "PLUMBING"
    assert inherited["expected_resource_version"] == 7


def test_appointment_selection_requires_a_unique_resident_owned_candidate() -> None:
    plumbing = {
        "id": "appointment-plumbing",
        "provider_booking_id": "provider-plumbing",
        "service_type": "PLUMBING",
        "slot_start": "2026-11-29T10:00:00+05:00",
        "slot_end": "2026-11-29T10:30:00+05:00",
        "iana_timezone": "Asia/Karachi",
        "lock_version": 2,
    }
    electrical = {
        **plumbing,
        "id": "appointment-electrical",
        "provider_booking_id": "provider-electrical",
        "service_type": "ELECTRICAL",
    }

    assert select_active_appointment([plumbing, electrical]) is None
    assert (
        select_active_appointment(
            [plumbing, electrical],
            service_type="plumber",
        )
        == plumbing
    )
    assert (
        select_active_appointment(
            [plumbing, electrical],
            target_appointment_id="appointment-electrical",
        )
        == electrical
    )
    assert (
        select_active_appointment(
            [plumbing, electrical],
            target_appointment_id="not-owned-by-caller",
        )
        is None
    )
    assert select_active_appointment([plumbing]) == plumbing

    bindings = appointment_target_parameters(plumbing)
    assert bindings["target_appointment_id"] == plumbing["id"]
    assert bindings["provider_booking_id"] == plumbing["provider_booking_id"]
    assert bindings["expected_resource_version"] == plumbing["lock_version"]
