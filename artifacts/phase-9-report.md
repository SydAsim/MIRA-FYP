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
