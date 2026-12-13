"""Deterministic versioned outcome speech templates (voice-and-livekit/SKILL.md Section 3).

ZERO framework or LLM SDK imports.
"""

from enum import StrEnum


class SpeechTemplateId(StrEnum):
    """Versioned deterministic speech template identifiers."""

    PROGRESS_V1 = "PROGRESS_V1"
    PROGRESS_UR_V1 = "PROGRESS_UR_V1"
    PROGRESS_ROMAN_UR_V1 = "PROGRESS_ROMAN_UR_V1"
    PROGRESS_PS_V1 = "PROGRESS_PS_V1"
    UNKNOWN_V1 = "UNKNOWN_V1"
    UNKNOWN_UR_V1 = "UNKNOWN_UR_V1"
    UNKNOWN_ROMAN_UR_V1 = "UNKNOWN_ROMAN_UR_V1"
    UNKNOWN_PS_V1 = "UNKNOWN_PS_V1"
    SATISFIED_V1 = "SATISFIED_V1"
    SATISFIED_UR_V1 = "SATISFIED_UR_V1"
    SATISFIED_ROMAN_UR_V1 = "SATISFIED_ROMAN_UR_V1"
    SATISFIED_PS_V1 = "SATISFIED_PS_V1"
    RESCHEDULED_V1 = "RESCHEDULED_V1"
    RESCHEDULED_UR_V1 = "RESCHEDULED_UR_V1"
    RESCHEDULED_ROMAN_UR_V1 = "RESCHEDULED_ROMAN_UR_V1"
    RESCHEDULED_PS_V1 = "RESCHEDULED_PS_V1"
    CANCELLED_V1 = "CANCELLED_V1"
    CANCELLED_UR_V1 = "CANCELLED_UR_V1"
    CANCELLED_ROMAN_UR_V1 = "CANCELLED_ROMAN_UR_V1"
    CANCELLED_PS_V1 = "CANCELLED_PS_V1"
    COMPENSATED_V1 = "COMPENSATED_V1"
    COMPENSATED_UR_V1 = "COMPENSATED_UR_V1"
    COMPENSATED_ROMAN_UR_V1 = "COMPENSATED_ROMAN_UR_V1"
    COMPENSATED_PS_V1 = "COMPENSATED_PS_V1"
    ESCALATED_V1 = "ESCALATED_V1"
    ESCALATED_PS_V1 = "ESCALATED_PS_V1"


