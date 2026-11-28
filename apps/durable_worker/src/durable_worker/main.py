"""PostgreSQL-backed durable job worker with bounded polling and health checks."""

import asyncio
import os
import socket
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from typing import Any

import asyncpg
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from observability.logging import get_logger, setup_logging
from provider_adapters.simulator_client import SimulatorHTTPAdapter

from .engine import DurableWorkerEngine
from .leasing import lease_next_job

logger = get_logger("durable_worker")

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://mira_user:mira_password@localhost:15432/mira_db",
).replace("+asyncpg", "")
PROVIDER_SIMULATOR_URL = os.getenv("PROVIDER_SIMULATOR_URL", "http://localhost:8010").rstrip("/")
POLL_INTERVAL_SECONDS = max(
    0.01,
    float(os.getenv("DURABLE_WORKER_POLL_INTERVAL_MS", "50")) / 1000,
)


async def _run_worker(
    pool: asyncpg.Pool,
    engine: DurableWorkerEngine,
    stop: asyncio.Event,
) -> None:
    """Lease immediately when work exists and poll idle queues at a bounded interval."""
    lease_owner = f"{socket.gethostname()}:{os.getpid()}"
    while not stop.is_set():
        try:
            async with pool.acquire() as conn:
                job = await lease_next_job(conn, lease_owner)
                if job is not None:
                    await engine.execute_job(conn, job)
                    continue
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("durable_worker_iteration_failed")
            await asyncio.sleep(POLL_INTERVAL_SECONDS)
            continue

        with suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=POLL_INTERVAL_SECONDS)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, Any]:
    setup_logging(log_level=os.getenv("LOG_LEVEL", "INFO"))
    pool = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=5)
    http_client = httpx.AsyncClient(timeout=5.0)
    try:
        response = await http_client.get(f"{PROVIDER_SIMULATOR_URL}/healthz", timeout=0.5)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.warning("provider_simulator_connection_warmup_failed", error=str(exc))
    else:
        logger.info("provider_simulator_connection_warmed")
    adapter = SimulatorHTTPAdapter(
        base_url=PROVIDER_SIMULATOR_URL,
        client=http_client,
    )
    stop = asyncio.Event()
    worker_task = asyncio.create_task(
        _run_worker(pool, DurableWorkerEngine(adapter), stop),
        name="durable-worker-loop",
    )
    app.state.db_pool = pool
    app.state.http_client = http_client
    app.state.worker_task = worker_task
    logger.info(
        "durable_worker_started",
        poll_interval_ms=POLL_INTERVAL_SECONDS * 1000,
        provider_url=PROVIDER_SIMULATOR_URL,
    )
    try:
        yield
    finally:
        stop.set()
        await worker_task
        await http_client.aclose()
        await pool.close()
        logger.info("durable_worker_stopped")


app = FastAPI(
    title="Commit-Aware Voice Agent - Durable Worker",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/healthz")
async def healthz() -> JSONResponse:
    """Readiness check includes database access and an active durable loop."""
    pool: asyncpg.Pool | None = getattr(app.state, "db_pool", None)
    task: asyncio.Task[None] | None = getattr(app.state, "worker_task", None)
    if pool is None or task is None or task.done():
        raise HTTPException(status_code=503, detail="Durable worker is not running")
    try:
        await pool.fetchval("SELECT 1;")
    except Exception as exc:
        logger.error("durable_worker_health_check_failed", error=str(exc))
        raise HTTPException(
            status_code=503, detail="Durable worker database is unavailable"
        ) from exc
    return JSONResponse(
        status_code=200,
        content={
            "status": "ok",
            "service": "durable_worker",
            "version": "0.1.0",
            "worker_loop": "running",
            "poll_interval_ms": POLL_INTERVAL_SECONDS * 1000,
        },
    )


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("DURABLE_WORKER_PORT", "8002"))
    uvicorn.run("durable_worker.main:app", host="0.0.0.0", port=port, reload=False)
