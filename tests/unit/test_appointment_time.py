from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from domain.appointment_time import (
    AppointmentSlotInputError,
    normalize_appointment_slot,
    normalize_residential_service_type,
)

REFERENCE_NOW = datetime(2026, 11, 28, 8, 0, tzinfo=ZoneInfo("Asia/Karachi"))


@pytest.mark.parametrize(
    ("value", "expected_start"),
    [
        ("3pm", "2026-11-28T10:00:00+00:00"),
        ("tomorrow at 3pm", "2026-11-29T10:00:00+00:00"),
        ("next Monday morning", "2026-11-30T04:00:00+00:00"),
    ],
)
def test_normalizes_relative_appointment_times(value: str, expected_start: str) -> None:
    start, end = normalize_appointment_slot(value, now=REFERENCE_NOW)

    assert start.isoformat() == expected_start
    assert (end - start).total_seconds() == 30 * 60


def test_combines_separate_preferred_date_and_time() -> None:
    start, _ = normalize_appointment_slot(
        "3 pm",
        preferred_date="2026-11-30",
        preferred_time="3 pm",
        now=REFERENCE_NOW,
    )

    assert start.isoformat() == "2026-11-30T10:00:00+00:00"


def test_extracts_time_of_day_from_relative_preferred_date() -> None:
    start, _ = normalize_appointment_slot(
        None,
        preferred_date="next Monday morning",
        now=REFERENCE_NOW,
    )

    assert start.isoformat() == "2026-11-30T04:00:00+00:00"


def test_missing_time_returns_structured_clarification_fields() -> None:
    with pytest.raises(AppointmentSlotInputError) as error:
        normalize_appointment_slot("tomorrow", now=REFERENCE_NOW)

    assert error.value.missing_fields == ("preferred_time",)


@pytest.mark.parametrize(
    ("spoken_service", "ticket_category"),
    [
        ("plumber", "PLUMBING"),
        ("electrician", "ELECTRICAL"),
        ("HVAC", "HVAC"),
        ("appliance repair", "APPLIANCE"),
        ("general maintenance", "OTHER"),
    ],
)
def test_maps_residential_service_phrases(spoken_service: str, ticket_category: str) -> None:
    assert normalize_residential_service_type(spoken_service) == ticket_category


def test_rejects_non_residential_service_types() -> None:
    with pytest.raises(ValueError, match="Unsupported residential maintenance"):
        normalize_residential_service_type("root canal")
