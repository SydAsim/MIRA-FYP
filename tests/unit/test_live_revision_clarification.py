from typing import cast
from uuid import uuid4

import asyncpg
import pytest
from api_controller.main import handle_accept_revision
from fastapi.responses import JSONResponse


@pytest.mark.asyncio
async def test_partial_live_booking_time_returns_clarification_without_http_error() -> None:
    response = await handle_accept_revision(
        str(uuid4()),
        {
            "expected_intent_revision": 0,
            "intent_type": "BOOK_APPOINTMENT",
            "parameters": {
                "slot_start": "tomorrow",
                "category": "PLUMBING",
            },
        },
        cast(asyncpg.Connection, object()),
    )

    assert isinstance(response, JSONResponse)
    assert response.status_code == 200
    assert response.body is not None
    assert b'"status":"NEEDS_CLARIFICATION"' in response.body
    assert b'"preferred_time"' in response.body
