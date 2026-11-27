"""Provider-neutral VoiceAdapter interface and deterministic mock adapter.

Provides abstractions for speech synthesis, transcription, interruption classification,
and candidate intent parsing. Safe for offline CI execution without external APIs.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from typing import Any
from uuid import uuid4

from protocol import (
    AssistantAudioGenerated,
    CandidateIntent,
    EvidenceSpan,
    InterruptionType,
)


class VoiceAdapter(ABC):
    """Abstract provider-neutral voice adapter."""

    @abstractmethod
    async def synthesize(
        self,
        text: str,
        call_session_id: str,
        segment_type: str = "DECISIVE_OUTCOME",
        claim_permit_id: str | None = None,
    ) -> AssistantAudioGenerated:
        """Synthesize audio from approved text template."""
        ...

    @abstractmethod
    def classify_interruption(self, snippet: str) -> InterruptionType:
        """Classify caller speech barge-in into standardized categories."""
        ...

    @abstractmethod
    def parse_candidate_intent(
        self,
        text: str,
        workflow_id: str,
        observed_revision: int,
        turn_id: str,
    ) -> CandidateIntent:
        """Extract candidate intent proposal from finalized speech transcript."""
        ...


class MockVoiceAdapter(VoiceAdapter):
    """Deterministic local voice adapter for testing and CI."""

    def __init__(self, ms_per_word: int = 250) -> None:
        self.ms_per_word = ms_per_word

    async def synthesize(
        self,
        text: str,
        call_session_id: str,
        segment_type: str = "DECISIVE_OUTCOME",
        claim_permit_id: str | None = None,
    ) -> AssistantAudioGenerated:
        words = text.strip().split()
        total_words = len(words)
        duration_ms = total_words * self.ms_per_word
        total_frames = max(1, duration_ms // 20)  # 20ms audio frames

        return AssistantAudioGenerated(
            audio_segment_id=str(uuid4()),
            call_session_id=call_session_id,
            claim_permit_id=claim_permit_id,
            segment_type=segment_type,
            rendered_text=text,
            duration_ms=duration_ms,
            total_frames=total_frames,
            total_words=total_words,
        )

    def classify_interruption(self, snippet: str) -> InterruptionType:
        lowered = snippet.strip().lower()
        # Backchannel acknowledgment
        if any(w in lowered for w in ["uh-huh", "yeah", "ok", "okay", "got it", "i see", "sure"]):
            return InterruptionType.BACKCHANNEL
        # Retraction or conflicting revision
        if any(
            w in lowered
            for w in [
                "no",
                "wait",
                "stop",
                "change",
                "cancel",
                "reschedule",
                "different",
                "not that",
                "4 pm",
                "4:00",
                "tomorrow",
            ]
        ):
            if any(w in lowered for w in ["cancel", "stop", "never mind"]):
                return InterruptionType.RETRACTION
            return InterruptionType.CONFLICTING_REVISION
        # Additive info
        if any(w in lowered for w in ["also", "and", "by the way", "note that", "gate code"]):
            return InterruptionType.ADDITIVE_INFO
        # Unrelated
        if any(w in lowered for w in ["weather", "who won", "how are you"]):
            return InterruptionType.UNRELATED
        return InterruptionType.AMBIGUOUS

    def parse_candidate_intent(
        self,
        text: str,
        workflow_id: str,
        observed_revision: int,
        turn_id: str,
    ) -> CandidateIntent:
        lowered = text.lower()
        arguments: dict[str, Any] = {}
        intent_name = "general_query"

        # Match appointment time requests
        time_match = re.search(r"(\d{1,2}(?::\d{2})?\s*(?:am|pm))", lowered)
        if time_match:
            time_str = time_match.group(1).upper()
            if "pm" in time_str.lower() and ":" not in time_str:
                hour = int(time_str.lower().replace("pm", "").strip())
                arguments["requested_time"] = f"{hour + 12:02d}:00"
            elif "am" in time_str.lower() and ":" not in time_str:
                hour = int(time_str.lower().replace("am", "").strip())
                arguments["requested_time"] = f"{hour:02d}:00"
            else:
                arguments["requested_time"] = time_str

            if any(w in lowered for w in ["no", "change", "reschedule", "instead"]):
                intent_name = "reschedule_appointment"
            else:
                intent_name = "book_appointment"

        span = EvidenceSpan(
            utterance_id=str(uuid4()),
            audio_start_ms=0,
            audio_end_ms=len(text) * 50,
            transcript_version=1,
        )

        return CandidateIntent(
            workflow_id=workflow_id,
            observed_revision=observed_revision,
            turn_id=turn_id,
            intent=intent_name,
            arguments=arguments,
            evidence_span=span,
            confidence=0.95 if arguments else 0.5,
            requires_clarification=not bool(arguments),
        )


def get_voice_adapter(
    adapter_type: str | None = None,
    **kwargs: Any,
) -> VoiceAdapter:
    """Factory resolving the active voice adapter implementation.

    Selectable via parameter or VOICE_ADAPTER env var (mock | cascade | gemini_live).
    """
    import os

    raw_mode = adapter_type or os.getenv("VOICE_ADAPTER") or "mock"
    mode = str(raw_mode).lower().strip()
    if mode in ("gemini_live", "gemini-live", "gemini"):
        from .adapters.gemini_live import GeminiLiveVoiceAdapter

        return GeminiLiveVoiceAdapter(**kwargs)

    return MockVoiceAdapter(**kwargs)
