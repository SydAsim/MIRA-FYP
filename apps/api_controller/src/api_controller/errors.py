"""RFC 9457 Problem Details error definitions for MIRA."""

from typing import Any


class ProblemDetailError(Exception):
    """RFC 9457 Compliant Problem Details Exception."""

    def __init__(
        self,
        status: int,
        type_: str,
        title: str,
        detail: str,
        instance: str,
        trace_id: str,
        retryable: bool = False,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.type = type_
        self.title = title
        self.detail = detail
        self.instance = instance
        self.trace_id = trace_id
        self.retryable = retryable
        self.extra = extra or {}

    def to_dict(self) -> dict[str, Any]:
        result = {
            "type": self.type,
            "title": self.title,
            "status": self.status,
            "detail": self.detail,
            "instance": self.instance,
            "trace_id": self.trace_id,
            "retryable": self.retryable,
        }
        result.update(self.extra)
        return result


class StaleIntentRevisionConflict(ProblemDetailError):
    """Raised when an operation/command attempts to mutate a superseded or outdated intent revision."""

    def __init__(
        self,
        instance: str,
        trace_id: str,
        expected_revision: int,
        current_revision: int,
    ) -> None:
        super().__init__(
            status=409,
            type_="https://mira.agent/problems/stale-intent-revision",
            title="Stale intent revision",
            detail=f"Expected revision {expected_revision} but revision {current_revision} is current.",
            instance=instance,
            trace_id=trace_id,
            retryable=False,
            extra={"current_revision": current_revision},
        )
        self.current_revision = current_revision


class StaleResourceVersionConflict(ProblemDetailError):
    """Raised when an optimistic concurrency check fails on an aggregate resource version."""

    def __init__(
        self,
        instance: str,
        trace_id: str,
        expected_version: int,
        current_version: int,
    ) -> None:
        super().__init__(
            status=409,
            type_="https://mira.agent/problems/stale-resource-version",
            title="Stale resource version",
            detail=f"Expected resource version {expected_version} but version {current_version} is current.",
            instance=instance,
            trace_id=trace_id,
            retryable=False,
            extra={"current_version": current_version},
        )
        self.current_version = current_version


class IdempotencyConflict(ProblemDetailError):
    """Raised when an idempotency key is reused with a conflicting request hash."""

    def __init__(self, instance: str, trace_id: str, idempotency_key: str) -> None:
        super().__init__(
            status=409,
            type_="https://mira.agent/problems/idempotency-key-mismatch",
            title="Idempotency key payload mismatch",
            detail=f"Idempotency key '{idempotency_key}' was previously used with different request parameters.",
            instance=instance,
            trace_id=trace_id,
            retryable=False,
        )
