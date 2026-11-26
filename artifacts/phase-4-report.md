# Phase 4 Completion Report: LiveKit Cascade Voice Pipeline & Playback-Aware Repair

## 1. Scope Implemented & Files Changed

### Scope Implemented
- **Normalized Voice Protocol (`packages/protocol`)**:
  - Implemented pure Python dataclasses and enums representing turns, streaming transcripts, interruptions, candidate intents, and playback exposure telemetry (`SpeechStarted`, `TranscriptDelta`, `TranscriptFinal`, `PossibleEndOfTurn`, `ConfirmedEndOfTurn`, `SpeechResumed`, `InterruptionCandidate`, `InterruptionAccepted`, `CandidateIntent`, `EvidenceSpan`, `ToolProposalReceived`, `AssistantAudioGenerated`, `AssistantAudioQueued`, `AssistantAudioPlayed`, `AssistantAudioStopped`).
  - Standardized 6 interruption categories: `BACKCHANNEL`, `UNRELATED`, `AMBIGUOUS`, `ADDITIVE_INFO`, `CONFLICTING_REVISION`, `RETRACTION`.
  - Zero external framework/SDK imports enforced and tested.
- **Provider-Neutral Voice Cascade & LiveKit Readiness (`apps/voice_worker`)**:
  - `VoiceAdapter` abstract interface and `MockVoiceAdapter` for deterministic local testing without external APIs or credentials.
  - Strict research cascade: `STT -> Typed Intent LLM -> Deterministic Speech Scheduler -> TTS`.
  - `SpeechScheduler` enforcing pre-publication and pre-playback `ClaimPermit` revalidation, playout queuing, and immediate barge-in halting.
  - Mandatory `ClaimPermit` validation (H-01): Decisive segments (`DECISIVE_OUTCOME`, `REPAIR`) require a non-null `claim_permit_id` and `permit_valid=True`, dropping any unpermitted attempts immediately.
  - Decisive vs non-decisive span exposure demarcation:
    - Non-decisive intro words (`"Your plumbing appointment is"`, `< 1000ms`, `word < 4`) do not expose decisive claims.
    - Decisive core (`"confirmed for 3 PM on 2026-11-27 in Asia/Karachi"`, `played_ms >= 1000`, `word >= 4`) exposes the spoken claim to caller.
  - LiveKit participant session context parser with safe fallback for `sip.phoneNumber` and `sip.trunkPhoneNumber` for future `091` / `03xx` SIP telephony.
- **Client Playback Telemetry & Unified Timeline (`apps/api_controller`)**:
  - Idempotent playback event ingestion endpoint (`POST /v1/calls/{id}/playback-events`, deduplicated by unique `event_id`).
  - Cross-session security check (L-02): Enforced `audio_segments.call_session_id == call_session_id` on all telemetry ingestion (returns HTTP 400 on mismatch).
  - Claim permit gating (H-01): `POST /v1/calls/{id}/audio-segments` rejects `DECISIVE_OUTCOME` and `REPAIR` segments with HTTP 422 unless an authorized `claim_permit_id` belonging to the call's workflow is provided.
  - Completed stale playback repair (C-01): Evaluates `COMPLETED` alongside `PARTLY_PLAYED`, `INTERRUPTED`, and `STARTED` so fully played superseded confirmations always persist a `RepairObligation`.
  - Multi-revision repair resolution (H-02): Corrective audio playback completion resolves all pending repair obligations for the workflow where `stale_intent_revision < curr_rev`.
  - Authoritative receipt binding (M-01): Uses `claim_permits.receipt_id` directly to link resolution receipts.
  - Serialization locking (M-03): Locks `workflows FOR UPDATE` in `record_playback_event` to prevent race conditions on concurrent telemetry.
  - Connection lifecycle (M-02): Closes PostgreSQL connections immediately after fetching timeline snapshots in WebSocket endpoints.
- **Durable Worker Extension (`apps/durable_worker`)**:
  - Supported `REPAIR_SPEECH` job leasing via PostgreSQL `FOR UPDATE SKIP LOCKED`.
  - Transition of repair obligations from `PENDING` to `IN_PROGRESS` when verified corrective receipts exist.
  - Call disconnect escalation (H-03): If caller disconnects (`call_sessions.status == 'COMPLETED'`) before corrective speech can be delivered, transitions `repair_obligations.status = 'ESCALATED'` and inserts an urgent `handoffs` record.
  - Re-enqueue query correction (L-01): Enqueues `REPAIR_SPEECH` in `_handle_verify` whenever repair obligations are in `PENDING` or `IN_PROGRESS`.
- **Contract & Database Schema Synchronization**:
  - Additive migration `002_playback_spans` adding `event_id`, `frame_index`, and `word_index` to `playback_events`.
  - Updated `contracts/openapi.yaml` with `/v1/calls/{id}/audio-segments`, `/v1/calls/{id}/playback-events`, and `/v1/calls/{id}/timeline`.

