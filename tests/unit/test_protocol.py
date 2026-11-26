"""Unit tests for normalized voice protocol package.

Verifies zero framework/SDK imports (FastAPI, LiveKit, SQLAlchemy, asyncpg, etc.)
and validates dataclass constructions and enum values.
"""

from protocol import (
    AssistantAudioPlayed,
    CandidateIntent,
    ConfirmedEndOfTurn,
    EvidenceSpan,
    InterruptionAccepted,
    InterruptionType,
    PlaybackEventType,
    PossibleEndOfTurn,
    SpeechResumed,
    SpeechStarted,
    TranscriptDelta,
    TranscriptFinal,
)


def test_protocol_has_zero_framework_imports() -> None:
    """Ensure protocol package never imports heavy frameworks."""
    import inspect

    import protocol
    import protocol.events

    forbidden = [
        "fastapi",
        "livekit",
        "sqlalchemy",
        "asyncpg",
        "redis",
        "pydantic",
    ]
    for mod in [protocol, protocol.events]:
        for _, val in inspect.getmembers(mod):
            if inspect.ismodule(val):
                for f in forbidden:
                    assert not val.__name__.startswith(f), f"Protocol imported {val.__name__}!"


def test_interruption_type_values() -> None:
    """Verify all 6 standardized interruption categories exist."""
    assert InterruptionType.BACKCHANNEL == "BACKCHANNEL"
    assert InterruptionType.UNRELATED == "UNRELATED"
    assert InterruptionType.AMBIGUOUS == "AMBIGUOUS"
    assert InterruptionType.ADDITIVE_INFO == "ADDITIVE_INFO"
    assert InterruptionType.CONFLICTING_REVISION == "CONFLICTING_REVISION"
    assert InterruptionType.RETRACTION == "RETRACTION"


def test_protocol_event_instantiation() -> None:
    """Verify that all normalized protocol events can be constructed with expected fields."""
    span = EvidenceSpan(
        utterance_id="utt-123",
        audio_start_ms=100,
        audio_end_ms=1200,
        transcript_version=1,
    )
    intent = CandidateIntent(
        workflow_id="wf-123",
        observed_revision=1,
        turn_id="turn-1",
        intent="reschedule_appointment",
        arguments={"new_time": "16:00"},
        evidence_span=span,
        confidence=0.98,
        requires_clarification=False,
    )
    assert intent.workflow_id == "wf-123"
    assert intent.arguments["new_time"] == "16:00"

    started = SpeechStarted(session_id="sess-1", turn_id="turn-1", timestamp_ms=100)
    assert started.timestamp_ms == 100

    delta = TranscriptDelta(
        session_id="sess-1",
        turn_id="turn-1",
        delta="No, ",
        is_final=False,
        confidence=0.95,
        timestamp_ms=150,
    )
    assert delta.delta == "No, "

    final = TranscriptFinal(
        session_id="sess-1",
        turn_id="turn-1",
        text="No, 4 PM please",
        confidence=0.99,
        audio_start_ms=100,
        audio_end_ms=900,
    )
    assert final.text == "No, 4 PM please"

    possible_end = PossibleEndOfTurn(
        session_id="sess-1", turn_id="turn-1", elapsed_silence_ms=350, timestamp_ms=1250
    )
    assert possible_end.elapsed_silence_ms == 350

    confirmed_end = ConfirmedEndOfTurn(
        session_id="sess-1", turn_id="turn-1", final_text="No, 4 PM please", timestamp_ms=1300
    )
    assert confirmed_end.final_text == "No, 4 PM please"

    resumed = SpeechResumed(session_id="sess-1", turn_id="turn-1", timestamp_ms=1400)
    assert resumed.session_id == "sess-1"

    interruption = InterruptionAccepted(
        session_id="sess-1",
        turn_id="turn-1",
        audio_segment_id="seg-123",
        interruption_type=InterruptionType.CONFLICTING_REVISION,
        elapsed_playout_ms=1150,
        cut_off_frame=25,
        cut_off_word=6,
        timestamp_ms=1150,
    )
    assert interruption.interruption_type == InterruptionType.CONFLICTING_REVISION
    assert interruption.cut_off_word == 6

    played = AssistantAudioPlayed(
        audio_segment_id="seg-123",
        call_session_id="sess-1",
        event_type=PlaybackEventType.PARTLY_PLAYED,
        played_ms=1150,
        frame_index=25,
        word_index=6,
        client_timestamp_ms=1150,
    )
    assert played.event_type == PlaybackEventType.PARTLY_PLAYED
    assert played.played_ms == 1150
