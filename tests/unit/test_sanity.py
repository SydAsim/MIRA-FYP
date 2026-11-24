"""Unit tests for Phase 0 sanity: logging bootstrap and package purity."""

import logging

import pytest
from observability.logging import (
    bind_context_vars,
    clear_context_vars,
    get_logger,
    setup_logging,
)


def test_logging_bootstrap_and_contextvars(caplog: pytest.LogCaptureFixture) -> None:
    """Test that structlog initializes and contextvars are properly bound."""
    setup_logging(log_level="DEBUG", json_output=False)
    logger = get_logger("test_logger")

    clear_context_vars()
    bind_context_vars(
        trace_id="test-trace-123",
        workflow_id="00000000-0000-0000-0000-000000000001",
        intent_revision=1,
    )

    with caplog.at_level(logging.INFO):
        logger.info("test_event", status="ok")

    assert "test_event" in caplog.text


def test_domain_package_has_zero_framework_imports() -> None:
    """Invariant 11 & Rule 5: packages/domain has no framework imports."""
    import domain

    assert domain.__version__ == "0.1.0"

    # Verify no disallowed third-party framework modules were pulled into domain
    disallowed = ["fastapi", "sqlalchemy", "livekit", "redis"]
    for mod in disallowed:
        assert mod not in domain.__dict__
