"""Pure domain models, enums, state machines, and invariants for MIRA.

This package contains ZERO framework imports (no FastAPI, SQLAlchemy, LiveKit, Redis, or LLM SDKs).
"""

from .enums import (
    Applicability,
    AppointmentStatus,
    ClaimPermitState,
    ClaimType,
    EffectKnowledge,
    EvidenceSource,
    HandoffStatus,
    IntentChangeCategory,
    IntentType,
    OperationType,
    OutboxDestination,
    PlaybackEventType,
    ProcessingPhase,
    SpeechEligibility,
    TicketCategory,
    TicketPriority,
    TicketStatus,
    VerificationResult,
)
from .models import (
    Appointment,
    EvidenceItem,
    IntentRevision,
    MaintenanceTicket,
    Operation,
    VerificationReceipt,
    Workflow,
)
from .state_machines import (
    can_transition_effect_knowledge,
    can_transition_processing_phase,
    classify_intent_change,
    validate_operation_transition,
)

__version__ = "0.1.0"

__all__ = [
    "Applicability",
    "Appointment",
    "AppointmentStatus",
    "ClaimPermitState",
    "ClaimType",
    "EffectKnowledge",
    "EvidenceItem",
    "EvidenceSource",
    "HandoffStatus",
    "IntentChangeCategory",
    "IntentRevision",
    "IntentType",
    "MaintenanceTicket",
    "Operation",
    "OperationType",
    "OutboxDestination",
    "PlaybackEventType",
    "ProcessingPhase",
    "SpeechEligibility",
    "TicketCategory",
    "TicketPriority",
    "TicketStatus",
    "VerificationReceipt",
    "VerificationResult",
    "Workflow",
    "can_transition_effect_knowledge",
    "can_transition_processing_phase",
    "classify_intent_change",
    "validate_operation_transition",
]
