# Phase 9 Completion Report — LiveKit Gemini Live API & Native US + Pakistan SIP Telephony Extensions

## 1. Executive Summary
Phase 9 completed the Gemini Live API real-time audio adapter, native US + Pakistan SIP telephony extensions, and all audit remediation fixes (H-01, H-02, M-01, M-02, L-01, L-02) for the Commit-Aware Voice Agent (`MIRA`):
- **Gemini Live API Voice Adapter (`apps/voice_worker/src/voice_worker/adapters/gemini_live.py`):**
  - Integrated Google Realtime Live API (supporting `gemini-3.8-live` and `gemini-2.5-flash-native-audio-preview-12-2025`) behind the provider-neutral `VoiceAdapter` interface.
  - Added adapter factory in `adapter.py` supporting `VOICE_ADAPTER=mock|cascade|gemini_live`.
  - Implemented bilingual English/Urdu/Roman Urdu intent and interruption classification (`"theek hai"`, `"جی"`, `"ruko"`, `"نہیں چار بجے"`).
  - Enforced **Invariant 11** (model tool calls emit `CandidateIntent` proposals evaluated by deterministic PostgreSQL command handlers; never direct DB mutations).
  - Aligned intent types strictly to PostgreSQL `intent_revisions` check constraints (`BOOK_APPOINTMENT`, `RESCHEDULE_APPOINTMENT`, `CANCEL_APPOINTMENT`) (**Finding H-02**).
  - Added `create_realtime_model()` validating `GOOGLE_API_KEY` for live LiveKit sessions (**Finding L-02**).
  - Enforced **Invariant 6** (`synthesize` blocks decisive outcome statements without a single-use `ClaimPermit`).
  - Forwarded real-time barge-in events to playback exposure telemetry with word/frame offsets to trigger `RepairObligation` on interrupted decisive spans (**Invariants 7 & 8**).
- **LiveKit SIP Telephony Bridge & Caller Normalization (`apps/voice_worker/src/voice_worker/sip.py` & `apps/api_controller`):**
  - Implemented `normalize_e164_phone` supporting US (`+1...`), Peshawar landline (`091` -> `+9291...`), and Pakistani mobile (`03xx` -> `+923...`).
  - Implemented `extract_sip_participant_context` with safe `.get()` fallbacks for browser WebRTC sessions without SIP attributes.
  - Implemented `resolve_or_create_sip_caller` in `apps/api_controller/src/api_controller/commands.py` and `POST /v1/telephony/sip-inbound` with transaction-scoped advisory locking (`pg_advisory_xact_lock(hashtext(phone))`) preventing race conditions and duplicate resident profiles (**Finding H-01 / Invariant 9**).
  - Implemented `record_sip_disconnect` and `POST /v1/telephony/sip-disconnect`, returning RFC 9457 HTTP 404 Problem Details when the session does not exist (**Finding M-01**), updating `call_sessions.status` to `DISCONNECTED` while preserving active workflows, reconciliation, and repair obligations (**Invariant 12: Closing media does not close durable work**).
- **Telephony Infrastructure Templates (`infra/sip/`):**
  - `infra/sip/livekit-dispatch-rule.json`: Declarative dispatch rule for LiveKit Cloud built-in US local phone numbers (`lk number` + `lk sip dispatch create`).
  - `infra/sip/livekit-pk-trunk.json`: Inbound SIP trunk specification for Pakistani PSTN / GSM gateways.
  - `infra/sip/pjsip.conf` & `infra/sip/pjsip.conf.template`: Asterisk 20+ PJSIP configuration template for `envsubst` deployment (**Finding L-01**).
  - `infra/sip/extensions.conf`: Asterisk dialplan normalizing numbers and bridging to LiveKit with prefix guards for `+` and `92` (**Finding M-02**).
  - `infra/sip/README.md`: Telephony setup and operations guide with positional LiveKit CLI dispatch syntax.
- **Integration Test Suite (`tests/integration/test_phase9_telephony_and_gemini.py`):**
  - 10 integration and contract tests verifying E.164 normalization, safe attribute extraction, resident auto-resolution, media disconnect isolation, Gemini tool proposal routing, permit gating, barge-in repair, concurrent advisory locking, intent constraint persistence, 404 error handling, and model key validation.

