"""Unit tests for VoiceCascade and SpeechScheduler.

Tests:
1. Speech scheduler queue and start.
2. Invariant 6: Invalid permit drops queued audio before playback.
3. Decisive span exposure demarcation (< 1000ms / < word 4 is not decisive; >= 1000ms / >= word 4 is decisive).
4. Interruption classification and queue clearing on CONFLICTING_REVISION.
5. SIP and WebRTC participant context extraction.
"""

import pytest
from protocol import InterruptionType, PlaybackEventType
from voice_worker import (
    MockVoiceAdapter,
    SpeechScheduler,
    extract_participant_context,
)


@pytest.mark.asyncio
async def test_scheduler_queue_and_permit_gating() -> None:
    adapter = MockVoiceAdapter(ms_per_word=250)
    scheduler = SpeechScheduler("sess-1", adapter)

    # Segment with claim permit
    segment = await adapter.synthesize(
        text="Your plumbing appointment is confirmed for 3 PM on 2026-11-27 in Asia/Karachi.",
        call_session_id="sess-1",
        claim_permit_id="permit-123",
        segment_type="DECISIVE_OUTCOME",
    )
    scheduler.enqueue(segment)

    # Attempt to start with invalid permit -> must drop segment
    started = scheduler.start_next(permit_valid=False)
    assert started is None
    assert scheduler.active_segment is None
    assert len(scheduler.queue) == 0

    # H-01: Attempt to start decisive segment without permit -> must drop segment
    unpermitted_decisive = await adapter.synthesize(
        text="Your plumbing appointment is confirmed for 3 PM on 2026-11-27 in Asia/Karachi.",
        call_session_id="sess-1",
        claim_permit_id=None,
        segment_type="DECISIVE_OUTCOME",
    )
    scheduler.enqueue(unpermitted_decisive)
    started_unpermitted = scheduler.start_next(permit_valid=True)
    assert started_unpermitted is None
    assert scheduler.active_segment is None
    assert len(scheduler.queue) == 0

    # Enqueue again and start with valid permit
    scheduler.enqueue(segment)
    started = scheduler.start_next(permit_valid=True)
    assert started is not None
    assert started.event_type == PlaybackEventType.STARTED
    assert scheduler.active_segment is not None


@pytest.mark.asyncio
async def test_decisive_span_exposure_demarcation() -> None:
    adapter = MockVoiceAdapter(ms_per_word=250)
    scheduler = SpeechScheduler(
        "sess-1", adapter, decisive_word_threshold=4, decisive_ms_threshold=1000
    )

    text = "Your plumbing appointment is confirmed for 3 PM on 2026-11-27 in Asia/Karachi."
    segment = await adapter.synthesize(
        text=text,
        call_session_id="sess-1",
        claim_permit_id="permit-123",
        segment_type="DECISIVE_OUTCOME",
    )
    scheduler.enqueue(segment)
    scheduler.start_next(permit_valid=True)

    # 1. Early interruption at 500ms (word 2: "plumbing") -> non-decisive intro only!
    interruption, exposed, stopped = scheduler.handle_barge_in(
        transcript_snippet="No, 4 PM",
        played_ms=500,
        frame_index=10,
        word_index=2,
    )
    assert interruption.interruption_type == InterruptionType.CONFLICTING_REVISION
    assert exposed is False
    assert stopped is not None
    assert stopped.stopped_at_ms == 500

    # 2. Later interruption at 1200ms (word 5: "for") -> decisive claim heard!
    scheduler.enqueue(segment)
    scheduler.start_next(permit_valid=True)
    interruption2, exposed2, stopped2 = scheduler.handle_barge_in(
        transcript_snippet="No, 4 PM please",
        played_ms=1200,
        frame_index=25,
        word_index=5,
    )
    assert interruption2.interruption_type == InterruptionType.CONFLICTING_REVISION
    assert exposed2 is True
    assert stopped2 is not None
    assert stopped2.stopped_at_ms == 1200


@pytest.mark.asyncio
async def test_interruption_classifications() -> None:
    adapter = MockVoiceAdapter()

    assert adapter.classify_interruption("uh-huh") == InterruptionType.BACKCHANNEL
    assert adapter.classify_interruption("okay got it") == InterruptionType.BACKCHANNEL
    assert (
        adapter.classify_interruption("no, make it 4 pm") == InterruptionType.CONFLICTING_REVISION
    )
    assert adapter.classify_interruption("cancel it please") == InterruptionType.RETRACTION
    assert adapter.classify_interruption("also gate code is 1234") == InterruptionType.ADDITIVE_INFO
    assert adapter.classify_interruption("what is the weather today") == InterruptionType.UNRELATED


def test_participant_context_extraction() -> None:
    # WebRTC caller
    ctx_webrtc = extract_participant_context("user-browser", attributes={"call_session_id": "cs-1"})
    assert ctx_webrtc.is_sip is False
    assert ctx_webrtc.caller_phone is None
    assert ctx_webrtc.call_session_id == "cs-1"

    # Pakistani SIP trunk caller
    ctx_sip = extract_participant_context(
        "sip-participant",
        attributes={
            "sip.phoneNumber": "+923001234567",
            "sip.trunkPhoneNumber": "+92911234567",
        },
    )
    assert ctx_sip.is_sip is True
    assert ctx_sip.caller_phone == "+923001234567"
    assert ctx_sip.dialed_trunk == "+92911234567"
