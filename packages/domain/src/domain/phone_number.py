"""Pure phone-number normalization shared by telephony adapters."""

from __future__ import annotations

import re


def normalize_e164_phone(phone: str | None, default_country: str = "PK") -> str | None:
    """Normalize caller phone numbers into international E.164 form."""
    if not phone:
        return None

    cleaned = phone.strip()
    if not cleaned:
        return None

    if cleaned.startswith("+"):
        digits = re.sub(r"\D", "", cleaned[1:])
        return f"+{digits}" if digits else None

    if cleaned.startswith("00"):
        digits = re.sub(r"\D", "", cleaned[2:])
        return f"+{digits}" if digits else None

    digits = re.sub(r"\D", "", cleaned)
    if not digits:
        return None

    if len(digits) == 11 and digits.startswith("1"):
        return f"+{digits}"
    if len(digits) == 10 and default_country.upper() == "US":
        return f"+1{digits}"

    if digits.startswith("091"):
        return f"+9291{digits[3:]}"
    if digits.startswith("91") and len(digits) == 9:
        return f"+92{digits}"

    if digits.startswith("03") and len(digits) == 11:
        return f"+92{digits[1:]}"
    if digits.startswith("3") and len(digits) == 10:
        return f"+92{digits}"

    if digits.startswith("92") and len(digits) in (11, 12):
        return f"+{digits}"

    if default_country.upper() == "US":
        return f"+1{digits}"
    return f"+92{digits.lstrip('0')}"
