---
name: build-phase
description: Execute a single implementation phase (Phase 0 through Phase 9) with mandatory pre-coding checks, exit-gate verification, and phase completion report generation.
---

# Phased Implementation Workflow (`/build-phase`)

Execute **only** the single phase requested by the user. Never combine multiple phases in one run.

## Mandatory Protocol for Every Phase

### Step 1: Pre-Coding Declaration (Stop & Output Plan Before Editing)
1. Restate the exact **Phase Boundary** (what is in scope and what is deferred).
2. List the **Invariants** (from `AGENTS.md`) enforced in this phase.
3. List every **File** you will create or modify.
4. Flag any **Contract Ambiguities** between prose and SQL/OpenAPI/JSON Schema and stop for confirmation if any ambiguity alters behavior.

### Step 2: Implementation Discipline
- Keep `packages/domain` and `packages/protocol` free of framework/SDK imports.
- Never alter an already-applied Alembic migration; always add a new numbered migration.
- Write migration, domain logic, application handler, tests, and documentation together.
- Use named barriers (`P0`–`P9`) for race tests—never `sleep()`.

### Step 3: Verification & Exit Gate
Run all checks in the workspace before declaring completion:
- Python: `ruff check`, `ruff format --check`, `mypy --strict`, `pytest` (unit + contract + real PostgreSQL integration).
- TypeScript: `pnpm lint`, `pnpm typecheck`, `pnpm test` (`Vitest`), and `Playwright` E2E where applicable.
- Schema sync: Verify OpenAPI -> TypeScript types and event envelope JSON Schema validation pass.

### Step 4: Generate `artifacts/phase-N-report.md`
Write `artifacts/phase-<N>-report.md` containing:
1. Scope implemented & files changed
2. Migrations added
3. Invariants covered
4. Exact commands executed and pass/fail counts
5. One successful trace & one expected failure trace
6. Known limitations & deferred work

---

## Phase Definitions & Exit Gates

### Phase 0: Repository & Reproducible Environment
- **Deliverable:** Monorepo directory layout (`apps/*`, `packages/*`, `research/*`, `database/*`, `contracts/*`, `tests/*`), pinned lockfiles (`uv.lock`, `pnpm-lock.yaml`), Docker Compose (`web`, `api-controller`, `voice-worker`, `durable-worker`, `postgres`, `provider-simulator`, `simulator-postgres`, optional `redis` and `observability` profiles), `.env.example`, health endpoints (`/healthz`), structured logging bootstrap, CI workflow, and ADRs 0001–0004 (modular monolith, PostgreSQL queue, Redis non-authority, model-proposal boundary).
- **Exit Gate:** Clean clone boots via Docker Compose; Alembic runs against empty PostgreSQL; all health checks pass; linters, type checkers, and empty test suites pass in CI.

### Phase 1: Domain, Schema & Local Deterministic Transaction
- **Deliverable:** Translate initial SQL schema into Alembic migrations preserving all constraints (`UNIQUE`, `CHECK`, GiST exclusion constraint). Implement pure domain models (`Workflow`, `IntentRevision`, 4 orthogonal `Operation` dimensions, `MaintenanceTicket`, `Appointment`, `VerificationReceipt`) and local command handlers (`CreateCall`, `AcceptIntentRevision`, `PrepareOperation`, `CommitLocalAppointment`).
- **Exit Gate:** Real PostgreSQL tests prove concurrent revision acceptance yields one `revision 2`, stale revision returns RFC 9457 `409`, overlapping appointments are rejected by DB exclusion constraint, `revision 2` before commit blocks obsolete `revision 1`, and `3 PM -> 4 PM` local update preserves full auditable history.

### Phase 2: External Provider Simulator & Unknown Outcome Recovery
- **Deliverable:** Isolated `provider-simulator` (`port 8010` + `simulator-postgres`) with append-only commit truth log, configurable idempotency/status/visibility, named barriers, and fault injection. Implement `DISPATCH_RECORDED`-before-send, `FOR UPDATE SKIP LOCKED` worker leasing, `UNKNOWN` handling on timeout/crash, reconcile-before-retry, atomic reschedule vs. linked compensation, and `Handoff` escalation.
- **Exit Gate:** Decisive hidden-commit trace (`3 PM accepted -> provider commits -> response dropped -> user changes to 4 PM -> old effect located -> rescheduled/compensated -> verified`) replays deterministically and survives worker kills at every barrier with Redis completely disabled.

