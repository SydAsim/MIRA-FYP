"""FastAPI Controller entry point and health check router."""

import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from observability.logging import get_logger, setup_logging

logger = get_logger("api_controller")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, Any]:
    setup_logging(log_level=os.getenv("LOG_LEVEL", "INFO"))
    logger.info("api_controller_starting", port=int(os.getenv("API_CONTROLLER_PORT", "8000")))
    yield
    logger.info("api_controller_stopping")


app = FastAPI(
    title="Commit-Aware Voice Agent - API Controller",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/healthz")
async def healthz() -> JSONResponse:
    """Service health check endpoint."""
    return JSONResponse(
        status_code=200,
        content={
            "status": "ok",
            "service": "api_controller",
            "version": "0.1.0",
        },
    )


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("API_CONTROLLER_PORT", "8000"))
    uvicorn.run("api_controller.main:app", host="0.0.0.0", port=port, reload=False)