---

## 2. Invariants & Rules Enforced

| Invariant / Rule | Implementation & Verification in Phase 9 |
| :--- | :--- |
| **Invariant 1: Accepted intent is durable** | `gemini_live.py` tool proposals map strictly to valid `intent_revisions` check constraints (`BOOK_APPOINTMENT`), persisting durably in PostgreSQL without constraint violations. |
| **Invariant 6: Speech requires a claim permit** | `GeminiLiveVoiceAdapter.synthesize` raises `PermissionError` when decisive or repair segments lack a single-use `ClaimPermit`. Verified in `test_gemini_live_claim_permit_enforcement_and_barge_in`. |
| **Invariant 7: Playback measured separately** | Gemini Live barge-in builds `PlaybackEventType.INTERRUPTED` telemetry with client frame and word indices. |
| **Invariant 8: Stale decisive audio creates durable repair** | Interrupted decisive spans during Gemini Live sessions construct exposure telemetry to trigger `RepairObligation` records in PostgreSQL. |
| **Invariant 9: PostgreSQL owns correctness** | Inbound SIP caller resolution uses `pg_advisory_xact_lock` to serialize concurrent caller creation into a single resident record. Verified in `test_concurrent_sip_inbound_advisory_lock_serializes_to_single_resident`. |
| **Invariant 11: Model proposes; deterministic code authorizes** | Gemini Live function calls (`schedule_appointment`, `reschedule_appointment`, `cancel_appointment`) are mapped strictly to `CandidateIntent` proposals evaluated by PostgreSQL command handlers. |
| **Invariant 12: Closing media does not close durable work** | When a caller hangs up the telephone call (`POST /v1/telephony/sip-disconnect`), `call_sessions.status` transitions to `DISCONNECTED`, while the active workflow aggregate remains `ACTIVE` in PostgreSQL. Verified in `test_sip_disconnect_preserves_durable_workflows`. |

---

## 3. Files Created and Modified

### Voice Worker & Telephony
- `apps/voice_worker/src/voice_worker/sip.py`: E.164 phone normalization (US, Peshawar 091, Pakistani mobile 03xx) and safe `SipParticipantContext` extraction.
- `apps/voice_worker/src/voice_worker/livekit.py`: Updated to integrate `sip.py` and preserve backward-compatible WebRTC participant extraction.
- `apps/voice_worker/src/voice_worker/adapters/gemini_live.py`: Real-time Gemini Live voice adapter with bilingual Urdu/English support, permit gating, `BOOK_APPOINTMENT` intent mapping, and `create_realtime_model()`.
- `apps/voice_worker/src/voice_worker/adapters/__init__.py`: Adapter package exports.
- `apps/voice_worker/src/voice_worker/adapter.py`: Added `get_voice_adapter` factory function.
- `apps/voice_worker/src/voice_worker/__init__.py`: Updated package exports.

### API Controller
- `apps/api_controller/src/api_controller/commands.py`: Added `resolve_or_create_sip_caller` with advisory locking and `record_sip_disconnect` with 404 Problem Detail check.
- `apps/api_controller/src/api_controller/main.py`: Added `POST /v1/telephony/sip-inbound` and `POST /v1/telephony/sip-disconnect` endpoints.
- `contracts/openapi.yaml`: Added OpenAPI contract definitions for `/v1/telephony/sip-inbound` and `/v1/telephony/sip-disconnect`.

### Telephony Infrastructure
- `infra/sip/livekit-dispatch-rule.json`: LiveKit Cloud dispatch rule for US local numbers.
- `infra/sip/livekit-pk-trunk.json`: Inbound SIP trunk specification for Pakistani relay.
- `infra/sip/pjsip.conf`: Asterisk PJSIP configuration template for Pakistani GSM/PSTN bridge.
- `infra/sip/pjsip.conf.template`: Environment variable template for Asterisk PJSIP deployment.
- `infra/sip/extensions.conf`: Asterisk dialplan normalizing numbers and bridging to LiveKit with `+` and `92` prefix guards.
- `infra/sip/README.md`: Telephony setup and operations guide with updated LiveKit CLI syntax.

