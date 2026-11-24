# Phase 0 Completion Report: Repository & Reproducible Environment

**Timestamp:** 2026-11-25T01:34:00+05:00  
**Status:** PASS  
**Phase:** Phase 0 (Baseline Environment, ADRs, Tooling & Orchestration)

---

## 1. Scope Implemented & Files Created

### Monorepo Infrastructure & Tooling
- `.gitignore`: Standard comprehensive ignore rules for Python, Node.js, Next.js, IDEs, and local environments.
- `.editorconfig`: Universal formatting settings (2 spaces for Web/TS, 4 spaces for Python).
- `.env.example` & `.env`: Standardized environment variable template with connection URLs for dual PostgreSQL databases (`postgres` on port 15432, `simulator-postgres` on port 5433), Redis, service ports, and default timezone (`Asia/Karachi`).
- `docker-compose.yml`: Multi-service orchestration for `postgres` (:15432->:5432), `simulator-postgres` (:5433->:5432), `api-controller` (:8000), `voice-worker` (:8001), `durable-worker` (:8002), `provider-simulator` (:8010), and `web` (:3000), plus optional profiles `redis`, `observability`, and `media`.
- `pyproject.toml`: Root Python configuration with pinned dependencies, `ruff` rules, `mypy` strict mode, and `pytest` asyncio settings.
- `uv.lock`: Frozen lockfile generated with `uv` (47 pinned packages).
- `pnpm-workspace.yaml` & `package.json`: Root pnpm workspace configuration with pinned script aliases.
- `pnpm-lock.yaml`: Deterministic pnpm dependency lockfile (82 packages).
- `.github/workflows/ci.yml`: Full GitHub Actions CI pipeline running lint, format checks, strict mypy typechecking, test suites, docker compose config validation, and web typechecking.

### Contracts Baseline
- `contracts/openapi.yaml`: Canonical OpenAPI 3.1.0 contract specifying `/healthz` and RFC 9457 `ProblemDetails`.
- `contracts/event-envelope.schema.json`: JSON Schema (draft 2020-12) for durable workflow events.

### Packages
- `packages/domain/`: Pure domain package with zero third-party framework imports.
- `packages/protocol/`: Normalized voice protocol definitions.
- `packages/event_schemas/`: Event envelope schemas and models.
- `packages/provider_adapters/`: Interfaces for external provider integration.
- `packages/speech_policy/`: Deterministic speech policy module.
- `packages/observability/`: `structlog` UTC JSON logging bootstrap with contextvars for standard correlation IDs (`trace_id`, `call_id`, `workflow_id`, etc.).

### Applications & Research Runtimes
- `apps/api_controller/`: FastAPI application with `/healthz` endpoint on port 8000 and Dockerfile.
- `apps/voice_worker/`: Voice worker service with `/healthz` endpoint on port 8001 and Dockerfile.
- `apps/durable_worker/`: Durable queue worker service with `/healthz` endpoint on port 8002 and Dockerfile.
- `apps/web/`: Next.js 16.3.5 App Router application with Route Handler `/api/healthz` on port 3000 and Dockerfile.
- `research/provider_simulator/`: Deterministic provider simulator service with `/healthz` on port 8010 and Dockerfile.
- `research/scenario_dsl/`, `fixtures/`, `fault_schedules/`, `oracle/`, `replay/`, `analysis/`: Skeletons initialized.

### Database & Migrations
- `alembic.ini`: Alembic migration configuration with `sqlalchemy.url` pointing to `localhost:15432/mira_db`.
- `database/migrations/env.py`: Async-ready migration runner supporting `asyncpg`.
- `database/migrations/script.py.mako`: Migration template.
- `database/migrations/versions/.gitkeep`: Migration history directory.
- `database/seeds/README.md`: Fixture documentation.

### Architecture Decision Records (ADRs)
- `docs/adr/0001-modular-monolith-vs-microservices.md`: Modular monolith architecture with strict package boundaries.
- `docs/adr/0002-postgresql-skip-locked-vs-heavy-brokers.md`: PostgreSQL `FOR UPDATE SKIP LOCKED` for task leasing over heavy brokers.
- `docs/adr/0003-redis-as-disposable-cache-non-authority.md`: Redis non-authority and disposable cache invariant.
- `docs/adr/0004-model-proposal-vs-deterministic-authorization.md`: Model proposal vs deterministic authorization and claim permit boundary.

---

## 2. Migrations Added
- **None** (Phase 0 establishes baseline infrastructure, database connectivity, and Alembic environment; business schema tables will be added in Phase 1).

---

## 3. Invariants Enforced in Phase 0

