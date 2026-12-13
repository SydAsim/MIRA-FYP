import pytest
from voice_worker.adapters.gemini_live import (
    build_mira_greeting,
    build_mira_system_instruction,
)


def test_builds_clinic_receptionist_instructions_with_commit_gated_outcomes() -> None:
    prompt = build_mira_system_instruction(
        business_name="MIRA Clinic",
        persona="clinic_receptionist",
        resident_profile={
            "name": "Amina Khan",
            "unit_number": "4B",
            "profile_complete": True,
        },
        clinic_doctors=["Dr. Nadia Raza", "Dr. Tariq Mehmood"],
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
    assert "one item at a time" in prompt
    assert "invoke schedule_appointment" in prompt
    assert "Do not say that an appointment was booked" in prompt
    assert "never choose by list order or guess from an ambiguous reference" in prompt
    assert "ClaimPermit" in prompt
    assert "VERIFICATION_DELAYED" in prompt
    assert "Never promise to call back or report an outcome later" in prompt
    assert "Never provide medical advice" in prompt
    assert "Never ask for symptoms" in prompt
    normalized_prompt = " ".join(prompt.split())
    assert "speaks Pashto, including Roman Pashto, answer in Pashto rather than Urdu" in (
        normalized_prompt
    )
    assert "Dr. Nadia Raza" in prompt
    assert '"unit": "4B"' in prompt
    assert '"service_type": "PLUMBING"' in prompt


def test_greeting_uses_requested_shifa_clinic_wording() -> None:
    greeting = build_mira_greeting(
        "Shifa Outpatient Clinic",
        {"name": "Unknown Caller", "profile_complete": False},
    )

    assert greeting == (
        "Welcome to Shifa Outpatient Clinic. This is MIRA. How can I help you today?"
    )


def test_greeting_can_start_in_pashto_for_phone_call_testing() -> None:
    greeting = build_mira_greeting(
        "Shifa Outpatient Clinic",
        {"name": "Amina Khan", "profile_complete": True},
        language="PASHTO",
    )

    assert greeting == (
        "السلام علیکم Amina، Shifa Outpatient Clinic ته ښه راغلاست. "
        "زه میرا یم، څنګه مرسته درسره کولی شم؟"
    )


def test_rejects_personas_outside_the_clinic_receptionist_scope() -> None:
    with pytest.raises(ValueError, match="Only the clinic_receptionist"):
        build_mira_system_instruction(persona="unrelated_business")
