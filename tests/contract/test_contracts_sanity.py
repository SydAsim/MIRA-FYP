"""Contract sanity tests for OpenAPI and JSON Schema specifications."""

import json
from pathlib import Path


def test_openapi_contract_file_exists_and_contains_healthz() -> None:
    root = Path(__file__).parent.parent.parent
    openapi_path = root / "contracts" / "openapi.yaml"
    assert openapi_path.exists(), "contracts/openapi.yaml must exist"

    content = openapi_path.read_text(encoding="utf-8")
    assert "openapi: 3.1.0" in content
    assert "/healthz:" in content
    assert "ProblemDetails" in content


def test_event_envelope_json_schema_valid() -> None:
    root = Path(__file__).parent.parent.parent
    schema_path = root / "contracts" / "event-envelope.schema.json"
    assert schema_path.exists(), "contracts/event-envelope.schema.json must exist"

    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert "workflow_id" in schema["properties"]
    assert "intent_revision" in schema["properties"]
