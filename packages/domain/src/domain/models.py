"""Pure domain models for MIRA.

ZERO external framework imports.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from .enums import (
    Applicability,
    AppointmentStatus,
    EffectKnowledge,
    EvidenceSource,
    IntentChangeCategory,
    IntentType,
    OperationType,
    ProcessingPhase,
    SpeechEligibility,
    TicketCategory,
    TicketPriority,
    TicketStatus,
    VerificationResult,
)


@dataclass(frozen=True)
class Workflow:
    """Core workflow aggregate representing an active conversational maintenance request."""

    id: UUID
    call_session_id: UUID
    resident_id: UUID
    current_revision: int
    version: int  # row lock_version
    status: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class IntentRevision:
    """Monotonic immutable intent revision committed in PostgreSQL."""

    id: UUID
    workflow_id: UUID
    revision_no: int
    intent_type: IntentType
    change_category: IntentChangeCategory
    parameters: dict[str, Any]
    source_utterance_id: UUID | None
    created_at: datetime


@dataclass(frozen=True)
class Operation:
    """Execution unit evaluating external side effects with 4 orthogonal dimensions."""

    id: UUID
    workflow_id: UUID
    intent_revision: int
    idempotency_key: str
    request_hash: str
    operation_type: OperationType
    processing_phase: ProcessingPhase
    effect_knowledge: EffectKnowledge
    applicability: Applicability
    speech_eligibility: SpeechEligibility
    reconciliation_required: bool
    lock_version: int
    dispatch_recorded_at: datetime | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class MaintenanceTicket:
    """Synthetic maintenance ticket record."""

    id: UUID
    resident_id: UUID
    property_id: UUID
    category: TicketCategory
    priority: TicketPriority
    title: str
    description: str
    status: TicketStatus
    lock_version: int
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class Appointment:
    """Maintenance appointment slot with GiST non-overlapping constraint invariants."""

    id: UUID
    ticket_id: UUID
    resident_id: UUID
    contractor_id: UUID
    slot_start: datetime  # UTC timestamptz
    slot_end: datetime  # UTC timestamptz
    iana_timezone: str  # e.g. "Asia/Karachi"
    status: AppointmentStatus
    lock_version: int
    created_at: datetime
    updated_at: datetime

    def __post_init__(self) -> None:
        if self.slot_end <= self.slot_start:
            raise ValueError("slot_end must be strictly greater than slot_start")


@dataclass(frozen=True)
class EvidenceItem:
    """Individual evidence fact supporting a verification receipt."""

    id: UUID
    receipt_id: UUID
    predicate_type: str
    query_hash: str
    source_version: int
    observed_state: dict[str, Any]
    created_at: datetime


@dataclass(frozen=True)
class VerificationReceipt:
    """Three-valued verification receipt binding observed evidence to revision."""

    id: UUID
    workflow_id: UUID
    operation_id: UUID
    intent_revision: int
    result: VerificationResult
    observed_resource_version: int
    evidence_source: EvidenceSource
    valid_from: datetime
    valid_until: datetime
    invalidated_at: datetime | None
    created_at: datetime
    evidence_items: tuple[EvidenceItem, ...] = field(default_factory=tuple)
