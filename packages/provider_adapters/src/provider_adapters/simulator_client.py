"""Asynchronous HTTP adapter connecting to the Provider Simulator."""

from datetime import datetime
from typing import Any
from uuid import UUID

import httpx
from domain.enums import EffectKnowledge

from .interface import (
    ProviderAdapterInterface,
    ProviderDispatchResult,
    ProviderStatusResult,
)


class SimulatorHTTPAdapter(ProviderAdapterInterface):
    """Deterministic HTTP adapter connecting to research/provider_simulator."""

    def __init__(
        self,
        base_url: str = "http://localhost:8010",
        client: httpx.AsyncClient | None = None,
        timeout_seconds: float = 5.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._client = client
        self.timeout_seconds = timeout_seconds

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is not None:
            return self._client
        return httpx.AsyncClient(base_url=self.base_url, timeout=self.timeout_seconds)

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
    ) -> ProviderDispatchResult:
        payload = {
            "idempotency_key": idempotency_key,
            "resident_id": str(resident_id),
            "contractor_id": str(contractor_id),
            "slot_start": slot_start.isoformat(),
            "slot_end": slot_end.isoformat(),
            "service_type": service_type,
        }
        clinic_metadata = {
            "clinic_doctor": clinic_doctor,
            "patient_name": patient_name,
            "clinic_intent": clinic_intent,
            "call_id": call_id,
        }
        payload.update(
            {key: value for key, value in clinic_metadata.items() if value is not None}
        )
        client = await self._get_client()
        try:
            res = await client.post(
                f"{self.base_url}/api/v1/appointments",
                json=payload,
                timeout=self.timeout_seconds,
            )
            if res.status_code == 200:
                data: dict[str, Any] = res.json()
                return ProviderDispatchResult(
                    status="SUCCESS",
                    effect_knowledge=EffectKnowledge.PRESENT,
                    external_id=UUID(data["appointment_id"]),
                    payload=data,
                )
            if res.status_code == 409:
                return ProviderDispatchResult(
                    status="CONFLICT",
                    effect_knowledge=EffectKnowledge.ABSENT,
                    external_id=None,
                    payload={"detail": res.text},
                    error_message="Slot conflict",
                )
            if res.status_code in (504, 503):
                return ProviderDispatchResult(
                    status="TIMEOUT",
                    effect_knowledge=EffectKnowledge.UNKNOWN,
                    external_id=None,
                    payload={"detail": res.text},
                    error_message=f"Gateway timeout: {res.text}",
                )
            return ProviderDispatchResult(
                status="ERROR",
                effect_knowledge=EffectKnowledge.UNKNOWN,
                external_id=None,
                payload={"detail": res.text},
                error_message=f"HTTP {res.status_code}",
            )
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            return ProviderDispatchResult(
                status="TIMEOUT",
                effect_knowledge=EffectKnowledge.UNKNOWN,
                external_id=None,
                payload={},
                error_message=str(exc),
            )

    async def dispatch_reschedule(
        self,
        idempotency_key: str,
        resident_id: UUID,
        external_id: UUID,
        new_start: datetime,
        new_end: datetime,
    ) -> ProviderDispatchResult:
        payload = {
            "idempotency_key": idempotency_key,
            "resident_id": str(resident_id),
            "new_start": new_start.isoformat(),
            "new_end": new_end.isoformat(),
        }
        client = await self._get_client()
        try:
            res = await client.post(
                f"{self.base_url}/api/v1/appointments/{external_id}/reschedule",
                json=payload,
                timeout=self.timeout_seconds,
            )
            if res.status_code == 200:
                data: dict[str, Any] = res.json()
                return ProviderDispatchResult(
                    status="SUCCESS",
                    effect_knowledge=EffectKnowledge.PRESENT,
                    external_id=external_id,
                    payload=data,
                )
            return ProviderDispatchResult(
                status="ERROR",
                effect_knowledge=EffectKnowledge.UNKNOWN,
                external_id=external_id,
                payload={"detail": res.text},
                error_message=res.text,
            )
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            return ProviderDispatchResult(
                status="TIMEOUT",
                effect_knowledge=EffectKnowledge.UNKNOWN,
                external_id=external_id,
                payload={},
                error_message=str(exc),
            )

    async def dispatch_cancel(
        self,
        idempotency_key: str,
        resident_id: UUID,
        external_id: UUID,
    ) -> ProviderDispatchResult:
        payload = {"idempotency_key": idempotency_key, "resident_id": str(resident_id)}
        client = await self._get_client()
        try:
            res = await client.post(
                f"{self.base_url}/api/v1/appointments/{external_id}/cancel",
                json=payload,
                timeout=self.timeout_seconds,
            )
            if res.status_code == 200:
                data: dict[str, Any] = res.json()
                return ProviderDispatchResult(
                    status="SUCCESS",
                    effect_knowledge=EffectKnowledge.PRESENT,
                    external_id=external_id,
                    payload=data,
                )
            return ProviderDispatchResult(
                status="ERROR",
                effect_knowledge=EffectKnowledge.UNKNOWN,
                external_id=external_id,
                payload={"detail": res.text},
                error_message=res.text,
            )
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            return ProviderDispatchResult(
                status="TIMEOUT",
                effect_knowledge=EffectKnowledge.UNKNOWN,
                external_id=external_id,
                payload={},
                error_message=str(exc),
            )

    async def lookup_by_idempotency(
        self,
        idempotency_key: str,
    ) -> ProviderStatusResult:
        client = await self._get_client()
        try:
            res = await client.get(
                f"{self.base_url}/api/v1/appointments/by-idempotency/{idempotency_key}",
                timeout=self.timeout_seconds,
            )
            if res.status_code == 200:
                data = res.json()
                return ProviderStatusResult(
                    found=True,
                    status=data["status"],
                    contractor_id=UUID(data["contractor_id"]),
                    slot_start=datetime.fromisoformat(data["slot_start"]),
                    slot_end=datetime.fromisoformat(data["slot_end"]),
                    version=data.get("version"),
                    external_id=UUID(data["provider_booking_id"]),
                    resident_id=UUID(data["resident_id"]),
                )
            if res.status_code == 404:
                return ProviderStatusResult(
                    found=False,
                    status=None,
                    contractor_id=None,
                    slot_start=None,
                    slot_end=None,
                    version=None,
                )
            return ProviderStatusResult(
                found=False,
                status=None,
                contractor_id=None,
                slot_start=None,
                slot_end=None,
                version=None,
                error_message=res.text,
            )
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            return ProviderStatusResult(
                found=False,
                status=None,
                contractor_id=None,
                slot_start=None,
                slot_end=None,
                version=None,
                error_message=str(exc),
            )

    async def lookup_appointment(
        self,
        external_id: UUID,
    ) -> ProviderStatusResult:
        client = await self._get_client()
        try:
            res = await client.get(
                f"{self.base_url}/api/v1/appointments/{external_id}",
                timeout=self.timeout_seconds,
            )
            if res.status_code == 200:
                data = res.json()
                return ProviderStatusResult(
                    found=True,
                    status=data["status"],
                    contractor_id=UUID(data["contractor_id"]),
                    slot_start=datetime.fromisoformat(data["slot_start"]),
                    slot_end=datetime.fromisoformat(data["slot_end"]),
                    version=data.get("version"),
                    external_id=UUID(data["provider_booking_id"]),
                    resident_id=UUID(data["resident_id"]),
                )
            if res.status_code == 404:
                return ProviderStatusResult(
                    found=False,
                    status=None,
                    contractor_id=None,
                    slot_start=None,
                    slot_end=None,
                    version=None,
                )
            return ProviderStatusResult(
                found=False,
                status=None,
                contractor_id=None,
                slot_start=None,
                slot_end=None,
                version=None,
                error_message=res.text,
            )
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            return ProviderStatusResult(
                found=False,
                status=None,
                contractor_id=None,
                slot_start=None,
                slot_end=None,
                version=None,
                error_message=str(exc),
            )

    async def lookup_by_resident(self, resident_id: UUID) -> list[ProviderStatusResult]:
        client = await self._get_client()
        try:
            res = await client.get(
                f"{self.base_url}/api/v1/appointments/by-resident/{resident_id}",
                timeout=self.timeout_seconds,
            )
            res.raise_for_status()
            return [
                ProviderStatusResult(
                    found=True,
                    status=data["status"],
                    contractor_id=UUID(data["contractor_id"]),
                    slot_start=datetime.fromisoformat(data["slot_start"]),
                    slot_end=datetime.fromisoformat(data["slot_end"]),
                    version=data.get("version"),
                    external_id=UUID(data["provider_booking_id"]),
                    resident_id=UUID(data["resident_id"]),
                )
                for data in res.json()
            ]
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            raise RuntimeError(f"Provider resident lookup failed: {exc}") from exc
