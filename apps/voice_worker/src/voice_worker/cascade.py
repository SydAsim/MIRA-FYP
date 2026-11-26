"""Voice cascade and deterministic speech scheduler.

Orchestrates STT -> Intent -> Speech Scheduler -> TTS.
Enforces claim permit pre-publication/pre-playback revalidation,
immediate playout halting on barge-in, exposure demarcation (decisive vs non-decisive),
and cancellation of obsolete audio segments.
"""

from __future__ import annotations

from uuid import uuid4

from protocol import (
    AssistantAudioGenerated,
    AssistantAudioPlayed,
    AssistantAudioQueued,
    AssistantAudioStopped,
    CandidateIntent,
    InterruptionAccepted,
    InterruptionType,
    PlaybackEventType,
)

from .adapter import VoiceAdapter


class SpeechScheduler:
    """Deterministic audio playout scheduler for a call session."""

    def __init__(
        self,
        call_session_id: str,
        adapter: VoiceAdapter,
        decisive_word_threshold: int = 4,
        decisive_ms_threshold: int = 1000,
    ) -> None:
        self.call_session_id = call_session_id
        self.adapter = adapter
        self.decisive_word_threshold = decisive_word_threshold
        self.decisive_ms_threshold = decisive_ms_threshold

        self.queue: list[AssistantAudioGenerated] = []
        self.active_segment: AssistantAudioGenerated | None = None
        self.active_played_ms: int = 0
        self.active_frame_index: int = 0
        self.active_word_index: int = 0
        self.active_is_decisive: bool = False

    def enqueue(self, segment: AssistantAudioGenerated) -> AssistantAudioQueued:
        """Add synthesized audio segment to session playout queue."""
        self.queue.append(segment)
        return AssistantAudioQueued(
            audio_segment_id=segment.audio_segment_id,
            call_session_id=self.call_session_id,
            queue_position=len(self.queue),
            queued_at_ms=0,
        )

    def start_next(self, permit_valid: bool = True) -> AssistantAudioPlayed | None:
        """Start playing the next queued audio segment after permit validity recheck.

        If segment has a claim_permit_id and permit_valid is False,
        the segment is dropped/cancelled to prevent stale decisive audio.
        """
        if not self.queue:
            return None

        candidate = self.queue.pop(0)

        # Invariant 6: Speech requires a valid claim permit
        if candidate.segment_type in ("DECISIVE_OUTCOME", "REPAIR"):
            if candidate.claim_permit_id is None or not permit_valid:
                # Drop unpermitted or invalid decisive segment
                return None
        elif candidate.claim_permit_id is not None and not permit_valid:
            # Drop invalid segment
            return None

        self.active_segment = candidate
        self.active_played_ms = 0
        self.active_frame_index = 0
        self.active_word_index = 0
        self.active_is_decisive = candidate.segment_type in ("DECISIVE_OUTCOME", "REPAIR")

        return AssistantAudioPlayed(
            audio_segment_id=candidate.audio_segment_id,
            call_session_id=self.call_session_id,
            event_type=PlaybackEventType.STARTED,
            played_ms=0,
            frame_index=0,
            word_index=0,
            client_timestamp_ms=0,
        )

    def record_progress(
        self,
        played_ms: int,
        frame_index: int = 0,
        word_index: int = 0,
    ) -> AssistantAudioPlayed | None:
        """Update playback exposure progress for active segment."""
        if not self.active_segment:
            return None

        self.active_played_ms = played_ms
        self.active_frame_index = frame_index
        self.active_word_index = word_index

        event_type = PlaybackEventType.PARTLY_PLAYED
        if played_ms >= self.active_segment.duration_ms:
            event_type = PlaybackEventType.COMPLETED

        return AssistantAudioPlayed(
            audio_segment_id=self.active_segment.audio_segment_id,
            call_session_id=self.call_session_id,
            event_type=event_type,
            played_ms=played_ms,
            frame_index=frame_index,
            word_index=word_index,
            client_timestamp_ms=0,
        )

    def handle_barge_in(
        self,
        transcript_snippet: str,
        played_ms: int,
        frame_index: int = 0,
        word_index: int = 0,
    ) -> tuple[InterruptionAccepted, bool, AssistantAudioStopped | None]:
        """Handle caller barge-in.

        1. Classifies interruption.
        2. Immediately halts active playout.
        3. Determines if a decisive semantic claim span was exposed.
        4. Drops obsolete queued segments.

        Returns:
            (InterruptionAccepted, decisive_span_exposed, AssistantAudioStopped)
        """
        classification = self.adapter.classify_interruption(transcript_snippet)

        interruption = InterruptionAccepted(
            session_id=self.call_session_id,
            turn_id=str(uuid4()),
            audio_segment_id=self.active_segment.audio_segment_id if self.active_segment else "",
            interruption_type=classification,
            elapsed_playout_ms=played_ms,
            cut_off_frame=frame_index,
            cut_off_word=word_index,
            timestamp_ms=played_ms,
        )

        decisive_span_exposed = False
        stopped_event: AssistantAudioStopped | None = None

        if self.active_segment:
            # Check if decisive span was exposed
            if self.active_is_decisive and (
                played_ms >= self.decisive_ms_threshold
                or word_index >= self.decisive_word_threshold
            ):
                decisive_span_exposed = True

            stopped_event = AssistantAudioStopped(
                audio_segment_id=self.active_segment.audio_segment_id,
                call_session_id=self.call_session_id,
                reason=f"BARGE_IN_{classification.value}",
                stopped_at_ms=played_ms,
                final_frame_index=frame_index,
                final_word_index=word_index,
            )

        # Clear active segment
        self.active_segment = None
        self.active_played_ms = 0

        # Invariant: cancel queued segments if conflicting revision or retraction
        if classification in (
            InterruptionType.CONFLICTING_REVISION,
            InterruptionType.RETRACTION,
        ):
            self.queue.clear()

        return interruption, decisive_span_exposed, stopped_event


class VoiceCascade:
    """End-to-end voice processing cascade for turn and speech management."""

    def __init__(self, call_session_id: str, adapter: VoiceAdapter) -> None:
        self.call_session_id = call_session_id
        self.adapter = adapter
        self.scheduler = SpeechScheduler(call_session_id, adapter)

    def process_utterance(
        self,
        final_transcript: str,
        workflow_id: str,
        current_revision: int,
        turn_id: str,
    ) -> CandidateIntent:
        """Strict cascade Step 2: Extract candidate intent from STT."""
        return self.adapter.parse_candidate_intent(
            text=final_transcript,
            workflow_id=workflow_id,
            observed_revision=current_revision,
            turn_id=turn_id,
        )

    async def schedule_outcome_speech(
        self,
        rendered_text: str,
        claim_permit_id: str | None,
        segment_type: str = "DECISIVE_OUTCOME",
    ) -> AssistantAudioGenerated:
        """Strict cascade Step 3 & 4: Synthesize and enqueue permitted speech."""
        segment = await self.adapter.synthesize(
            text=rendered_text,
            call_session_id=self.call_session_id,
            segment_type=segment_type,
            claim_permit_id=claim_permit_id,
        )
        self.scheduler.enqueue(segment)
        return segment
