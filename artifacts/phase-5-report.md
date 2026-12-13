# Phase 5 Report — Live Receptionist Dashboard Integration

**Status:** The requested React/Vite dashboard integration is implemented and its targeted checks pass. This report does not claim completion of the separate 17-screen Next.js Phase 5 exit gate; the moved dashboard is the existing operational UI with six tabs.

## Scope and Research Boundary

The Phase 5 dashboard (`apps/web`, `apps/api_controller/src/api_controller/dashboard_routes.py`, and `/v1/dashboard/*`) is a standalone operational UI for live receptionist scheduling. It is excluded from all `research/` benchmark runners, synthetic evaluation scripts, experimental variants, replay grading, analysis pipelines, and research reports.

A search of `research/` for `apps/web`, `dashboard_routes`, `/v1/dashboard`, `miraApi`, and `DashboardV1` found no references. The only permitted research-tree addition is clinic slot storage and its simulator routes in `research/provider_simulator`; they back operational schedule persistence and are not benchmark or oracle outcome data. No research benchmark or synthetic evaluation suite was run.

## Implemented

- Added `/v1/dashboard/state`, doctors, and receptionist slot create/edit/release endpoints. The dashboard projection reads persisted calls, utterances, revisions, receipts, permits, and evidence, plus simulator schedule slots. A voice-booked slot is projected as verified/recovered only when a current, valid, evidence-backed receipt and consumed permit match the current intent revision.
- Added additive clinic doctor and slot tables, deterministic calendar seeds, overlap protection, and persisted receptionist slot mutations in the isolated provider simulator. Voice appointment changes continue through the existing commit-aware operation flow.
- Connected the Vite dashboard to relative `/v1/dashboard/...` requests, 2.5-second polling, live data updates, receptionist slot mutations, and mock fallback only after a network-level API failure. Existing UI presentation and `src/utils/*.ts` logic were left unchanged.
- Added the Vite `/v1` development proxy and nginx production static serving/API reverse proxy; updated development and production Compose wiring. Added the frontend lockfile and aligned esbuild with the Vite 8 peer dependency.
- Updated `AGENTS.md` to document the operational-dashboard/research-suite boundary and the current Vite frontend.

## Invariants and Schema

- Success projections are revision-bound and require current satisfied receipt evidence plus a consumed claim permit.
- `UNKNOWN` is not projected as failure or success.
- Voice-booked schedule changes remain on the existing commit-gated workflow; manual receptionist changes persist in simulator schedule storage.
- The research oracle and benchmark interfaces are not connected to dashboard projections.
- No primary Alembic migration was added or edited. Simulator clinic tables are additive initialization DDL in `research/provider_simulator/src/provider_simulator/schema.py`.

Principal changed areas: `AGENTS.md`, `contracts/openapi.yaml`, `apps/api_controller/`, `apps/web/`, `apps/voice_worker/`, `apps/durable_worker/`, `packages/provider_adapters/`, `research/provider_simulator/`, `docker-compose.yml`, `docker-compose.prod.yml`, `.env.example`, and focused tests in `tests/unit/`. The web tree also contains the user's Vite migration, including removal of the prior Next.js files.

## Verification

| Command | Result |
| --- | --- |
| `Set-Location apps\web; npm ci --ignore-scripts --no-audit --no-fund` | Passed; 277 packages installed from lockfile. |
| `Set-Location apps\web; npx tsc --noEmit` | Passed. |
| `Set-Location apps\web; npx tsx --test src/utils/*.test.ts` | Passed: 27 tests. |
| `Set-Location apps\web; npm run build` | Passed. Vite emitted non-blocking `__dirname` configuration and >500 kB chunk warnings. |
| `mypy --strict packages/ apps/ research/ database/ tests/` | Passed: 96 source files. |
| `pytest tests\unit\test_clinic_dashboard.py tests\unit\test_receptionist_instruction.py` | Passed: 13 tests. |
| Ruff on the changed Python integration and test files | Passed. |
| `ruff check .` | Not clean because the unchanged, pre-existing `scripts/smoke_test_gemini_live.py` has syntax/indentation errors (17 diagnostics). `git status` and `git diff` confirmed that file is not part of this change. |
| `docker compose config --quiet` | Passed. |
| `docker compose -f docker-compose.prod.yml config --quiet` | Passed with placeholder values for required `MIRA_*` interpolation variables; existing `.env` was preserved. |
| `uv lock --check` and `git diff --check` | Passed. |
| Research-boundary source search | No dashboard imports/references found under `research/`. |

Compose validation checks configuration only; it does not build or start services. Database-backed integration tests and browser E2E were not run in this targeted verification.

## Example Projection Traces

- **Successful recovery projection:** A current revision-2 receipt is `SATISFIED`, valid, backed by evidence, applicable to the current operation, and paired with a consumed revision-2 permit. The dashboard maps the call to `recovered` and permits the associated voice slot to project as recovered.
- **Expected non-success:** An `UNKNOWN` receipt, an expired/future receipt, or a satisfied receipt without a consumed current-revision permit does not produce a success projection; `UNKNOWN` is not relabeled as failure. These paths are covered by focused unit tests, not by a live provider trace.

## Limitations and Readiness

The focused implementation is ready for review and staging. The full Phase 5 17-screen Next.js deliverable and its real-service Playwright exit gate are outside this moved Vite dashboard scope. Repository-wide Ruff remains blocked by the unrelated existing Gemini smoke-test syntax errors. Review the broad Next.js-to-Vite migration deletions in the worktree before committing; no commit or push was performed.
