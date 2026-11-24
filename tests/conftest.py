"""Pytest configuration and python path initialization."""

import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent

# Add package source trees to sys.path
package_srcs = [
    ROOT / "packages" / "domain" / "src",
    ROOT / "packages" / "protocol" / "src",
    ROOT / "packages" / "event_schemas" / "src",
    ROOT / "packages" / "provider_adapters" / "src",
    ROOT / "packages" / "speech_policy" / "src",
    ROOT / "packages" / "observability" / "src",
    ROOT / "apps" / "api_controller" / "src",
    ROOT / "apps" / "voice_worker" / "src",
    ROOT / "apps" / "durable_worker" / "src",
    ROOT / "research" / "provider_simulator" / "src",
]

for src in package_srcs:
    src_str = str(src)
    if src_str not in sys.path:
        sys.path.insert(0, src_str)
