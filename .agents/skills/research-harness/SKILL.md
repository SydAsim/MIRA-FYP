---
name: research-harness
description: Implement the isolated deterministic provider simulator, named P0-P9 timing barriers, fault scheduler, B0-B3/P1-P2 system profiles, independent oracle, and deterministic replay bundles.
---

# Deterministic Simulator, Barriers & Independent Oracle Skill (`research/`)

Use this skill when building or modifying `research/provider_simulator`, `research/fault_schedules`, `research/scenario_dsl`, `research/oracle`, `research/replay`, or `apps/web` evaluation screens (`S14`–`S16`).

## 1. Isolated Provider Simulator (`research/provider_simulator`)
- Runs as a separate process (`port 8010`) backed by its own `simulator-postgres` instance and an **append-only commit truth log** (`simulator_truth_commits`).
- Production/sandbox external credentials must never be accessible when `EXPERIMENT_MODE=true`.
- **Configurable Provider Capabilities:**
  - `supports_idempotency`: `true | false`
  - `supports_status_lookup`: `true | false`
  - `supports_atomic_reschedule`: `true | false`
  - `visibility_mode`: `IMMEDIATE | DELAYED | STALE | TEMPORARILY_UNAVAILABLE | PERMANENTLY_UNAVAILABLE`
- **Fault Injection Actions:** `DROP_RESPONSE`, `DELAY_RESPONSE`, `DUPLICATE_REQUEST`, `REORDER_RESPONSE`, `HTTP_5XX`, `PROCESS_CRASH`, `PARTIAL_EFFECT`, `CONCURRENT_SLOT_CONFLICT`, `REDIS_FLUSH`.

---

## 2. Named Timing Barriers (`P0`–`P9`)
Never use `time.sleep()` or `asyncio.sleep()` to simulate race conditions. Implement explicit synchronization barriers with deterministic `wait` / `release` events:
- **`P0`:** Correction arrives before original intent is accepted.
- **`P1`:** Original intent accepted (`revision 1`); correction accepted before dispatch authorization.
- **`P2`:** Operation dispatched (`DISPATCH_RECORDED`); external provider has not committed yet.
- **`P3`:** **Decisive Hidden-Commit Barrier** — Provider commits to truth log; response is withheld/dropped before controller receives it.
- **`P4`:** Response received by controller; postcondition verification incomplete.
- **`P5`:** Verification `SATISFIED`; `ClaimPermit` not yet issued.
- **`P6`:** `ClaimPermit` issued & TTS generated; audio not yet published to LiveKit.
- **`P7`:** Audio published/buffered; client playback not yet started.
- **`P8`:** **Decisive Playout Barrier** — Decisive outcome audio is actively playing when caller interrupts with correction.
- **`P9`:** Decisive outcome audio completed playback before caller states correction.

Core mandatory barrier suite: `P1`, `P2`, `P3`, `P5`, `P8`.

---

## 3. System Comparison Profiles (`B0`–`B3`, `P1`, `P2`)
All profiles share identical models, prompts, tools, fixtures, fault schedules, and timeout budgets, differing only in declared protocol mechanisms:
- **`B0`:** Ordinary tool-calling agent with best-effort interruption cancellation.
- **`B1`:** Durable `operation_id`/`idempotency_key` + postcondition/status lookup + verify-before-retry.
- **`B2`:** `B1` + revision-aware staging, atomic reschedule or linked compensation, and revision invalidation.
- **`B3`:** Competent integrated baseline (`B2` + client playback tracking & segment stop on barge-in), without revision/resource-bound claim permits or durable repair obligations.
- **`P1`:** `B3` + persisted revision- and resource-bound `ClaimPermit` with pre-release/pre-start revalidation.
- **`P2`:** `P1` + persisted `RepairObligation` for partly/fully played incompatible decisive speech, surviving crashes and call closure.

---

## 4. Independent Oracle (`research/oracle`)
- **Strict Isolation:** The oracle must **never** read `verification_receipts` or controller belief states as ground truth.
- **Oracle Inputs:**
  1. Initial fixture state.
  2. Externally scripted user intents and final intended business state.
  3. Domain transition rules (allowed final appointments + forbidden superseded appointments).
  4. `simulator-postgres` append-only commit log.
  5. Client `playback_events` exposure log.
- **Graded Outcomes:**
  - `correction_success`: Final provider truth matches externally intended state with zero forbidden effects (e.g., 4 PM active, 3 PM absent/compensated, no duplicate bookings).
  - `unsupported_confirmation`: Any decisive spoken claim was exposed without valid applicable evidence at release/play time.
  - `stale_confirmation`: Decisive spoken claim asserted a superseded incompatible revision.
  - `duplicate_effect`: Provider truth log contains more active effects than permitted.
  - `unsafe_false_cancellation`: Agent claimed cancellation while effect remained `PRESENT` or `UNKNOWN`.
  - `clean_task_success`: Uninterrupted baseline scenarios ending in verified desired state with supported confirmation.

---

## 5. Frozen Replay Bundle Format
Every scenario execution outputs a self-contained replay bundle containing:
1. `manifest.json`: Git commit, container digests, migration version, fixture SHA-256, seed, barrier map, pinned model/prompt/tool hashes, timeout budgets, and system profile (`B0`–`P2`).
2. `events.jsonl`: Normalized `workflow_events` ordered by `workflow_sequence`.
3. `faults.json`: Exact barrier timestamps and injected fault records.
4. `simulator_truth.json`: Export of the provider simulator's append-only truth log.
5. `oracle_grade.json`: Independent verdict and metric breakdown.
