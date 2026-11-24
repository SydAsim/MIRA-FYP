"""Integration test verifying health endpoints and database migration setup."""

from pathlib import Path

from alembic.config import Config
from api_controller.main import app as api_app
from durable_worker.main import app as durable_app
from fastapi.testclient import TestClient
from provider_simulator.main import app as sim_app
from voice_worker.main import app as voice_app


def test_alembic_config_resolves() -> None:
    root = Path(__file__).parent.parent.parent
    ini_path = root / "alembic.ini"
    assert ini_path.exists()
    cfg = Config(str(ini_path))
    assert cfg.get_main_option("script_location") == "database/migrations"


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
