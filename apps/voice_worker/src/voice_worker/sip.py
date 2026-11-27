"""LiveKit SIP Telephony Bridge & Caller Normalization.

Supports native US LiveKit phone numbers (+1) and Pakistani PSTN / Mobile:
- Peshawar landline: 091 / +9291
- Pakistani mobile: 03xx / +923xx
- Safe attribute extraction for WebRTC browser calls without SIP attributes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from uuid import uuid4


def normalize_e164_phone(phone: str | None, default_country: str = "PK") -> str | None:
    """Normalize raw caller phone numbers into strict E.164 international format.

    Handles:
    - US (+1... or 10-digit 4155551234)
    - Pakistan Peshawar Landline (091... -> +9291...)
    - Pakistan Mobile (0300... -> +92300...)
    - Clean international numbers already prefixed with '+'
    """
    if not phone:
        return None

    cleaned = phone.strip()
    if not cleaned:
        return None

    # Already valid E.164 with plus
    if cleaned.startswith("+"):
        digits = re.sub(r"\D", "", cleaned[1:])
        return f"+{digits}" if digits else None

    # Handle double zero international prefix (0092... / 001...)
    if cleaned.startswith("00"):
        digits = re.sub(r"\D", "", cleaned[2:])
        return f"+{digits}" if digits else None

    # Strip all non-digit characters
    digits = re.sub(r"\D", "", cleaned)
    if not digits:
        return None

    # 1. US numbers (11 digits starting with 1, or 10 digits when default_country is US)
    if len(digits) == 11 and digits.startswith("1"):
        return f"+{digits}"
    if len(digits) == 10 and default_country.upper() == "US":
        return f"+1{digits}"

    # 2. Pakistan Peshawar landline: 091XXXXXXX (total 10 digits with 0) or 91XXXXXXX (9 digits)
    if digits.startswith("091"):
        # e.g. 091 527 1234 -> +92 91 527 1234
        return f"+9291{digits[3:]}"
    if digits.startswith("91") and len(digits) == 9:
        return f"+92{digits}"

    # 3. Pakistan Mobile: 03XXXXXXXXX (total 11 digits with 0) or 3XXXXXXXXX (10 digits)
    if digits.startswith("03") and len(digits) == 11:
        # e.g. 0300 1234567 -> +92 300 1234567
        return f"+92{digits[1:]}"
    if digits.startswith("3") and len(digits) == 10:
        return f"+92{digits}"

    # 4. Standard Pakistan format with 92 country code already (e.g. 923001234567 or 92915271234)
    if digits.startswith("92") and len(digits) in (11, 12):
        return f"+{digits}"

    # 5. Fallback based on default country
    if default_country.upper() == "US":
        return f"+1{digits}"
    return f"+92{digits.lstrip('0')}"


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
