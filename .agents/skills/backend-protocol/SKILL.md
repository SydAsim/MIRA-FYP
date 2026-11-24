---
name: backend-protocol
description: Implement FastAPI commands, PostgreSQL schema and migrations, orthogonal operation state machines, external provider reconciliation, three-valued verification receipts, claim permits, playback repair, and durable worker leasing.
---

# Backend Architecture & Commit-Aware Protocol Skill

Use this skill when building or modifying `packages/domain`, `packages/protocol`, `packages/speech_policy`, `packages/provider_adapters`, `apps/api_controller`, `apps/durable_worker`, or `database/migrations`.

## 1. Bounded Modules & Dependency Direction
- **Strict Inward Dependency:** `UI / HTTP / WS / LiveKit / Worker Adapters` -> `Application Commands & Queries` -> `packages/domain` + `packages/protocol` + Ports.
- **`packages/domain` Purity:** Zero imports from FastAPI, SQLAlchemy, Pydantic network models, LiveKit, Redis, or LLM SDKs.
- **Bounded Domains:**
  1. `identity_session`: Short-lived signed synthetic demo session binding `actor_id`, `resident_id`, `property_id`, `call_id`, `experiment_run_id`, and LiveKit room token.
  2. `conversation`: `CallSession`, `utterances`, transcript spans, turn/interruption events, `conversation_phase`, recording consent flags.
  3. `intent`: Validate candidate intents, classify change (`PARAMETER_CORRECTION`, `REPLACEMENT`, `RETRACTION`, `ADDITIVE_COMPATIBLE`, `CONFLICTING_CHANGE`, `UNRELATED`), serialize monotonic `IntentRevision` rows.
  4. `workflow`: Aggregate `current_revision`, desired final state, linked operations, unresolved obligations, resolution status.
  5. `operations`: Stable `operation_id`, `idempotency_key`, `request_hash`, 4 orthogonal dimensions, `operation_attempts`, `dispatch_recorded_at`, `lock_version`.
  6. `maintenance_domain`: `residents`, `properties`, `units`, `maintenance_tickets`, `appointments`, `notes`, availability, conflict checks, reschedule/cancel/compensate domain policy.
  7. `verification`: Query authoritative state -> emit `SATISFIED`, `VIOLATED`, or `UNKNOWN` `VerificationReceipt` + `evidence_items`.
  8. `reconciliation`: Inspect ambiguous (`UNKNOWN`) operations, inspect provider status/postconditions, execute atomic reschedule or linked compensation + replacement operation, or create `Handoff`.
  9. `speech_policy`: Semantic claim classification, receipt applicability check, single-use `ClaimPermit` issuance, deterministic template rendering, permit invalidation, `RepairObligation` lifecycle.
  10. `events_delivery`: Append `workflow_events` (monotonic `workflow_sequence`), transactional `outbox`, idempotent consumer `inbox_deliveries`, SSE/WS projections.
  11. `handoff`: Durable unresolved escalation records (`known_facts`, `unknown_facts`, linked operations/receipts, deadline, resolution record).

---

## 2. Database Schema Groups (PostgreSQL 16+)
Translate `database/001_initial_schema.sql` into Alembic migrations without dropping constraints:
- **Identity & Calls:** `actors`, `residents`, `properties`, `call_sessions`, `utterances`
- **Intent:** `workflows`, `intent_revisions` (`UNIQUE (workflow_id, revision_no)`)
- **Execution:** `operations`, `operation_attempts`, `effect_ledger`, `reconciliation_jobs` (`UNIQUE (idempotency_key)`; same key with different `request_hash` must reject with 409)
- **Domain:** `maintenance_tickets`, `appointments` (`lock_version`, `timestamptz`, `iana_timezone`, GiST exclusion constraint preventing overlapping `HELD`/`CONFIRMED` appointments for the same contractor/resource)
- **Evidence:** `verification_receipts`, `evidence_items`
- **Speech:** `claims`, `claim_permits`, `audio_segments`, `playback_events`, `repair_obligations`
- **Handoff:** `handoffs`
- **Events:** `workflow_events` (`UNIQUE (workflow_id, workflow_sequence)`), `outbox`, `inbox_deliveries` (`PRIMARY KEY (consumer, event_id)`)
- **Research:** `evaluation_runs`, `scenario_cases`, `executions`, `fault_occurrences`, `oracle_results`, `metrics`

---

## 3. Critical Transaction Protocols

### A. Intent Acceptance Transaction (`AcceptIntentRevision`)
Execute in **one short PostgreSQL transaction** (no provider/LLM/audio I/O inside):
```sql
BEGIN;
SELECT current_revision, version FROM workflows WHERE id = :workflow_id FOR UPDATE;
-- Verify expected_revision == current_revision (else rollback and return RFC 9457 409)
INSERT INTO intent_revisions (..., revision_no) VALUES (..., :current_revision + 1);
UPDATE workflows SET current_revision = :new_revision, version = version + 1 WHERE id = :workflow_id;
-- Cancel pre-dispatch operations for older revisions
UPDATE operations
   SET processing_phase = 'TERMINAL',
       applicability = 'SUPERSEDED',
       speech_eligibility = 'BLOCKED'
 WHERE workflow_id = :workflow_id
   AND intent_revision < :new_revision
   AND processing_phase IN ('DRAFT', 'READY');
-- Mark dispatched/in-flight operations superseded & schedule reconciliation
UPDATE operations
   SET applicability = 'SUPERSEDED',
       reconciliation_required = true
 WHERE workflow_id = :workflow_id
   AND intent_revision < :new_revision
   AND processing_phase NOT IN ('DRAFT', 'READY', 'TERMINAL');
-- Invalidate unpublished older claim permits
UPDATE claim_permits
   SET state = 'INVALIDATED', invalidated_at = now()
 WHERE workflow_id = :workflow_id
   AND intent_revision < :new_revision
   AND state IN ('AUTHORIZED', 'QUEUED', 'PUBLISHED');
-- If incompatible decisive audio was already acknowledged as played, insert RepairObligation
-- Insert workflow_events + outbox rows
COMMIT;
```

