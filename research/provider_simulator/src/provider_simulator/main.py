"""Provider simulator service entry point with HTTP health check."""

import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from observability.logging import get_logger, setup_logging

logger = get_logger("provider_simulator")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, Any]:
    setup_logging(log_level=os.getenv("LOG_LEVEL", "INFO"))
    logger.info(
        "provider_simulator_starting", port=int(os.getenv("PROVIDER_SIMULATOR_PORT", "8010"))
    )
    yield
    logger.info("provider_simulator_stopping")


app = FastAPI(
    title="Commit-Aware Voice Agent - Provider Simulator",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/healthz")
async def healthz() -> JSONResponse:
    """Provider simulator health check endpoint."""
    return JSONResponse(
        status_code=200,
        content={
            "status": "ok",
            "service": "provider_simulator",
            "version": "0.1.0",
        },
    )


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PROVIDER_SIMULATOR_PORT", "8010"))
    uvicorn.run("provider_simulator.main:app", host="0.0.0.0", port=port, reload=False)
