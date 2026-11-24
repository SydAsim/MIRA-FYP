"""Voice worker service entry point with HTTP health check."""

import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from observability.logging import get_logger, setup_logging

logger = get_logger("voice_worker")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, Any]:
    setup_logging(log_level=os.getenv("LOG_LEVEL", "INFO"))
    logger.info("voice_worker_starting", port=int(os.getenv("VOICE_WORKER_PORT", "8001")))
    yield
    logger.info("voice_worker_stopping")


app = FastAPI(
    title="Commit-Aware Voice Agent - Voice Worker",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/healthz")
async def healthz() -> JSONResponse:
    """Voice worker health check endpoint."""
    return JSONResponse(
        status_code=200,
        content={
            "status": "ok",
            "service": "voice_worker",
            "version": "0.1.0",
        },
    )


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("VOICE_WORKER_PORT", "8001"))
    uvicorn.run("voice_worker.main:app", host="0.0.0.0", port=port, reload=False)
