"""LiveKit SIP Telephony Bridge & Caller Normalization.

Supports native US LiveKit phone numbers (+1) and Pakistani PSTN / Mobile:
- Peshawar landline: 091 / +9291
- Pakistani mobile: 03xx / +923xx
- Safe attribute extraction for WebRTC browser calls without SIP attributes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from domain.phone_number import normalize_e164_phone as normalize_e164_phone


@dataclass(frozen=True)
class SipParticipantContext:
    """Telephony participant metadata extracted safely from LiveKit room participant."""

    participant_identity: str
    call_session_id: str
    raw_caller_phone: str | None
    normalized_caller_phone: str | None
    dialed_trunk: str | None
    normalized_dialed_trunk: str | None
    sip_call_id: str | None
    is_sip: bool


def extract_sip_participant_context(
    identity: str,
    attributes: dict[str, Any] | None = None,
    default_country: str = "PK",
) -> SipParticipantContext:
    """Extract caller phone and SIP trunk attributes with safe WebRTC fallbacks.

    Agnostic to WebRTC or SIP participants. Safely reads:
    - sip.phoneNumber (caller ID)
    - sip.trunkPhoneNumber (dialed DID)
    - sip.callID (SIP session ID)
    without raising KeyError when attributes are missing.
    """
    attrs = attributes or {}
    raw_caller = attrs.get("sip.phoneNumber")
    dialed_trunk = attrs.get("sip.trunkPhoneNumber")
    sip_call_id = attrs.get("sip.callID")

    is_sip = bool(raw_caller or dialed_trunk or sip_call_id)

    norm_caller = normalize_e164_phone(raw_caller, default_country=default_country)
    norm_trunk = normalize_e164_phone(dialed_trunk, default_country=default_country)

    call_session_id = attrs.get("call_session_id") or str(uuid4())

    return SipParticipantContext(
        participant_identity=identity,
        call_session_id=call_session_id,
        raw_caller_phone=raw_caller,
        normalized_caller_phone=norm_caller,
        dialed_trunk=dialed_trunk,
        normalized_dialed_trunk=norm_trunk,
        sip_call_id=sip_call_id,
        is_sip=is_sip,
    )
