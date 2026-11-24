"""Structured logging and OpenTelemetry bootstrap for MIRA."""

from .logging import (
    bind_context_vars,
    clear_context_vars,
    get_logger,
    setup_logging,
)

__all__ = [
    "bind_context_vars",
    "clear_context_vars",
    "get_logger",
    "setup_logging",
]