### Automated Tests
- `tests/integration/test_phase9_telephony_and_gemini.py`: Comprehensive test suite expanded to 10 test cases covering concurrent locking, constraint persistence, and 404 Problem Details.

---

## 4. Exit-Gate Verification Results

| Verification Step | Command | Status | Output / Notes |
| :--- | :--- | :---: | :--- |
| **Ruff Format** | `python -m ruff format --check .` | **PASS** | 116 files verified and properly formatted. |
| **Ruff Linter** | `python -m ruff check .` | **PASS** | 0 errors across all packages, apps, research, and tests. |
| **Mypy Strict** | `python -m mypy --strict packages/ apps/ research/ database/ tests/` | **PASS** | Success: no issues found in 85 source files. |
| **Frontend TypeScript** | `pnpm --filter web typecheck` | **PASS** | `tsc --noEmit` exited with code 0. |
| **Pytest Full Suite** | `python -m pytest tests/ -v` | **PASS** | **95 passed** in 17.22s across unit, contract, and integration suites. |

---

## 5. System Status
- All implementation phases (**Phase 0 through Phase 9**) are fully implemented, audited, hardened, and verified against all 12 Invariants and the technology baseline.

## 6. Live Telephony Verification Addendum

The subsequent live-booking work fixed three issues found by isolated PostgreSQL end-to-end validation:
- The Gemini Live booking tool now stores the schema-valid initial change category `INITIAL`.
- A successful provider dispatch now enqueues `VERIFY_OPERATION` instead of leaving verification unscheduled.
- Claim authorization now loads `target_appointment_id` before checking the appointment's current resource version.

Validation results for this addendum:
- Five no-chaos requests to the local provider simulator measured **51.672–78.632 ms** (mean **64.231 ms**) against isolated simulator PostgreSQL.
- An isolated hidden-commit/correction trace measured **121.016 ms** from provider commit to receipt and **67.464 ms** from receipt to permit (**188.480 ms** combined). Permit creation to consumption was **86.136 ms**. The full intent-revision-to-permit-consumption interval, including hidden-commit reconciliation and replacement dispatch, was **514.583 ms**.
- The same isolated environment verified permit-backed booking speech, persisted caller/assistant utterances, a cross-call Urdu reschedule, and a cross-call Roman Urdu cancellation.
- `mypy --strict` passed for 36 changed Python source files; targeted Ruff and formatting checks passed. Unit and contract tests passed (**28 passed**); the DB-free unit/Phase 9 selection passed (**34 passed, 3 deselected**).
- Repository-wide Ruff and format checks remain blocked by existing issues in `scripts/smoke_test_gemini_live.py` (E402, UP041, and formatting). The full integration suite was not run because its fixtures truncate the shared database.

The requested historical call cannot be timed end-to-end: its intent/provider/receipt/permit trace records were not persisted. At initial inspection the shared database had **8 ACTIVE** call sessions; after the user confirmed these were stale test rows, all eight were ended through the telephony disconnect endpoint, preserving durable workflows.

After that confirmation, migrations 004–005 were applied to the shared database (head `005_unknown_telephony_exposure`) and all four host-run services were restarted. The `/healthz` endpoints for ports 8000, 8001, 8002, and 8010 returned HTTP 200; the durable worker reported its 50 ms poll loop running. The voice worker logged successful LiveKit Cloud worker registration. Its startup log also showed a one-time 667 ms event-loop stall while the LiveKit SDK created an SSL context; this occurred during startup, not in the measured booking trace.

## 7. Live Rental Intake & Internal-Error Fix — Current Verification