TEMPLATES: dict[SpeechTemplateId, str] = {
    SpeechTemplateId.PROGRESS_V1: "I am still checking the appointment. It is not confirmed yet.",
    SpeechTemplateId.PROGRESS_UR_V1: "جی، میں ابھی اپائنٹمنٹ چیک کر رہی ہوں۔ ابھی کنفرم نہیں ہوئی۔",
    SpeechTemplateId.PROGRESS_ROMAN_UR_V1: (
        "Ji, main abhi appointment check kar rahi hoon. Abhi confirm nahi hui."
    ),
    SpeechTemplateId.PROGRESS_PS_V1: ("زه لا هم د اپائنټمنټ غوښتنه ګورم؛ دا لا تایید شوې نه ده."),
    SpeechTemplateId.UNKNOWN_V1: (
        "I cannot yet determine whether the earlier request completed. I am continuing to check."
    ),
    SpeechTemplateId.UNKNOWN_UR_V1: (
        "ابھی پہلے والی درخواست کا نتیجہ معلوم نہیں ہو سکا۔ میں چیک جاری رکھے ہوئے ہوں۔"
    ),
    SpeechTemplateId.UNKNOWN_ROMAN_UR_V1: (
        "Abhi pehli request ka nateeja maloom nahi hua. Main check jari rakh rahi hoon."
    ),
    SpeechTemplateId.UNKNOWN_PS_V1: (
        "زه لا نه شم معلومولای چې مخکینۍ غوښتنه بشپړه شوې که نه. زه یې لا هم ګورم."
    ),
    SpeechTemplateId.SATISFIED_V1: (
        "Your {service_type} appointment is confirmed for {local_time} "
        "on {local_date} in {iana_timezone}."
    ),
    SpeechTemplateId.SATISFIED_UR_V1: (
        "آپ کی {service_type} اپائنٹمنٹ {local_date} کو {local_time} پر کنفرم ہے۔"
    ),
    SpeechTemplateId.SATISFIED_ROMAN_UR_V1: (
        "Aap ki {service_type} appointment {local_date} ko {local_time} par confirm hai."
    ),
    SpeechTemplateId.SATISFIED_PS_V1: (
        "ستاسو د {service_type} اپائنټمنټ د {local_date} په ورځ د {local_time} لپاره تایید شوه."
    ),
    SpeechTemplateId.RESCHEDULED_V1: (
        "Your appointment has been rescheduled for {local_time} on {local_date} in {iana_timezone}."
    ),
    SpeechTemplateId.RESCHEDULED_UR_V1: (
        "آپ کی اپائنٹمنٹ {local_date} کو {local_time} پر دوبارہ طے ہو گئی ہے۔"
    ),
    SpeechTemplateId.RESCHEDULED_ROMAN_UR_V1: (
        "Aap ki appointment {local_date} ko {local_time} par dobara tay ho gayi hai."
    ),
    SpeechTemplateId.RESCHEDULED_PS_V1: (
        "ستاسو اپائنټمنټ د {local_date} په ورځ د {local_time} لپاره بیا وټاکل شوه."
    ),
    SpeechTemplateId.CANCELLED_V1: "Your appointment has been cancelled.",
    SpeechTemplateId.CANCELLED_UR_V1: "آپ کی اپائنٹمنٹ منسوخ ہو گئی ہے۔",
    SpeechTemplateId.CANCELLED_ROMAN_UR_V1: "Aap ki appointment cancel ho gayi hai.",
    SpeechTemplateId.CANCELLED_PS_V1: "ستاسو اپائنټمنټ لغوه شوه.",
    SpeechTemplateId.COMPENSATED_V1: (
        "The earlier {old_local_time} booking was cancelled and the {new_local_time} "
        "appointment is confirmed."
    ),
    SpeechTemplateId.COMPENSATED_UR_V1: (
        "پہلی {old_local_time} والی بکنگ منسوخ ہو گئی ہے اور نئی اپائنٹمنٹ "
        "{new_local_time} پر کنفرم ہے۔"
    ),
    SpeechTemplateId.COMPENSATED_ROMAN_UR_V1: (
        "Pehli {old_local_time} wali booking cancel ho gayi hai aur nayi appointment "
        "{new_local_time} par confirm hai."
    ),
    SpeechTemplateId.COMPENSATED_PS_V1: (
        "پخوانۍ بکینګ د {old_local_time} په وخت کې لغوه شوه، او نوې اپائنټمنټ "
        "د {new_local_time} لپاره تایید شوه."
    ),
    SpeechTemplateId.ESCALATED_V1: (
        "I could not safely determine the final booking state. "
        "I created a handoff with the unresolved operation details."
    ),
    SpeechTemplateId.ESCALATED_PS_V1: (
        "زه د بکینګ وروستی حالت په خوندي ډول نه شم معلومولای. "
        "ما د نه حل شوې غوښتنې جزیات د کارکوونکي د پاملرنې لپاره ثبت کړي دي."
    ),
}

REQUIRED_VARIABLES: dict[SpeechTemplateId, tuple[str, ...]] = {
    SpeechTemplateId.PROGRESS_V1: (),
    SpeechTemplateId.PROGRESS_UR_V1: (),
    SpeechTemplateId.PROGRESS_ROMAN_UR_V1: (),
    SpeechTemplateId.PROGRESS_PS_V1: (),
    SpeechTemplateId.UNKNOWN_V1: (),
    SpeechTemplateId.UNKNOWN_UR_V1: (),
    SpeechTemplateId.UNKNOWN_ROMAN_UR_V1: (),
    SpeechTemplateId.UNKNOWN_PS_V1: (),
    SpeechTemplateId.SATISFIED_V1: ("service_type", "local_time", "local_date", "iana_timezone"),
    SpeechTemplateId.SATISFIED_UR_V1: ("service_type", "local_time", "local_date"),
    SpeechTemplateId.SATISFIED_ROMAN_UR_V1: ("service_type", "local_time", "local_date"),
    SpeechTemplateId.SATISFIED_PS_V1: ("service_type", "local_time", "local_date"),
    SpeechTemplateId.RESCHEDULED_V1: ("local_time", "local_date", "iana_timezone"),
    SpeechTemplateId.RESCHEDULED_UR_V1: ("local_time", "local_date"),
    SpeechTemplateId.RESCHEDULED_ROMAN_UR_V1: ("local_time", "local_date"),
    SpeechTemplateId.RESCHEDULED_PS_V1: ("local_time", "local_date"),
    SpeechTemplateId.CANCELLED_V1: (),
    SpeechTemplateId.CANCELLED_UR_V1: (),
    SpeechTemplateId.CANCELLED_ROMAN_UR_V1: (),
    SpeechTemplateId.CANCELLED_PS_V1: (),
    SpeechTemplateId.COMPENSATED_V1: ("old_local_time", "new_local_time"),
    SpeechTemplateId.COMPENSATED_UR_V1: ("old_local_time", "new_local_time"),
    SpeechTemplateId.COMPENSATED_ROMAN_UR_V1: ("old_local_time", "new_local_time"),
    SpeechTemplateId.COMPENSATED_PS_V1: ("old_local_time", "new_local_time"),
    SpeechTemplateId.ESCALATED_V1: (),
    SpeechTemplateId.ESCALATED_PS_V1: (),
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
