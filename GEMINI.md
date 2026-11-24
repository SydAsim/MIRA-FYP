# Antigravity IDE Workspace Instructions — Commit-Aware Voice Agent

You are building the **Commit-Aware Voice Agent** software system (`apps/web`, `apps/api_controller`, `apps/voice_worker`, `apps/durable_worker`, `packages/*`, `research/*`).

## Operating Rules for Antigravity IDE
1. **Read Authoritative Context First:** Before editing any code, read `AGENTS.md` and load the relevant skill(s) in `.agents/skills/` (`backend-protocol`, `frontend-ui-spec`, `voice-and-livekit`, `research-harness`).
2. **One Phase at a Time:** Execute strictly the requested phase (`Phase 0` through `Phase 9`) using the protocol in `.agents/skills/build-phase/SKILL.md`. Never jump ahead or implement unrequested features.
3. **Plan Artifact Before Code:** Produce a concise implementation plan listing: (a) phase boundary, (b) affected invariants, (c) exact files to create/modify, and (d) any contract ambiguities before modifying files.
4. **Zero Academic/Thesis Fluff:** Do not generate literature reviews, research papers, statistical prose, or academic commentary in code, docs, or UI copy. Focus strictly on deterministic software engineering, schemas, state machines, APIs, UI screens, and automated tests.
5. **Respect Dependency Boundaries:** `packages/domain` and `packages/protocol` must remain pure Python with **zero** imports from FastAPI, SQLAlchemy, LiveKit, Redis, or model SDKs.
6. **Verify Before Declaring Done:** Every phase requires running formatters, linters, strict type checks (`mypy` / `tsc`), unit tests, real PostgreSQL integration tests, and writing `artifacts/phase-N-report.md`. Never skip failing tests.
7. **Post-Phase Audit:** When asked to review a phase, follow `.agents/skills/phase-review/SKILL.md` and report findings by severity without editing code until approved.
