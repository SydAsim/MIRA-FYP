"""LiveKit RTC room integration and participant metadata extraction.

Handles WebRTC caller sessions and LiveKit SIP telephony participants
(e.g., Pakistani 091 / 03xx SIP trunks) with safe attribute fallbacks.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import uuid4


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
    attrs = attributes or {}
    caller_phone = attrs.get("sip.phoneNumber")
    dialed_trunk = attrs.get("sip.trunkPhoneNumber")
    is_sip = bool(caller_phone or dialed_trunk or attrs.get("sip.callID"))

    # Map or generate call_session_id from attributes if present
    call_session_id = attrs.get("call_session_id") or str(uuid4())

    return ParticipantSessionContext(
        participant_identity=identity,
        call_session_id=call_session_id,
        caller_phone=caller_phone,
        dialed_trunk=dialed_trunk,
        is_sip=is_sip,
    )
