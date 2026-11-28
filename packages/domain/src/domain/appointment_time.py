"""Deterministic parsing for residential appointment inputs."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_TIME_PATTERN = re.compile(
    r"(?<!\d)(?P<hour>\d{1,2})(?::(?P<minute>[0-5]\d))?\s*"
    r"(?P<period>a\.?m\.?|p\.?m\.?)?(?!\w)",
    re.IGNORECASE,
)
_WEEKDAY_PATTERN = re.compile(
    r"\b(?:(?P<qualifier>next|this)\s+)?"
    r"(?P<weekday>monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
    re.IGNORECASE,
)
_WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}
_PERIOD_HOURS = {"morning": 9, "noon": 12, "afternoon": 13, "evening": 17, "night": 19}
_SERVICE_TYPE_ALIASES = {
    "plumber": "PLUMBING",
    "plumbing": "PLUMBING",
    "electrician": "ELECTRICAL",
    "electrical": "ELECTRICAL",
    "hvac": "HVAC",
    "appliance": "APPLIANCE",
    "appliance_repair": "APPLIANCE",
    "structural": "STRUCTURAL",
    "general_maintenance": "OTHER",
    "maintenance": "OTHER",
    "other": "OTHER",
}


class AppointmentSlotInputError(ValueError):
    """A caller-facing appointment input needs clarification."""

    def __init__(self, missing_fields: tuple[str, ...], message: str) -> None:
        super().__init__(message)
        self.missing_fields = missing_fields


def normalize_residential_service_type(value: str | None) -> str:
    """Map common maintenance descriptions to the database's ticket categories."""
    normalized = re.sub(r"[\s-]+", "_", (value or "").strip().lower()).strip("_")
    try:
        return _SERVICE_TYPE_ALIASES[normalized]
    except KeyError as exc:
        raise ValueError("Unsupported residential maintenance service type") from exc


def normalize_appointment_slot(
    slot_start: str | datetime | None,
    slot_end: str | datetime | None = None,
    *,
    preferred_date: str | None = None,
    preferred_time: str | None = None,
    timezone_name: str = "Asia/Karachi",
    now: datetime | None = None,
    duration_minutes: int = 30,
) -> tuple[datetime, datetime]:
    """Normalize ISO and common relative inputs to aware UTC datetimes."""
    try:
        zone = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError as exc:
        raise AppointmentSlotInputError(
            ("preferred_date", "preferred_time"),
            "Please provide a valid appointment date and time.",
        ) from exc

    current = now or datetime.now(zone)
    current = current.replace(tzinfo=zone) if current.tzinfo is None else current.astimezone(zone)

    start_text = slot_start.strip() if isinstance(slot_start, str) else None
    explicit_start = _parse_datetime(slot_start, zone)
    if explicit_start is not None and not _is_date_only(start_text):
        start = explicit_start
    else:
        date_source = preferred_date or start_text or ""
        time_source = preferred_time or start_text or preferred_date or ""
        local_date = _parse_date(date_source, current.date())
        local_time = _parse_time(time_source)

        if local_time is None:
            raise AppointmentSlotInputError(
                ("preferred_time",), "Please tell me what time works for the appointment."
            )
        if local_date is None:
            local_date = current.date()

        start = datetime.combine(local_date, local_time, tzinfo=zone)

    if start <= current:
        raise AppointmentSlotInputError(
            ("preferred_date",), "Please choose a future appointment date."
        )

    end = _parse_datetime(slot_end, zone)
    if end is None and isinstance(slot_end, str) and slot_end.strip():
        end_time = _parse_time(slot_end)
        if end_time is not None:
            end = datetime.combine(start.astimezone(zone).date(), end_time, tzinfo=zone)
    if end is None:
        if duration_minutes <= 0:
            raise ValueError("Appointment duration must be positive")
        end = start + timedelta(minutes=duration_minutes)
    if end <= start:
        raise AppointmentSlotInputError(
            ("preferred_time",), "Please provide an appointment end time after the start time."
        )

    return start.astimezone(UTC), end.astimezone(UTC)


def _is_date_only(value: str | None) -> bool:
    return bool(value and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value))


def _parse_datetime(value: str | datetime | None, zone: ZoneInfo) -> datetime | None:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and value.strip():
        text = value.strip()
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None

    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=zone)
    return parsed.astimezone(zone)


def _parse_date(value: str, today: date) -> date | None:
    text = value.strip().lower()
    if not text:
        return None

    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        try:
            return date.fromisoformat(text)
        except ValueError as exc:
            raise AppointmentSlotInputError(
                ("preferred_date",), "Please provide a valid appointment date."
            ) from exc

    if text in {"today", "tomorrow"}:
        return today + timedelta(days=1 if text == "tomorrow" else 0)

    weekday_match = _WEEKDAY_PATTERN.search(text)
    if weekday_match:
        weekday = _WEEKDAYS[weekday_match.group("weekday").lower()]
        days_ahead = (weekday - today.weekday()) % 7
        if weekday_match.group("qualifier") == "next" and days_ahead == 0:
            days_ahead = 7
        return today + timedelta(days=days_ahead)

    stripped = _TIME_PATTERN.sub("", text)
    stripped = re.sub(
        r"\b(at|around|in the|the|morning|noon|afternoon|evening|night)\b", "", stripped
    )
    stripped = re.sub(r"\s+", " ", stripped).strip(" ,")
    if stripped in {"", "today"}:
        return today
    if stripped == "tomorrow":
        return today + timedelta(days=1)

    try:
        return date.fromisoformat(stripped)
    except ValueError as exc:
        raise AppointmentSlotInputError(
            ("preferred_date",), "Please provide a date such as tomorrow or next Monday."
        ) from exc


def _parse_time(value: str) -> time | None:
    text = value.strip().lower()
    for period, hour in _PERIOD_HOURS.items():
        if re.search(rf"\b{period}\b", text):
            return time(hour=hour)

    match = _TIME_PATTERN.search(text)
    if not match:
        return None

    hour = int(match.group("hour"))
    minute = int(match.group("minute") or 0)
    period = (match.group("period") or "").replace(".", "").lower()
    if period:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if period == "pm" else 0)
    elif match.group("minute") is None:
        return None
    if not 0 <= hour <= 23:
        return None
    return time(hour=hour, minute=minute)