The follow-up live-call fix and rental receptionist flow were implemented without changing the commit-aware authorization path:
- Native Gemini Live progress speech now uses `AgentSession.generate_reply()` with verbatim, non-committal instructions instead of the unsupported `session.say()` path. Consequential confirmation remains permit-gated.
- A shared voice-worker HTTP client avoids recreating clients on every tool call. The API normalizes ISO and relative appointment inputs (including `3pm`, `tomorrow at 3pm`, and `next Monday morning`) into timezone-aware UTC timestamps; incomplete or invalid values return structured clarification responses.
- SIP inbound context now includes the existing resident profile and active appointments. A call-scoped profile endpoint persists name/unit details, and booking tools return structured missing-intake details rather than surfacing raw internal errors. Rescheduling validates missing date/time arguments before submission.
- Residential service types are validated and propagated through the controller, durable worker, provider adapter, and simulator. Provider truth metadata is JSON-serialized correctly, and receipt resource versions remain aligned with the authoritative appointment.
- Phase 9 integration tests now disconnect their own synthetic active call sessions while preserving durable workflows.
- No migration was needed; the application remains compatible with the applied resident and provider-booking ownership columns in migrations 004–005.

Verification after restarting the four services:
- `python -m pytest tests\unit tests\contract tests\integration\test_phase9_telephony_and_gemini.py -q`: **55 passed**.
- The post-restart rental booking trace `test_live_rental_intake_to_provider_receipt_and_claim_permit`: **1 passed**. It verifies unknown-caller intake, profile persistence, provider booking, a `SATISFIED` receipt, and consumed `ClaimPermit`.
- `mypy --strict packages\ apps\ research\ database\ tests\`: passed, no issues in 91 source files.
- Ruff lint and format checks passed for all touched Python files (14 files).
- Repository-wide `ruff check .` and `ruff format --check .` still report only pre-existing findings in `scripts/smoke_test_gemini_live.py` (E402, UP041, and formatting); that unrelated script was not changed.
- Restarted service health checks all returned HTTP 200: provider simulator `8010`, API controller `8000`, durable worker `8002`, and voice worker `8001`. The voice-worker startup log recorded successful registration of `mira-voice-receptionist` with `wss://mira-xelv4t1y.livekit.cloud`.
- Five remaining active sessions belonging to fixed SIP test fixtures were disconnected through the telephony endpoint; a follow-up PostgreSQL check found zero active sessions for those fixtures.
- Successful trace: incomplete caller intake is clarified, the completed rental profile is saved, the provider booking is verified, then the permit is consumed before decisive confirmation. Expected safe failure: missing required booking details produce `NEEDS_CLARIFICATION` and do not accept an intent or authorize decisive speech.

Scope limitation: `RECEPTIONIST_PERSONA` supports only `rental_property`. Dental/patient workflows and dental service categories remain excluded by the repository's explicit residential-maintenance-only domain boundary. The post-restart end-to-end test exercises the controller, workers, simulator, and PostgreSQL; no live PSTN caller was placed during this verification. Historical per-call timing for the earlier reported call remains unavailable because its trace records were not persisted.

## 8. Live-Call Startup, Intake & Reschedule UX

- LiveKit room connection, SIP caller/context lookup, and Gemini `AgentSession.start` now launch together through `asyncio.gather`. The inbound lookup timeout is bounded to one second; the personalized greeting starts immediately after all startup tasks complete. Transcripts arriving during startup wait until the call context is persisted before writing utterances.
- SIP inbound exposes the call-bound `resident` (`name`, `unit`), `is_new`, and active appointments with provider booking ID and current `lock_version`, while preserving the previous `resident_profile` response field.
- MIRA greets returning callers by first name, greets new callers without a placeholder name, asks for intake one field at a time, and has a dedicated `save_resident_profile` tool that persists name/unit before collecting the issue and time.
- Tool calls emit at most one holding phrase per caller turn, only after 300 ms. Mutations poll resolution every 100 ms for at most eight seconds, publish only after an applicable permit is available, speak the permit-rendered sentence, and return final structured details only after the permit is consumed and playback is recorded. Time-only reschedules inherit the active appointment's date, provider ID, service type, target ID, and resource version.
- Ambiguous timeout remains `UNKNOWN` rather than being mislabeled unavailable. Permit-backed deterministic speech is retained instead of allowing Gemini to improvise decisive booking outcomes.