### Phase 3: Verification Receipts, Claim Permits & Deterministic Speech Policy
- **Deliverable:** Three-valued `VerificationReceipt` (`SATISFIED`, `VIOLATED`, `UNKNOWN`) + `evidence_items`, receipt freshness/invalidation checks, typed semantic claims, single-use `ClaimPermit` issuance + pre-publication recheck, and deterministic speech templates (`PROGRESS`, `UNKNOWN`, `SATISFIED`, `COMPENSATED`, `ESCALATED`).
- **Exit Gate:** Tests prove tool 200 without postcondition evidence cannot issue a permit, revision-1 receipt cannot authorize revision-2 speech, invalidated permit blocks audio publication, and decisive trace finishes with an authorized 4 PM template.

### Phase 4: LiveKit Cascade Voice Pipeline & Playback-Aware Repair
- **Deliverable:** LiveKit worker + provider-neutral `VoiceAdapter` implementing strict `STT -> typed intent LLM -> deterministic speech scheduler -> TTS` cascade, normalized turn/interruption events, idempotent client playback telemetry (`queued`, `started`, `stopped`, `completed`, frame/word spans), and durable `RepairObligation` creation/satisfaction on partial stale playout.
- **Exit Gate:** Prerecorded audio drives the `P8` mid-playback interruption scenario (`"Your plumbing appointment is confirmed for 3 PM..."` interrupted with `"No, 4 PM"`), persisting a `RepairObligation` that survives API/voice-worker/Redis restart and closes only after verified 4 PM corrective audio playback is acknowledged.

### Phase 5: Full 17-Screen Web Application (`apps/web`)
- **Deliverable:** Indigo Intelligence UI shell + all 17 routes (`S01`–`S17`) backed by real FastAPI/PostgreSQL endpoints and OpenAPI-generated TypeScript/Zod clients, applying every mockup correction in `.agents/rules/01-ui-and-speech-safety.md`.
- **Exit Gate:** Playwright E2E suite passes normal booking, hidden-commit correction, partial stale playback repair, `409` version conflict, Redis flush, and call-end background recovery in a real browser.

### Phase 6: Research Harness, System Profiles (`B0`–`P2`) & Independent Oracle
- **Deliverable:** `scenario_dsl`, `P0`–`P9` barrier controller, fault scheduler, independent `oracle` (reading `simulator-postgres` truth log + external intent + playback ACKs), replay bundle generator, and system profiles `B0`, `B1`, `B2`, `B3`, `P1`, `P2`.
- **Exit Gate:** Single CLI command executes a paired scenario across `B3`, `P1`, and `P2` with identical fault placement and emits verified replay bundles.

### Phase 7: Pilot Calibration & Configuration Freeze
- **Deliverable:** Execute 30–50 paired pilot scenarios, inspect every failure trace, resolve protocol/harness bugs, and lock frozen manifest schema, endpoint definitions, exclusion rules, and timeout budgets.
- **Exit Gate:** Clean environment reproduces a selected pilot replay bundle and its exact oracle grade from frozen hashes.

### Phase 8: Main Paired Evaluation Campaign
- **Deliverable:** Execute frozen paired evaluation campaign with full accounting for all planned runs, timeouts, and exclusions; generate raw exports and statistical comparisons.
- **Exit Gate:** 100% of planned executions accounted for with immutable manifests and reproducible analysis outputs.

### Phase 9: Optional Transfer Extensions
- **Deliverable:** Optional `Gemini Live` native-audio adapter comparison (`VoiceAdapter`), sandbox external booking provider adapter, or Pakistani `091` / `03xx` SIP trunk integration—strictly isolated from core frozen benchmark artifacts.