### B. Local Domain Commit (`CommitLocalAppointment`)
1. Lock `workflows` -> `operations` -> `appointments` in deterministic order.
2. Verify `workflow.current_revision == operation.intent_revision` (unless declared reusable transition applies).
3. Verify `appointment.lock_version == expected_resource_version`.
4. Check overlap/preconditions, mutate ticket/appointment, append `effect_ledger` before/after facts, update operation dimensions, insert `workflow_events` + `outbox`, and `COMMIT`.

### C. External Provider Protocol
1. **Before Send:** Persist `operation` (`idempotency_key`, `request_hash`), set `processing_phase = 'DISPATCH_RECORDED'`, insert `operation_attempts`, and `COMMIT`.
2. **Send:** Execute HTTP call **outside** any DB lock, passing the stable `idempotency_key`.
3. **Response Received:** Persist raw response, normalize provider status, and schedule verification (do not treat HTTP 200 alone as verified final state).
4. **Timeout / Disconnect / Crash After Possible Send:** Set `effect_knowledge = 'UNKNOWN'`, `processing_phase = 'RECONCILING'`. Never mark `FAILED` from timeout alone. Query provider operation status or read resource state before retrying. If provider supports atomic reschedule, reschedule with expected version; otherwise execute linked `COMPENSATE_OPERATION` + new `CREATE` operation.

---

## 4. Verification Receipts, Claim Permits & Repair
- **Verification Receipt:** Evaluates required semantic predicates against authoritative state -> `SATISFIED`, `VIOLATED`, or `UNKNOWN`. Stores `observed_resource_version`, `evidence_items` (with `query_hash` and `source_version`), `valid_from`, `valid_until`, and `invalidated_at`.
- **Claim Permit:** Single-use authorization binding `claim_id`, `receipt_id`, `workflow_id`, `intent_revision`, `template_id`, allowed substitution variables, and `expires_at`. Re-verified immediately before audio publication and playback start.
- **Durable Repair Obligation:** Triggered when `playback_events` confirms a decisive incompatible span (`status`, `time`, `date`, or `timezone`) was played. Survives worker restart and call closure; satisfied only when corrective speech backed by a current `SATISFIED` receipt is acknowledged as played (or resolved via `Handoff`).

---

## 5. Durable Worker Job Leasing (`apps/durable_worker`)
Claim due jobs via:
```sql
SELECT *
  FROM reconciliation_jobs
 WHERE next_run_at <= now()
   AND (lease_until IS NULL OR lease_until < now())
 ORDER BY next_run_at
   FOR UPDATE SKIP LOCKED
 LIMIT :batch_size;
```
Supported job types: `DISPATCH_OPERATION`, `VERIFY_OPERATION`, `RECONCILE_OPERATION`, `COMPENSATE_OPERATION`, `AUTHORIZE_CLAIM`, `REPAIR_SPEECH`, `DELIVER_OUTBOX`, `ESCALATE_UNRESOLVED`.

---

## 6. Core HTTP & WebSocket Endpoints (`contracts/openapi.yaml`)
- **Calls:** `POST /v1/calls`, `GET /v1/calls/{id}`, `POST /v1/calls/{id}/end`, `GET /v1/calls/{id}/summary`, `GET /v1/calls/{id}/timeline`, `WS /v1/calls/{id}/timeline`, `POST /v1/calls/{id}/playback-events`
- **Workflows & Revisions:** `POST /v1/workflows`, `GET /v1/workflows/{id}`, `POST /v1/workflows/{id}/candidate-intents`, `POST /v1/workflows/{id}/revisions`, `GET /v1/workflows/{id}/events`
- **Operations & Receipts:** `GET /v1/operations/{id}`, `GET /v1/operations/{id}/attempts`, `GET /v1/operations/{id}/receipt`, `POST /internal/operations/{id}/reconcile`, `POST /internal/operations/{id}/compensations`
- **Domain:** `GET /v1/residents`, `GET /v1/residents/{id}`, `GET /v1/appointments`, `POST /v1/appointments`, `POST /v1/appointments/{id}/reschedule`, `POST /v1/appointments/{id}/cancel`, `GET /v1/maintenance-tickets`, `GET /v1/notes`, `POST /v1/notes`
- **Handoffs & Research:** `GET /v1/handoffs`, `POST /v1/handoffs/{id}/acknowledge`, `POST /v1/handoffs/{id}/resolve`, `GET/POST /v1/evaluation/runs`, `POST /v1/evaluation/runs/{id}/start`, `GET /v1/evaluation/runs/{id}/replay`