Validation for this update:
- `python -m pytest tests\unit tests\contract tests\integration\test_phase9_telephony_and_gemini.py::test_live_rental_intake_to_provider_receipt_and_claim_permit -q`: **48 passed**. The DB E2E persisted a new caller's name/unit, completed a verified plumber booking, consumed its permit, then rescheduled the same appointment to 4 PM with the same provider booking ID and a higher appointment version.
- `mypy --strict packages\ apps\ research\ database\ tests\`: passed, no issues in 93 source files.
- Ruff lint/format checks passed for all touched Python files; PowerShell parsing passed for the live startup script.
- The E2E test asserts the incoming profile fields and appointment version context; separate unit tests cover personalized greeting, startup-task concurrency, one-per-turn progress, and time-only reschedule inheritance.
- Restarted `provider_simulator`, `api_controller`, `durable_worker`, and `voice_worker`. Each `/healthz` returned HTTP 200; voice-worker logs confirmed `mira-voice-receptionist` registered to `wss://mira-xelv4t1y.livekit.cloud`. The configured runtime persona is `rental_property` for Oakwood Residential Properties.
- No live PSTN/Gemini audio call was placed, so greeting-to-first-audio latency was not measured on a real call.

## 9. Recent Live-Call Trace & Turn-Ordering Follow-up

This follow-up supersedes the Section 8 tool-progress and confirmation execution details. The latest persisted call trace contained one booking operation and one confirmed appointment; the repeated “I am booking” behavior was assistant progress speech, not duplicate provider writes.

### Persisted timings (UTC)

| Event | Timestamp |
| :--- | :--- |
| Intent revision row created | `2026-11-28T16:17:18.755710Z` |
| Intent accepted workflow event | `2026-11-28T16:17:18.799902Z` |
| Provider attempt started | `2026-11-28T16:17:18.925044Z` |
| Provider simulator commit | `2026-11-28T16:17:19.578396Z` |
| Provider attempt finished (`HTTP 200`) | `2026-11-28T16:17:19.605062Z` |
| `SATISFIED` receipt created | `2026-11-28T16:17:19.753889Z` |
| Claim permit issued | `2026-11-28T16:17:19.834930Z` |
| Claim permit consumed | `2026-11-28T16:17:25.072746Z` |

- Intent revision to provider commit: **822.686 ms**.
- Provider attempt duration: **680.018 ms**; simulator commit to attempt completion: **26.666 ms**.
- Provider commit to receipt creation: **175.493 ms**; intent revision to receipt: **998.179 ms**.
- Receipt creation to permit issue: **81.041 ms**; intent revision to permit issue: **1,079.220 ms**.
- Permit issue to consumption: **5,237.816 ms**; intent revision to consumption: **6,317.036 ms**.

The long post-permit delay came from the voice tool awaiting generated progress/confirmation speech before returning its tool response. The Gemini Live instruction that the application had already greeted the caller and must not repeat the greeting also conflicted with a caller repeat request, plausibly triggering “I can’t repeat that.” The greeting was issued without first waiting for the SIP caller audio track subscription, so its first audio could race media readiness.

### Changes

- `apps/voice_worker/src/voice_worker/main.py` waits for the caller audio track and a 300 ms settle period before its single opening greeting. No `generate_reply()` runs inside a function-tool coroutine. Mutation tools poll resolution every 50 ms for up to 3.5 seconds, publish/consume a current permit, then return the exact permit-rendered `confirmation_text` for Gemini to speak after the tool response. A timeout or transport ambiguity returns `VERIFICATION_DELAYED` with explicit do-not-retry/no-outcome instructions.
- Matching tool calls within one caller turn share an in-flight or cached result. Time-only reschedules retain the existing appointment context. A lightweight playback tracker records `COMPLETED` only when assistant transcript text matches the permit-rendered text, otherwise records partial/unknown exposure; user interruption is recorded as `INTERRUPTED` through the playback-events endpoint.
- `apps/voice_worker/src/voice_worker/adapters/gemini_live.py` now allows calm repetition/clarification when requested and forbids automatic retries, progress loops, and decisive claims without permit-rendered text.
- `research/provider_simulator/src/provider_simulator/main.py` now reuses a lifespan-owned `asyncpg` pool rather than opening and closing a database connection for every provider request. The no-chaos endpoint path has no artificial sleep. A read-only post-restart simulator query measured **158.6 ms** on the first request (cold connection/client warmup), then **5.5–6.0 ms** on the next four; this was not a booking-write benchmark.
- `apps/durable_worker/src/durable_worker/main.py` warms its persistent provider HTTP connection during startup using the simulator health endpoint. The worker logs either a successful warmup or an explicit warning if the simulator is unavailable.
- No migration or provider truth-log deletion was performed. The confirmed live appointment was preserved.

