# AGENTS.md — Authoritative Project Constitution

## 1. System Overview
A modular-monolith voice appointment system (`MIRA` / synthetic hospital and clinic receptionist domain) engineered to prevent duplicate side effects and stale spoken confirmations when a caller changes their mind mid-flight—specifically when an external booking operation may have committed without the controller receiving the response while confirmation audio is queued or playing. MIRA supports administrative appointment scheduling only, not clinical advice or care.

## Phase 5 Dashboard / Research Separation
The Phase 5 dashboard (`apps/web`, `apps/api_controller/src/api_controller/dashboard_routes.py`, and `/v1/dashboard/*`) is a standalone operational UI for live receptionist scheduling. It is excluded from all `research/` benchmark runners, synthetic evaluation scripts, experimental variants, replay grading, analysis pipelines, and research reports. Research code must not import or depend on the dashboard or its API projections. The additive clinic slot storage/routes in `research/provider_simulator` exist only to back operational schedule persistence; they are not research outcome data and must not be used by benchmark or oracle logic.

---

## 2. The 12 Non-Negotiable Invariants
If any design choice, library default, or UI mockup conflicts with these rules, **the rule wins**:

1. **Accepted intent is durable:** A model transcript or tool proposal is never authoritative until an `IntentRevision` is committed inside a PostgreSQL transaction.
2. **Stable logical operation identity:** Retries of one logical request reuse the exact same `operation_id`, `idempotency_key`, and normalized `request_hash`. A materially changed intent creates a linked new operation.
3. **Unknown is not failure:** A timeout, disconnect, or worker crash after possible dispatch transitions `effect_knowledge` to `UNKNOWN`—never automatic `FAILED`.
4. **Reconcile before retry:** After an ambiguous send, inspect provider operation status, resource state, or postconditions before retrying or compensating.
5. **Evidence is revision-bound:** Every `VerificationReceipt` binds `workflow_id`, `operation_id`, `intent_revision`, claim predicates, observed resource version, evidence source, and validity window.
6. **Speech requires a claim permit:** No LLM output or raw tool 200 response can directly authorize a consequential success, failure, cancellation, or compensation statement. Decisive speech requires a single-use `ClaimPermit` backed by an applicable `SATISFIED` receipt.
7. **Playback is measured separately from generation:** `generated`, `queued`, `published`, `started`, `partly_played`, `completed`, and `interrupted` are distinct persisted facts.
8. **Stale decisive audio creates durable repair:** If an incompatible decisive claim was acknowledged as partly/fully played, a `RepairObligation` persists in PostgreSQL across browser disconnects and worker restarts until corrected speech is acknowledged or a human handoff is recorded.
9. **PostgreSQL owns correctness; Redis is disposable:** Losing every Redis key must never duplicate an effect, alter an accepted revision, validate a claim permit, or erase a repair obligation.
10. **The oracle is independent:** Research grading reads the provider simulator's append-only commit log, externally scripted final intent, and client playback ACKs—never the controller's own receipts or beliefs.
11. **The model proposes; deterministic code authorizes:** No LLM may construct SQL, choose `actor_id` or `resident_id`, select arbitrary URLs, issue receipts, declare provider results, or mutate business state directly.
12. **Closing media does not close durable work:** Hanging up or disconnecting the browser ends media (`CallSession`), while reconciliation, verification, and repair obligations continue asynchronously.

---

## 3. Explicitly Excluded Scope (Do NOT Implement)
- **No RBAC / RABAC:** Do not build login screens, role hierarchies, or permission management. Use a server-issued signed synthetic actor/resident session.
- **No Clinical-Care or Emergency Workflows:** Do not store symptoms, diagnoses, allergies, or treatment plans, and do not provide medical advice, triage, or emergency dispatch. Administrative clinic appointment booking, rescheduling, cancellation, and clinic information are in scope.
- **No Multi-Industry SaaS or Arbitrary External URLs:** Restrict the domain to synthetic hospital/clinic receptionist scheduling (`Asia/Karachi` default/example IANA zone, UTC stored).
- **No Heavy Distributed Brokers:** Do not introduce Kafka, Temporal, Celery, Kubernetes, or vector databases. Use PostgreSQL `FOR UPDATE SKIP LOCKED` for worker queues.
- **No Supabase Lock-In:** Use standard PostgreSQL 16+ (never label UI footers or architecture as Supabase-dependent).

