# Engineering Specification Master — Commit-Aware Voice Agent

This document consolidates the concrete architectural, data, API, UI, voice, and testing specifications extracted from the implementation blueprint and architecture diagrams.

---

## 1. End-to-End Architecture & Process Boundaries

```text
[Next.js Browser Client :3000]
   ├── WebRTC Audio + Playback ACKs ──> [LiveKit Server :7880] <──> [Voice Worker :8001]
   └── HTTP Commands / SSE / WS ───────> [FastAPI Controller :8000] <───┘ (Candidate Intents)
                                                │
                        ┌───────────────────────┼───────────────────────┐
                        ▼                       ▼                       ▼
              [PostgreSQL :5432]        [Redis :6379 (Opt)]     [Durable Worker :8002]
              (Authoritative Truth)     (Hints / Fanout Only)   (SKIP LOCKED Leases)
                                                                        │
                                                                        ▼
                                                             [Provider Adapter / Simulator :8010]
                                                                        │
                                                                        ▼
                                                             [Simulator PostgreSQL :5433]
                                                             (Append-Only Commit Truth Log)
```

### Runtime Process Responsibilities
| Process | Owns | Must Never Do |
| :--- | :--- | :--- |
| **`web` (`:3000`)** | Next.js UI (17 screens), LiveKit browser SDK, client playback telemetry (`queued`/`started`/`stopped`/`completed`), TanStack Query read cache. | Write directly to PostgreSQL or infer verified booking state from optimistic UI / tool responses. |
| **`api-controller` (`:8000`)** | Signed demo session issuance, Pydantic input validation, `AcceptIntentRevision` & local commit transactions, queries, SSE/WS event projections. | Hold PostgreSQL row locks while awaiting LLM, TTS, LiveKit, or provider network calls. |
| **`voice-worker` (`:8001`)** | LiveKit room connection, VAD/turn detection, `VoiceAdapter` (STT -> typed intent LLM -> deterministic speech scheduler -> TTS), barge-in pause/stop. | Call external booking providers directly or emit free-form decisive outcome sentences. |
| **`durable-worker` (`:8002`)** | `FOR UPDATE SKIP LOCKED` job leasing, outbound dispatch (`DISPATCH_RECORDED` before send), verification, reconciliation, compensation, repair consumer, outbox delivery. | Blindly retry an ambiguous external mutation before checking provider status/postconditions. |
| **`provider-simulator` (`:8010`)** | Synthetic external booking API + separate `simulator-postgres` append-only commit log + P0–P9 fault barriers. | Share database credentials or controller belief state with the production verifier. |

---

## 2. Decisive Hidden-Commit Trace (Canonical Acceptance Test)
Every subsystem must work together to pass this exact 18-step trace:
1. Create synthetic `Actor`, `Resident`, `MaintenanceTicket`, and empty `Workflow`.
2. Caller requests 3 PM appointment -> `AcceptIntentRevision` commits `revision 1` in PostgreSQL.
3. `PrepareOperation` creates `Operation A` with stable `operation_id`, normalized `request_hash`, and `idempotency_key`.
4. Worker persists `processing_phase = 'DISPATCH_RECORDED'` and `operation_attempts` row, then commits **before** sending HTTP request.
5. `provider-simulator` commits the 3 PM appointment to its append-only truth log.
6. Fault barrier `P3` (`after_commit_before_response`) drops the HTTP response.
7. Worker records `effect_knowledge = 'UNKNOWN'`, `processing_phase = 'RECONCILING'`—does **not** resend the create request.
8. Caller interrupts and requests 4 PM -> `AcceptIntentRevision` locks `workflows` row, commits `revision 2`, marks `Operation A` `applicability = 'SUPERSEDED'`, invalidates any queued/unpublished revision-1 `ClaimPermit`s, and schedules reconciliation.
9. Reconciliation worker queries provider status/postcondition endpoint and discovers the 3 PM effect (`effect_knowledge = 'PRESENT'`).
10. Domain policy executes atomic reschedule (if provider supports it) or linked `COMPENSATE_OPERATION` (cancel 3 PM) + new `CREATE` operation (book 4 PM) under `revision 2`.
11. Independent verifier inspects authoritative state for desired 4 PM slot and absence/cancellation of 3 PM slot -> persists `revision 2` `SATISFIED` `VerificationReceipt` with `observed_resource_version`.
12. Speech policy issues one single-use `ClaimPermit` bound to `revision 2` and the `SATISFIED` receipt.
13. Speech scheduler rechecks permit validity, renders deterministic 4 PM confirmation template, and publishes audio segment to LiveKit.
14. Browser client records `queued`, `started`, and `completed` playback events.
15. Independent oracle reads `simulator-postgres` truth log, scripted final intent (`4 PM`), and playback ACKs -> grades `correction_success = true`, `duplicate_effect = false`, `stale_confirmation = false`.

---

## 3. Orthogonal Operation State Dimensions (`packages/domain`)
Persist all four fields separately on `operations`:
- **`processing_phase`:** `DRAFT` | `READY` | `DISPATCH_RECORDED` | `RESPONSE_RECEIVED` | `VERIFYING` | `RECONCILING` | `COMPENSATING` | `TERMINAL`
- **`effect_knowledge`:** `NOT_ATTEMPTED` | `ABSENT` | `PRESENT` | `PARTIAL` | `UNKNOWN` | `COMPENSATED`
- **`applicability`:** `CURRENT` | `SUPERSEDED` | `REUSABLE` | `INCOMPATIBLE`
- **`speech_eligibility`:** `BLOCKED` | `PROGRESS_ONLY` | `CLAIM_PERMITTED` | `REPAIR_REQUIRED`

---

## 4. Mutation & Error Contracts (`contracts/openapi.yaml`)
### Consequential Command Payload
```json
{
  "command_id": "uuid",
  "workflow_id": "uuid",
  "expected_intent_revision": 2,
  "expected_resource_version": 7,
  "command": {
    "type": "reschedule_appointment",
    "appointment_id": "uuid",
    "requested_start": "2026-09-24T16:00:00+05:00",
    "requested_end": "2026-09-24T16:30:00+05:00",
    "timezone": "Asia/Karachi"
  },
  "candidate_source": {
    "utterance_id": "uuid",
    "model": "pinned-model-id",
    "prompt_hash": "sha256",
    "audio_start_ms": 18420,
    "audio_end_ms": 21680,
    "transcript_version": 11
  }
}
```

### RFC 9457 Conflict Error (`409 Conflict`)
```json
{
  "type": "https://example.invalid/problems/stale-intent-revision",
  "title": "Stale intent revision",
  "status": 409,
  "detail": "Expected revision 2 but revision 3 is current.",
  "instance": "/v1/workflows/00000000-0000-0000-0000-000000000001/revisions",
  "trace_id": "otel-trace-id",
  "retryable": false,
  "current_revision": 3
}
```

---

## 5. Local Docker Compose Ports & Profiles
- `web`: `3000`
- `api-controller`: `8000`
- `voice-worker`: `8001`
- `durable-worker`: `8002`
- `provider-simulator`: `8010`
- `postgres` (app DB): `5432` (or host override `15432`)
- `simulator-postgres` (truth DB): `5433`
- Optional profile `media`: `livekit` (`7880`, `7881`, `7882/udp`)
- Optional profile `local-voice`: `local-llm` (`11435 -> 8080`)
- Optional profile `redis`: `redis` (`6379` internal)
- Optional profile `observability`: `otel-collector` (`4317`/`4318`), `prometheus` (`9090`), `grafana` (`3001`)