### Files Changed & Created
- `packages/protocol/src/protocol/events.py` (Created)
- `packages/protocol/src/protocol/__init__.py` (Created)
- `database/migrations/versions/002_playback_spans.py` (Created)
- `apps/voice_worker/src/voice_worker/adapter.py` (Created)
- `apps/voice_worker/src/voice_worker/cascade.py` (Created & Patched for H-01)
- `apps/voice_worker/src/voice_worker/livekit.py` (Created)
- `apps/voice_worker/src/voice_worker/__init__.py` (Created)
- `apps/api_controller/src/api_controller/playback.py` (Created & Patched for C-01, H-02, M-01, M-03, L-02)
- `apps/api_controller/src/api_controller/main.py` (Modified & Patched for H-01, M-02)
- `apps/durable_worker/src/durable_worker/engine.py` (Modified & Patched for H-03, L-01)
- `contracts/openapi.yaml` (Modified)
- `tests/unit/test_protocol.py` (Created)
- `tests/unit/test_voice_cascade.py` (Created & Patched for H-01)
- `tests/integration/test_phase4_voice_and_repair.py` (Created & Patched for C-01, H-01, H-02, H-03, L-02)
- `artifacts/phase-4-report.md` (Updated)

---

## 2. Migrations Added
- **`002_playback_spans`**:
  ```sql
  ALTER TABLE playback_events
      ADD COLUMN IF NOT EXISTS event_id VARCHAR(128) UNIQUE,
      ADD COLUMN IF NOT EXISTS frame_index INTEGER,
      ADD COLUMN IF NOT EXISTS word_index INTEGER;
  ```
  Applied cleanly via `alembic upgrade head`; verified downgrade via `alembic downgrade -1`.

---

## 3. Invariants Covered
- **Invariant 1 (Accepted intent is durable):** Utterance transcripts or model candidate intents never mutate business state until an `IntentRevision` is committed inside PostgreSQL.
- **Invariant 6 (Speech requires a claim permit):** Decisive speech dropped if permit is invalid or missing; only permitted templates are queued and published.
- **Invariant 7 (Playback is measured separately from generation):** Telemetry records distinct `GENERATED`, `QUEUED`, `STARTED`, `PARTLY_PLAYED`, `COMPLETED`, and `INTERRUPTED` states with frame and word indices.
- **Invariant 8 (Stale decisive audio creates durable repair):** Stale decisive audio exposure (partial or completed) persists a `RepairObligation` in PostgreSQL that survives process kills and worker restarts until verified corrective speech is completed or escalated to human handoff on caller disconnect.
- **Invariant 11 (The model proposes; deterministic code authorizes):** Voice cascade intent parser outputs candidate proposals; deterministic PostgreSQL transactions authorize revisions, receipts, and claim permits.
- **Invariant 12 (Closing media does not close durable work):** Caller hang-up ends `CallSession` (`COMPLETED`) while background reconciliation, verification, and repair obligations continue asynchronously.

---

## 4. Exact Commands Executed and Pass/Fail Counts

### 1. Database Upgrade & Downgrade Roundtrip
- **Commands:** `uv run alembic downgrade -1 && uv run alembic upgrade head`
- **Result:** Successfully downgraded to `001_initial_schema` and upgraded back to `002_playback_spans`.

### 2. Linters & Code Formatters
- **Command:** `python -m ruff format --check .`
- **Result:** `81 files already formatted` (Passed).
- **Command:** `python -m ruff check .`
- **Result:** `All checks passed!` (0 errors).

### 3. Strict Type Check
- **Command:** `python -m mypy --strict packages/ apps/ research/ database/ tests/`
- **Result:** `Success: no issues found in 59 source files` (Passed).
- **TypeScript:** `pnpm --filter web typecheck` -> `tsc --noEmit` (Passed, 0 errors).

### 4. Automated Tests
- **Command:** `python -m pytest tests/ -v`
- **Result:** **55 passed**, 0 failed, 1 warning in 11.97s across all suites:
  - `tests/contract/test_contracts_sanity.py`: 2 passed
  - `tests/e2e/test_web_sanity.py`: 1 passed
  - `tests/integration/test_db_sanity.py`: 3 passed
  - `tests/integration/test_phase1_postgres.py`: 7 passed
  - `tests/integration/test_phase2_hidden_commit_trace.py`: 7 passed
  - `tests/integration/test_phase3_receipts_and_permits.py`: 6 passed
  - `tests/integration/test_phase4_voice_and_repair.py`: 10 passed (Canonical P8, completed stale playback, claim permit validation, multi-revision repair resolution, hangup escalation, session mismatch rejection, idempotency, non-decisive barge-in, hangup durable work, and unified timeline)
  - `tests/unit/test_domain_state_machines.py`: 6 passed
  - `tests/unit/test_protocol.py`: 3 passed
  - `tests/unit/test_sanity.py`: 2 passed
  - `tests/unit/test_speech_policy.py`: 4 passed
  - `tests/unit/test_voice_cascade.py`: 4 passed

---

## 5. Trace Walkthroughs