### Verification & runtime

- `python -m pytest -q tests\unit tests\contract`: **50 passed**.
- Focused orchestration and receptionist-instruction tests: **9 passed**.
- `ruff check` and `ruff format --check` passed on all seven changed Python source/test files.
- `mypy --strict` passed on all seven changed Python source/test files.
- A synthetic no-chaos provider booking took **121.6 ms** with a new client, then **10.3–45.5 ms** across three warmed booking writes; every synthetic appointment was cancelled afterward. The durable worker's startup log confirmed its persistent provider connection was warmed. The test data is synthetic and has no active simulator bookings.
- Ten stale `ACTIVE` SIP test sessions (older than a day and with no persisted utterances) were disconnected via `POST /v1/telephony/sip-disconnect`; all ten now report non-active status. Durable workflows were not ended.
- Restarted provider simulator, API controller, durable worker, and voice worker. All four `/healthz` endpoints returned **HTTP 200**; durable worker reported `worker_loop=running`; the voice worker logged registration of `mira-voice-receptionist` with `wss://mira-xelv4t1y.livekit.cloud`.
- No new live PSTN call was placed after the changes. The unit/contract checks and service health/registration were verified, but a post-fix live audio greeting and provider booking-write latency remain to be confirmed on the next call.

## 10. Cross-Call Reschedule Repair

### Trace diagnosis

The latest callback (`2026-11-28T17:47:19.417621Z`–`17:50:50.318561Z`) never reached intent acceptance:

| Event | Timestamp (UTC) | Result |
| :--- | :--- | :--- |
| Callback caller lookup | `17:47:19.460458Z` | Resident resolved; two active appointments |
| Appointment lookup tool | `17:47:36.127Z`–`17:47:36.587Z` | 460 ms; returned plumbing and electrical |
| First reschedule tool | `17:47:49.254Z`–`17:47:49.283Z` | 29 ms; returned before any API revision |
| Second reschedule tool | `17:48:02.190Z`–`17:48:02.235Z` | 45 ms; returned before any API revision |
| Unsupported “processing” statement | `17:48:09.810Z` | 7.575 s after the second tool returned |

The callback workflow remained at revision 0 with **zero** revisions, operations, reconciliation jobs, receipts, and permits. API logs show the appointment GET but no revision POST; durable-worker and simulator logs show no reschedule dispatch. The voice handler required exactly one cached appointment, while the API command independently required exactly one resident appointment. The tool schema had no target selector, so Gemini could not submit the caller’s selection and then described the rejected request as processing.

The prior plumber booking did complete safely: its `SATISFIED` receipt was created at `17:46:37.588168Z`, its permit was created at `17:46:37.692397Z`, and the permit was consumed at `17:46:38.032595Z`. The saved plumber slot is 10:00 Asia/Karachi, while the callback transcript said 10:00 p.m.; no change was made to that live appointment during diagnosis.

### Changes

- Voice reschedule/cancel handlers now fetch the current appointment list through the call-bound API on every mutation. They accept a selected appointment ID or service type, inherit the latest appointment ID, provider booking ID, service, date, and version, and ask for clarification instead of choosing by list order.
- API intent acceptance now validates that the selected target is a current, confirmed, unmodified appointment owned by the workflow’s resident. It rejects foreign/missing targets, mismatched service/provider IDs, and stale resource versions before accepting an `IntentRevision`.
- Reschedule, cancellation, and booking share blocking resolution polling at **100 ms** intervals. The tool returns only after a permit is available and consumed; it never speaks inside the executing tool coroutine. The Gemini instructions prohibit asynchronous promises and automatic retries. Unresolved outcomes remain `UNKNOWN`/`VERIFICATION_DELAYED`; only a verified violated receipt yields `UNAVAILABLE`.
- Permit-rendered confirmation text is returned only after publication consumes the `ClaimPermit`; playback state is tracked for subsequent completion/interruption telemetry.
- Durable-worker and provider-simulator reschedule paths were not changed: the existing paths already enforce resident ownership, provider booking identity, and resource-version checks. The integration test exercises them across distinct call sessions.

