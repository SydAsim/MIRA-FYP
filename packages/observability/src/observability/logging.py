"""Structured logging bootstrap with UTC ISO timestamps and correlation contexts."""

import logging
import sys
from datetime import UTC, datetime
from typing import Any, cast

import structlog
from structlog.types import EventDict, WrappedLogger


def add_utc_timestamp(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
    """Add ISO-8601 UTC timestamp."""
    event_dict["timestamp"] = datetime.now(UTC).isoformat()
    return event_dict


def setup_logging(log_level: str = "INFO", json_output: bool = True) -> None:
    """Configure structlog and standard library logging for MIRA."""
    level = getattr(logging, log_level.upper(), logging.INFO)

    # Base processors common to all logging outputs
    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        add_utc_timestamp,
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    if json_output:
        shared_processors.append(structlog.processors.JSONRenderer())
    else:
        shared_processors.append(structlog.dev.ConsoleRenderer())

    structlog.configure(
        processors=shared_processors,
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    # Route standard library logs through structlog
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=level,
    )


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """Return a configured bound structlog logger."""
    return cast(structlog.stdlib.BoundLogger, structlog.get_logger(name))


def bind_context_vars(**kwargs: Any) -> None:
    """Bind correlation identifiers into current async context.

    Expected standard keys:
    - trace_id
    - call_id
    - workflow_id
    - intent_revision
    - operation_id
    - attempt_id
    - receipt_id
    - claim_permit_id
    - audio_segment_id
    - repair_obligation_id
    """
    structlog.contextvars.bind_contextvars(**kwargs)


def clear_context_vars() -> None:
    """Clear all correlation identifiers from current context."""
    structlog.contextvars.clear_contextvars()