---

## 4. Pinned Technology Baseline
- **Frontend (`apps/web`):** React 19, strict TypeScript, Vite, and Tailwind CSS v4.
- **Backend (`apps/api_controller`, `apps/voice_worker`, `apps/durable_worker`):** Python `3.12+` (`>=3.12,<3.14`), FastAPI `0.141.1`, Pydantic `2.13.5`, SQLAlchemy `2.0.54`, Alembic `1.20.0`, `asyncpg` `0.31.0`, `psycopg` `3.3.6`, LiveKit Python RTC `1.1.13`, `structlog` `25.5.0`, `pytest` `8.4.2`, `pytest-asyncio` `1.4.0`, `ruff`, `mypy` (strict).
- **Data & Infra:** PostgreSQL `16.9` (primary + isolated simulator DB), Redis `7.4.5-alpine` (optional profile), LiveKit Server `v1.13.7`, OpenTelemetry Collector `0.140.1`, Prometheus `v3.4.1`, Grafana `12.0.2`, Docker Compose.
- **UUID Standard:** SQL `gen_random_uuid()` / application UUIDv4 is explicitly approved across all tables and migrations.

---

## 5. Repository Topology & Runtime Processes
```text
apps/
  web/                  # Port 3000: Vite operational dashboard; API-backed, never connects to PostgreSQL directly
  api_controller/       # Port 8000: FastAPI commands, intent acceptance, short PG transactions, SSE/WS timelines
  voice_worker/         # Port 8001: LiveKit worker, VAD/turn events, STT->Intent->TTS cascade, safe speech playback
  durable_worker/       # Port 8002: SKIP LOCKED queue leasing, dispatch, verify, reconcile, compensate, repair, outbox
packages/
  domain/               # Pure Python values, enums, state transitions, predicates (ZERO framework/SDK imports)
  protocol/             # Normalized voice events, candidate intent schemas, command/event contracts
  event_schemas/        # Versioned JSON Schemas for durable workflow events
  provider_adapters/    # Provider protocol interface + deterministic simulator HTTP adapter
  speech_policy/        # Semantic claim classifier, receipt applicability, claim permits, deterministic templates
  observability/        # structlog UTC JSON context & OpenTelemetry span helpers
research/
  scenario_dsl/         # Versioned scenario definitions & recipe generators
  fixtures/             # Synthetic patients, clinic appointments & audio fixtures
  fault_schedules/      # Named P0-P9 barrier definitions & fault injectors
  provider_simulator/   # Port 8010: Isolated FastAPI service + separate simulator-postgres append-only truth log
  oracle/               # Independent final-state & speech-exposure grader
  replay/               # Frozen replay bundle runner & manifest verifier
  analysis/             # Statistical & paired outcome pipeline
database/
  migrations/           # Alembic migrations (additive only; never edit an applied migration)
  seeds/                # Deterministic synthetic caller and appointment seeds
contracts/
  openapi.yaml          # Authoritative HTTP/WS API contract (synced to TypeScript types in CI)
  event-envelope.schema.json
tests/
  unit/                 # Pure domain & speech policy tests
  contract/             # OpenAPI, JSON Schema & provider adapter contract tests
  integration/          # Real PostgreSQL concurrency, lock, exclusion & crash-recovery tests
  e2e/                  # Playwright browser + API + simulator tests
```

---

## 6. Source-of-Truth Precedence
1. `AGENTS.md` & `GEMINI.md` (12 Invariants)
2. Executable contracts: `database/migrations/`, `contracts/openapi.yaml`, `contracts/event-envelope.schema.json`
3. `.agents/skills/*/SKILL.md` and `docs/ENGINEERING_SPEC_MASTER.md`

If prose conflicts with executable SQL/OpenAPI/JSON Schema contracts, **stop and report the conflict** before modifying code.
