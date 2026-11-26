"""Deterministic versioned outcome speech templates (voice-and-livekit/SKILL.md Section 3).

ZERO framework or LLM SDK imports.
"""

from enum import StrEnum


class SpeechTemplateId(StrEnum):
    """Versioned deterministic speech template identifiers."""

    PROGRESS_V1 = "PROGRESS_V1"
    UNKNOWN_V1 = "UNKNOWN_V1"
    SATISFIED_V1 = "SATISFIED_V1"
    COMPENSATED_V1 = "COMPENSATED_V1"
    ESCALATED_V1 = "ESCALATED_V1"


TEMPLATES: dict[SpeechTemplateId, str] = {
    SpeechTemplateId.PROGRESS_V1: "I am still checking the appointment. It is not confirmed yet.",
    SpeechTemplateId.UNKNOWN_V1: (
        "I cannot yet determine whether the earlier request completed. I am continuing to check."
    ),
    SpeechTemplateId.SATISFIED_V1: (
        "Your {service_type} appointment is confirmed for {local_time} "
        "on {local_date} in {iana_timezone}."
    ),
    SpeechTemplateId.COMPENSATED_V1: (
        "The earlier {old_local_time} booking was cancelled and the {new_local_time} "
        "appointment is confirmed."
    ),
    SpeechTemplateId.ESCALATED_V1: (
        "I could not safely determine the final booking state. "
        "I created a handoff with the unresolved operation details."
    ),
}

REQUIRED_VARIABLES: dict[SpeechTemplateId, tuple[str, ...]] = {
    SpeechTemplateId.PROGRESS_V1: (),
    SpeechTemplateId.UNKNOWN_V1: (),
    SpeechTemplateId.SATISFIED_V1: ("service_type", "local_time", "local_date", "iana_timezone"),
    SpeechTemplateId.COMPENSATED_V1: ("old_local_time", "new_local_time"),
    SpeechTemplateId.ESCALATED_V1: (),
}


def render_speech_template(
    template_id: SpeechTemplateId | str,
    variables: dict[str, str] | None = None,
) -> str:
    """Render a deterministic speech template with strict variable validation."""
    try:
        tid = SpeechTemplateId(template_id)
    except ValueError as exc:
        raise ValueError(f"Unknown speech template_id: {template_id}") from exc

    template_str = TEMPLATES[tid]
    required = REQUIRED_VARIABLES[tid]
    vars_dict = variables or {}

    missing = [key for key in required if key not in vars_dict or not str(vars_dict[key]).strip()]
    if missing:
        raise ValueError(f"Missing required template variables for {tid}: {missing}")

    return template_str.format(**{k: str(vars_dict[k]) for k in required})