### Verification & runtime

- The Phase 9 PostgreSQL E2E now makes two calls from one synthetic caller, books plumbing, adds a second electrical appointment, verifies an unowned target is rejected without creating a revision, then reschedules only the selected plumbing appointment from the callback. It asserts completion under **2 seconds**, `SATISFIED` receipt, consumed permit, stable provider booking ID, updated PostgreSQL time, and incremented appointment version. Test call sessions are disconnected and removed during cleanup.
- `python -m pytest tests\unit tests\contract tests\integration\test_phase9_telephony_and_gemini.py -q`: **63 passed**.
- `mypy --strict packages\ apps\ research\ database\ tests\`: passed for **93 source files**.
- `ruff check` and `ruff format --check` passed on all seven touched Python files. Repository-wide Ruff remains blocked by pre-existing syntax errors in `scripts/smoke_test_gemini_live.py`; that unmodified file was left alone.
- Restarted all four Python services using the exact listener PIDs. Provider simulator, API controller, durable worker, and voice worker `/healthz` endpoints each returned **HTTP 200**. Durable worker reported its loop running and provider connection warmed; the voice worker registered `mira-voice-receptionist` with `wss://mira-xelv4t1y.livekit.cloud`.
- No new live PSTN call was placed. The database/simulator E2E verifies the reschedule protocol; real-call audio and caller confirmation of the 10 p.m. versus saved 10 a.m. slot remain unverified.

## 10. Pashto Phone-Call Test Readiness

- Added Pashto and Roman Pashto handling to the Gemini Live instructions, script/keyword language detection, Pashto opening greeting, and interruption classification. The worker starts in the configured `MIRA_DEFAULT_LANGUAGE`; local `.env` is set to `PASHTO` for the requested call test.
- Added deterministic Pashto progress, unknown, confirmed, rescheduled, cancelled, compensated, and escalated templates. Pashto is carried with the accepted intent revision and selected by the durable worker; consequential appointment speech remains ClaimPermit-backed.
- Configured the Gemini API session for `gemini-3.8-live`, BCP-47 `ps`, API `v1beta`, and blocking tool calls. Blocking tool behavior preserves the prior requirement that the model waits for durable operation resolution.
- Fixed local Compose voice-worker API routing and durable-worker simulator routing so the containerized call and booking path uses service DNS instead of container-local `localhost`.
- No database migration or production/AWS deployment was made.

### Verification

- `python -m pytest tests\unit tests\contract tests\integration\test_phase9_telephony_and_gemini.py -q -k "not live_rental_intake_to_provider_receipt_and_claim_permit"`: **79 passed**.
- `python -m pytest tests\integration\test_phase9_telephony_and_gemini.py::test_gemini_live_proposal_persists_to_postgresql_intent_revisions -q`: **1 passed**; Pashto was persisted on the accepted revision.
- `python -m pytest tests\integration\test_phase9_telephony_and_gemini.py::test_live_rental_intake_to_provider_receipt_and_claim_permit -q`: **1 passed** after fixing Compose service routing; provider booking, receipt, and permit flow verified.
- `python -m mypy --strict packages\ apps\ research\ database\ tests\`: passed for **96 source files**.
- Ruff lint passed on all changed Python files. Formatting checks passed on changed Python files except `apps/durable_worker/src/durable_worker/engine.py`, which still has an unrelated pre-existing formatting discrepancy at line 253.
- `docker compose config --quiet`: passed. API controller, voice worker, durable worker, and provider simulator `/healthz` endpoints returned **HTTP 200**. Voice worker registered `mira-voice-receptionist` with LiveKit Cloud using Gemini 3.8 Live and Pashto defaults.
- No live phone call was placed. Real phone-audio recognition, pronunciation quality, and the still-configured inbound DID/dispatch behavior remain to be confirmed in a caller test.