### Successful Trace 1: Canonical P8 Mid-Playback Interruption & Repair Lifecycle
1. **Initial Booking:** Caller requests 3 PM appointment. `IntentRevision` 1 accepted. Durable worker dispatches operation `op_id_1` (`CREATE_APPOINTMENT`) to simulator and verifies with `VerificationReceipt` 1 (`SATISFIED`).
2. **Speech Synthesis & Start:** Single-use `ClaimPermit` 1 issued for `SATISFIED_V1`. Audio segment synthesized (`3000ms`). Playout begins (`STARTED`, `event_id="pbe-started-3pm"`).
3. **Playout & Interruption:** Audio plays to 1200ms (word 5: `"for"` in `"confirmed for 3 PM..."`). Caller interrupts: `"No, 4 PM please"`.
4. **Barge-In Handling:** `SpeechScheduler.handle_barge_in()` classifies interruption as `CONFLICTING_REVISION`. Audio playout halts immediately (`stopped_at_ms=1200`). Decisive span detected as exposed (`played_ms >= 1000` & `word >= 4`).
5. **Intent Update & Telemetry Ingestion:** Caller accepts `IntentRevision` 2 (`4 PM`). Interrupted playback event ingested (`played_ms=1200`, `event_type="INTERRUPTED"`). Controller detects obsolete revision exposure, locks workflow row, and inserts a durable `RepairObligation` (`status="PENDING"`, `stale_rev=1`, `current_rev=2`) and emits `REPAIR_OBLIGATION_CREATED`.
6. **Worker Restart Resilience:** Database connection terminated and reconnected. Repair obligation remains persisted in PostgreSQL with `status="PENDING"`.
7. **Reconciliation & Verification:** Durable worker leases and executes `DISPATCH_OPERATION` and `VERIFY_OPERATION` for Revision 2 (`RESCHEDULE_APPOINTMENT`), creating `VerificationReceipt` 2 (`SATISFIED`).
8. **Repair Speech Transition:** Durable worker executes `REPAIR_SPEECH` job. Transitions repair obligation to `IN_PROGRESS` linked to `VerificationReceipt` 2.
9. **Corrective Playout & Resolution:** Single-use `ClaimPermit` 2 issued for 4 PM confirmation. Audio segment synthesized (`segment_type="REPAIR"`). Client acknowledges playback completion (`event_type="COMPLETED"`). Controller atomically transitions repair obligation to `RESOLVED` with `resolved_at` timestamp and emits `REPAIR_OBLIGATION_RESOLVED`.

### Successful Trace 2: Multi-Revision Intermediate Repair Resolution (H-02)
1. **Revision 1 Exposure:** Caller hears 3 PM confirmation and interrupts with "No, 4 PM". `RepairObligation` created (`stale_rev=1, curr_rev=2, status="PENDING"`).
2. **Revision 2 Interruption:** Before 4 PM plays out, caller revises to 5 PM (`rev 3`). `workflows.current_revision` becomes 3.
3. **Revision 3 Playout:** 5 PM is verified, permitted, synthesized, and played to completion (`event_type="COMPLETED"`).
4. **Resolution:** Query matches all obligations where `stale_intent_revision < 3`. Revision 1 repair obligation transitions to `RESOLVED` with Revision 3's receipt linkage.

### Failure Trace 1: Caller Hangup Before Corrective Speech Playout (H-03)
1. **Initial Interruption:** Caller interrupts 3 PM confirmation and requests 4 PM. A `RepairObligation` is persisted in PostgreSQL.
2. **Caller Hangup:** Caller disconnects the call (`call_sessions.status = 'COMPLETED'`).
3. **Durable Worker Execution:** Durable worker leases `REPAIR_SPEECH`. Detecting `call_sessions.status == 'COMPLETED'`, it recognizes speech cannot be acknowledged by the caller.
4. **Escalation:** Inserts an urgent `handoffs` record (`priority="URGENT"`, `reason="Caller disconnected before corrective speech could be acknowledged"`) and updates `repair_obligations SET status = 'ESCALATED'`.

### Failure Trace 2: Decisive Segment Missing Claim Permit (H-01)
1. **Unauthorized Creation Attempt:** Client calls `POST /v1/calls/{id}/audio-segments` with `segment_type: "DECISIVE_OUTCOME"` and `claim_permit_id: null`.
2. **Rejection:** Controller rejects request with HTTP 422 (`"Segment type 'DECISIVE_OUTCOME' requires an authorized claim_permit_id (Invariant 6)"`).
3. **Scheduler Gating:** `SpeechScheduler.start_next` drops any queued decisive segment lacking an authorized permit.

---

## 6. Known Limitations & Deferred Work
- **Deferred to Phase 5:** Next.js App Router 17-screen web application (`apps/web` routes `S01`–`S17`), LiveKit browser WebRTC audio streaming, and Playwright end-to-end integration tests in real browser sessions.
- **Deferred to Phase 6:** Research harness, scenario DSL batch execution, named barriers P0–P9 fault injection scheduler, system profiles B0–P2, and independent oracle grading pipeline.
- **Deferred to Phase 9:** LiveKit SIP Trunk integration with live Pakistani `091` / `03xx` telecommunication providers and native audio adapters (`Gemini Live`).