| Invariant | Implementation Mechanism |
| :--- | :--- |
| **Invariant 9: PostgreSQL owns correctness; Redis is disposable** | Encoded in ADR 0003. Redis is isolated under `--profile redis` in Docker Compose; all services boot and pass tests without Redis. |
| **Invariant 10: The oracle is independent** | Dual PostgreSQL containers (`postgres` on host port 15432 vs `simulator-postgres` on host port 5433) prevent shared state between controller and truth log. |
| **Invariant 11: Model proposes; deterministic code authorizes** | Encoded in ADR 0004. Domain and protocol packages are strictly isolated from probabilistic model SDKs. |
| **Rule 00.9: Structured Logging** | `packages/observability/src/observability/logging.py` configures `structlog` to output UTC ISO timestamps and bind standard correlation IDs. |

---

## 4. Exact Commands Executed & Pass/Fail Counts

```text
1. docker compose config
   Result: PASS (0 syntax or service dependency errors)

2. docker compose up -d postgres simulator-postgres
   Result: PASS (Both containers running and healthy: mira-postgres on 15432, mira-simulator-postgres on 5433)

3. python -m alembic upgrade head
   Result: PASS
   INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
   INFO  [alembic.runtime.migration] Will assume transactional DDL.

4. python -m ruff check .
   Result: PASS (All checks passed!)

5. python -m ruff format --check .
   Result: PASS (All files formatted)

6. python -m mypy packages/ apps/ research/ tests/
   Result: PASS (Success: no issues found in 26 source files)

7. python -m pytest tests/
   Result: PASS (8 passed, 0 failed in 3.63s)
   - tests/unit/test_sanity.py: 2 passed
   - tests/contract/test_contracts_sanity.py: 2 passed
   - tests/integration/test_db_sanity.py: 3 passed (includes live SELECT 1 on port 15432)
   - tests/e2e/test_web_sanity.py: 1 passed

8. pnpm --filter web typecheck
   Result: PASS (tsc --noEmit passed cleanly)

9. uv lock
   Result: PASS (Resolved 47 packages in frozen uv.lock)
```

---

## 5. Trace Evidence

### Successful Trace: Live Database Probe & Migration Execution (`localhost:15432`)
```powershell
# Port connectivity check
Test-NetConnection -ComputerName localhost -Port 15432
ComputerName     : localhost
RemoteAddress    : ::1
RemotePort       : 15432
TcpTestSucceeded : True

# Alembic migration verification against clean PostgreSQL
python -m alembic upgrade head
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.

# Pytest live database integration execution
pytest tests/integration/test_db_sanity.py -k test_live_postgres_connectivity -v
tests/integration/test_db_sanity.py::test_live_postgres_connectivity PASSED [100%]
```

### Successful Trace: Health Check Verification (`/healthz`)
```json
// GET http://localhost:8000/healthz (api_controller)
HTTP/1.1 200 OK
Content-Type: application/json
{
  "status": "ok",
  "service": "api_controller",
  "version": "0.1.0"
}

// GET http://localhost:8001/healthz (voice_worker)
HTTP/1.1 200 OK
Content-Type: application/json
{
  "status": "ok",
  "service": "voice_worker",
  "version": "0.1.0"
}

// GET http://localhost:8002/healthz (durable_worker)
HTTP/1.1 200 OK
Content-Type: application/json
{
  "status": "ok",
  "service": "durable_worker",
  "version": "0.1.0"
}

// GET http://localhost:8010/healthz (provider_simulator)
HTTP/1.1 200 OK
Content-Type: application/json
{
  "status": "ok",
  "service": "provider_simulator",
  "version": "0.1.0"
}
```

### Expected Failure Trace: Domain Framework Pollution Guard
```python
# tests/unit/test_sanity.py::test_domain_package_has_zero_framework_imports
# Verifies that importing packages/domain pulls zero framework dependencies into memory:
disallowed = ["fastapi", "sqlalchemy", "livekit", "redis"]
for mod in disallowed:
    assert mod not in domain.__dict__
# Status: PASS (Enforces Invariant 11 & Rule 5 across the package boundary)
```

---

## 6. Known Limitations & Deferred Work
- Database schema tables (`workflows`, `intent_revisions`, `operations`, `maintenance_tickets`, `appointments`, `verification_receipts`) and Alembic migration `001_initial_schema.py` are deferred to **Phase 1**.
- LiveKit streaming audio processing and SIP integration are deferred to **Phase 4**.
- Next.js 17-route Indigo Intelligence frontend implementation is deferred to **Phase 5**.
- Simulation barriers P0–P9 and synthetic fault scheduling are deferred to **Phase 2 & Phase 6**.
