"""LiveKit RTC room integration and participant metadata extraction.

Handles WebRTC caller sessions and LiveKit SIP telephony participants
(e.g., US local numbers and Pakistani 091 / 03xx SIP trunks) with safe attribute fallbacks.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .sip import SipParticipantContext, extract_sip_participant_context, normalize_e164_phone


@dataclass(frozen=True)
class ParticipantSessionContext:
    """Participant metadata extracted safely from LiveKit room participant."""

    participant_identity: str
    call_session_id: str
    caller_phone: str | None
    dialed_trunk: str | None
    is_sip: bool


def extract_participant_context(
    identity: str,
    attributes: dict[str, Any] | None = None,
) -> ParticipantSessionContext:
    """Extract caller phone and SIP trunk attributes with WebRTC fallbacks.

    Agnostic to WebRTC or SIP participants. Safely reads sip.phoneNumber and
    sip.trunkPhoneNumber without hardcoding national formats.
    """
    sip_ctx = extract_sip_participant_context(identity, attributes)
    return ParticipantSessionContext(
        participant_identity=sip_ctx.participant_identity,
        call_session_id=sip_ctx.call_session_id,
        caller_phone=sip_ctx.normalized_caller_phone or sip_ctx.raw_caller_phone,
        dialed_trunk=sip_ctx.normalized_dialed_trunk or sip_ctx.dialed_trunk,
        is_sip=sip_ctx.is_sip,
    )


__all__ = [
    "ParticipantSessionContext",
    "SipParticipantContext",
    "extract_participant_context",
    "extract_sip_participant_context",
    "normalize_e164_phone",
]
