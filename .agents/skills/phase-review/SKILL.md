---
name: phase-review
description: Conduct a skeptical systems-research and backend security audit on a completed implementation phase before advancing to the next phase.
---

# Skeptical Phase Code Review (`/phase-review`)

Review the completed phase as a skeptical distributed-systems researcher and production backend auditor. **Do not modify code during this review**; output a structured audit report first.

## 1. Mandatory 12-Point Invariant Audit
Inspect the codebase and test traces for any violation of:
1. Any code path turning a timeout or disconnect after possible send into `FAILED` instead of `UNKNOWN`.
2. Any blind retry of an external write after possible send without prior status/postcondition reconciliation.
3. Any decisive outcome speech scheduled or published without an applicable `SATISFIED` `VerificationReceipt` and single-use `ClaimPermit`.
4. Any correctness dependency on Redis (test by flushing/stopping Redis).
5. Any LLM prompt or output allowed to choose `actor_id`, `resident_id`, target URLs, SQL, receipts, or provider status.
6. Any PostgreSQL transaction or row lock held across network, LLM, TTS, or LiveKit calls.
7. Any mutation overwriting newer state without checking `expected_intent_revision` and `expected_resource_version` (`409 Conflict`).
8. Any `RepairObligation` lost across worker restart, browser disconnect, or call end.
9. Any `oracle` logic reading controller `verification_receipts` or beliefs instead of `simulator-postgres` truth.
10. Any `sleep()`-based race test instead of deterministic named barriers (`P0`–`P9`).
11. Any UI screen displaying `Confirmed` without an applicable receipt, `Supabase` branding, allergy fields, or linear-only operation status.
12. Any scope creep into RBAC/RABAC, medical records, emergency dispatch, or unpinned dependency upgrades.

## 2. Phase Acceptance Verification
Confirm that:
- Alembic `upgrade head` and `downgrade` succeed cleanly.
- All unit, contract, PostgreSQL integration, and applicable Playwright E2E tests pass with zero unexplained skips.
- `contracts/openapi.yaml` and generated frontend TypeScript types are in sync.
- `artifacts/phase-N-report.md` exists and includes both a happy trace and a failure trace.

## 3. Output Format
Group findings by **Critical**, **High**, **Medium**, and **Low** severity. For each finding cite:
- Exact `file:line` and function name
- Violated invariant or exit gate
- Minimal reproducible trace
- Smallest safe fix
