"""Pure domain enumeration types for MIRA.

ZERO external framework imports.
"""

from enum import StrEnum


class ProcessingPhase(StrEnum):
    """Execution lifecycle phase of an operation."""

    DRAFT = "DRAFT"
    READY = "READY"
    DISPATCH_RECORDED = "DISPATCH_RECORDED"
    RESPONSE_RECEIVED = "RESPONSE_RECEIVED"
    VERIFYING = "VERIFYING"
    RECONCILING = "RECONCILING"
    COMPENSATING = "COMPENSATING"
    TERMINAL = "TERMINAL"


class EffectKnowledge(StrEnum):
    """Knowledge of external side-effect state."""

    NOT_ATTEMPTED = "NOT_ATTEMPTED"
    ABSENT = "ABSENT"
    PRESENT = "PRESENT"
    PARTIAL = "PARTIAL"
    UNKNOWN = "UNKNOWN"
    COMPENSATED = "COMPENSATED"


class Applicability(StrEnum):
    """Applicability of an operation relative to the workflow's current intent revision."""

    CURRENT = "CURRENT"
    SUPERSEDED = "SUPERSEDED"
    REUSABLE = "REUSABLE"
    INCOMPATIBLE = "INCOMPATIBLE"


class SpeechEligibility(StrEnum):
    """Permitted speech level authorized for an operation."""

    BLOCKED = "BLOCKED"
    PROGRESS_ONLY = "PROGRESS_ONLY"
    CLAIM_PERMITTED = "CLAIM_PERMITTED"
    REPAIR_REQUIRED = "REPAIR_REQUIRED"


class IntentChangeCategory(StrEnum):
    """Semantic classification of an intent revision relative to previous revisions."""

    INITIAL = "INITIAL"
    PARAMETER_CORRECTION = "PARAMETER_CORRECTION"
    REPLACEMENT = "REPLACEMENT"
    RETRACTION = "RETRACTION"
    ADDITIVE_COMPATIBLE = "ADDITIVE_COMPATIBLE"
    CONFLICTING_CHANGE = "CONFLICTING_CHANGE"
    UNRELATED = "UNRELATED"


class IntentType(StrEnum):
    """Recognized intent types in residential maintenance domain."""

    BOOK_APPOINTMENT = "BOOK_APPOINTMENT"
    RESCHEDULE_APPOINTMENT = "RESCHEDULE_APPOINTMENT"
    CANCEL_APPOINTMENT = "CANCEL_APPOINTMENT"
    CHECK_STATUS = "CHECK_STATUS"
    GENERAL_INQUIRY = "GENERAL_INQUIRY"


class OperationType(StrEnum):
    """Types of executable operations."""

    CREATE_APPOINTMENT = "CREATE_APPOINTMENT"
    RESCHEDULE_APPOINTMENT = "RESCHEDULE_APPOINTMENT"
    CANCEL_APPOINTMENT = "CANCEL_APPOINTMENT"
    COMPENSATE_OPERATION = "COMPENSATE_OPERATION"


class AppointmentStatus(StrEnum):
    """Status of a maintenance appointment slot."""

    HELD = "HELD"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"
    RESCHEDULED = "RESCHEDULED"
    COMPENSATED = "COMPENSATED"


class TicketStatus(StrEnum):
    """Status of a maintenance ticket."""

    OPEN = "OPEN"
    SCHEDULED = "SCHEDULED"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"


class TicketPriority(StrEnum):
    """Priority level of a maintenance ticket."""

    LOW = "LOW"
    STANDARD = "STANDARD"
    URGENT = "URGENT"


class TicketCategory(StrEnum):
    """Maintenance trade categories."""

    PLUMBING = "PLUMBING"
    ELECTRICAL = "ELECTRICAL"
    HVAC = "HVAC"
    APPLIANCE = "APPLIANCE"
    STRUCTURAL = "STRUCTURAL"
    OTHER = "OTHER"


class VerificationResult(StrEnum):
    """Three-valued verification receipt outcome."""

    SATISFIED = "SATISFIED"
    VIOLATED = "VIOLATED"
    UNKNOWN = "UNKNOWN"


class EvidenceSource(StrEnum):
    """Origin of authoritative verification evidence."""

    AUTHORITATIVE_DB = "AUTHORITATIVE_DB"
    PROVIDER_API = "PROVIDER_API"
    PROVIDER_RECONCILIATION = "PROVIDER_RECONCILIATION"


class ClaimType(StrEnum):
    """Semantic claim types for spoken assertions."""

    APPOINTMENT_CONFIRMATION = "APPOINTMENT_CONFIRMATION"
    APPOINTMENT_RESCHEDULED = "APPOINTMENT_RESCHEDULED"
    APPOINTMENT_CANCELLED = "APPOINTMENT_CANCELLED"
    PROGRESS_UPDATE = "PROGRESS_UPDATE"
    UNCERTAINTY_DISCLOSURE = "UNCERTAINTY_DISCLOSURE"


class ClaimPermitState(StrEnum):
    """Lifecycle state of a claim permit."""

    AUTHORIZED = "AUTHORIZED"
    QUEUED = "QUEUED"
    PUBLISHED = "PUBLISHED"
    CONSUMED = "CONSUMED"
    INVALIDATED = "INVALIDATED"


class PlaybackEventType(StrEnum):
    """Client playback acknowledgement event types."""

    QUEUED = "QUEUED"
    STARTED = "STARTED"
    PARTLY_PLAYED = "PARTLY_PLAYED"
    COMPLETED = "COMPLETED"
    INTERRUPTED = "INTERRUPTED"


class HandoffStatus(StrEnum):
    """Status of human handoff escalation."""

    PENDING = "PENDING"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    RESOLVED = "RESOLVED"


class OutboxDestination(StrEnum):
    """Reliable outbox event publication destinations."""

    INTERNAL_TIMELINE = "internal_timeline"
    LIVEKIT_FANOUT = "livekit_fanout"
    ANALYTICS = "analytics"
