"""Integration test verifying health endpoints and database migration setup."""

import os
from pathlib import Path

import pytest
from alembic.config import Config
from api_controller.main import app as api_app
from durable_worker.main import app as durable_app
from fastapi.testclient import TestClient
from provider_simulator.main import app as sim_app
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from voice_worker.main import app as voice_app


def test_alembic_config_resolves() -> None:
    root = Path(__file__).parent.parent.parent
    ini_path = root / "alembic.ini"
    assert ini_path.exists()
    cfg = Config(str(ini_path))
    assert cfg.get_main_option("script_location") == "database/migrations"


@pytest.mark.asyncio
async def test_live_postgres_connectivity() -> None:
    """Verify live PostgreSQL connectivity by executing SELECT 1 on port 15432."""
    db_url = os.getenv(
        "DATABASE_URL", "postgresql+asyncpg://mira_user:mira_password@localhost:15432/mira_db"
    )
    engine = create_async_engine(db_url)
    async with engine.connect() as conn:
        res = await conn.execute(text("SELECT 1"))
        val = res.scalar()
        assert val == 1
    await engine.dispose()


def test_service_health_endpoints() -> None:
    """Verify all 4 backend services respond with HTTP 200 on /healthz."""
    services = [
        (api_app, "api_controller"),
        (voice_app, "voice_worker"),
        (durable_app, "durable_worker"),
        (sim_app, "provider_simulator"),
    ]

    for app, expected_name in services:
        client = TestClient(app)
        res = client.get("/healthz")
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "ok"
        assert data["service"] == expected_name
        assert data["version"] == "0.1.0"
