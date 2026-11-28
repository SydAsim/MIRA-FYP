import pytest
from voice_worker.adapters.gemini_live import (
    build_mira_greeting,
    build_mira_system_instruction,
)


def test_builds_rental_receptionist_greeting_and_intake_instructions() -> None:
    prompt = build_mira_system_instruction(
        business_name="Oakwood Homes",
        resident_profile={
            "name": "Amina Khan",
            "unit_number": "4B",
            "profile_complete": True,
        },
        active_appointments=[
            {
                "service_type": "PLUMBING",
                "slot_start": "2026-11-29T10:00:00+00:00",
                "slot_end": "2026-11-29T10:30:00+00:00",
                "status": "CONFIRMED",
            }
        ],
    )

    assert "application sends one opening greeting" in prompt
    assert "repeat or clarify a question or detail" in prompt
    assert "ask for one item at a time" in prompt
    assert "never choose by list order or guess from an ambiguous reference" in prompt
    assert "ClaimPermit" in prompt
    assert "VERIFICATION_DELAYED" in prompt
    assert "Never promise to call back or report an outcome later" in prompt
    assert '"unit": "4B"' in prompt
    assert '"service_type": "PLUMBING"' in prompt


def test_greeting_personalizes_returning_resident_and_welcomes_new_caller() -> None:
    returning = build_mira_greeting(
        "Oakwood Homes",
        {"name": "Asim Khan", "profile_complete": True},
    )
    new_caller = build_mira_greeting(
        "Oakwood Homes",
        {"name": "Unknown Caller", "profile_complete": False},
    )

    assert returning == (
        "Hello Asim, thank you for calling Oakwood Homes, this is MIRA. How can I help you today?"
    )
    assert new_caller == (
        "Hello, thank you for calling Oakwood Homes, this is MIRA. How can I help you today?"
    )


def test_rejects_personas_outside_the_residential_scope() -> None:
    with pytest.raises(ValueError, match="Only the rental_property"):
        build_mira_system_instruction(persona="dental_clinic")
