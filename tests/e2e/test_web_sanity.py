"""Web application structure sanity tests."""

from pathlib import Path


def test_web_app_structure() -> None:
    root = Path(__file__).parent.parent.parent
    web_dir = root / "apps" / "web"
    assert (web_dir / "package.json").exists()
    assert (web_dir / "tsconfig.json").exists()
    assert (web_dir / "next.config.ts").exists()
    assert (web_dir / "src" / "app" / "api" / "healthz" / "route.ts").exists()
