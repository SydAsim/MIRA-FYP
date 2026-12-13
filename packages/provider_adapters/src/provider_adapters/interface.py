"""Provider protocol interface and result types for external booking mutations."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

from domain.enums import EffectKnowledge


@dataclass(frozen=True)
class ProviderDispatchResult:
    """Outcome of an external mutation dispatch attempt."""

    status: str  # "SUCCESS", "CONFLICT", "TIMEOUT", "ERROR"
    effect_knowledge: EffectKnowledge
    external_id: UUID | None
    payload: dict[str, Any]
    error_message: str | None = None


@dataclass(frozen=True)
class ProviderStatusResult:
    """Outcome of a provider status / postcondition query."""

    found: bool
    status: str | None
    contractor_id: UUID | None
    slot_start: datetime | None
    slot_end: datetime | None
    version: int | None
    external_id: UUID | None = None
    resident_id: UUID | None = None
    error_message: str | None = None


class ProviderAdapterInterface(Protocol):
    """Protocol for communicating with external booking systems."""

    async def dispatch_create(
        self,
        idempotency_key: str,
        resident_id: UUID,
        contractor_id: UUID,
        slot_start: datetime,
        slot_end: datetime,
        service_type: str = "PLUMBING",
        clinic_doctor: str | None = None,
        patient_name: str | None = None,
        clinic_intent: str | None = None,
        call_id: str | None = None,
    ) -> ProviderDispatchResult: ...

    async def dispatch_reschedule(
        self,
        idempotency_key: str,
        resident_id: UUID,
        external_id: UUID,
        new_start: datetime,
        new_end: datetime,
    ) -> ProviderDispatchResult: ...

    async def dispatch_cancel(
        self,
        idempotency_key: str,
        resident_id: UUID,
        external_id: UUID,
    ) -> ProviderDispatchResult: ...

    async def lookup_by_resident(self, resident_id: UUID) -> list[ProviderStatusResult]: ...

    async def lookup_by_idempotency(
        self,
        idempotency_key: str,
    ) -> ProviderStatusResult: ...

    async def lookup_appointment(
        self,
        external_id: UUID,
    ) -> ProviderStatusResult: ...
