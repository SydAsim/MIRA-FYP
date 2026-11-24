---
name: frontend-ui-spec
description: Implement the Next.js App Router frontend (S01-S17), Indigo Intelligence design system, shared components, OpenAPI-generated TypeScript/Zod contracts, and Playwright E2E test suite.
---

# Frontend UI Specification Skill (`apps/web`)

Use this skill when building or modifying `apps/web` or `tests/e2e`.

## 1. Visual System & Shell
- **Framework:** Next.js App Router, React 19, TypeScript strict mode, Tailwind CSS v4, TanStack Query, Zod, LiveKit Browser SDK.
- **Typography & Palette:** `Geist` headings/labels, `Inter` body/tables, `JetBrains Mono` IDs/hashes/JSON payloads. Primary `#5D5FEF`, background `#F9FAFB`, cards `#FFFFFF`. Status colors: Emerald (verified/`SATISFIED`), Amber (`UNKNOWN`/pending/reconciling), Red (`VIOLATED`/failed/urgent handoff), Violet (protocol metadata).
- **Layout:** `AppSidebar` (260px desktop, collapsible tablet, drawer/bottom nav mobile) + `TopBar` (title, `GlobalSearch` by exact ID, connection status, notifications, synthetic actor badge) + `EnvironmentBanner` (red when `EXPERIMENT_MODE=true`, amber when provider/verifier degraded).
- **Data Rules:** Generate TypeScript types from `contracts/openapi.yaml` and validate API payloads with Zod. TanStack Query caches reads only; mutations send `expected_intent_revision` or `expected_resource_version` and display `ConflictDialog` on HTTP 409.

---

## 2. Reusable Component Inventory
Build these primitives first so screens share consistent semantics:
- `MetricCard`, `MetricDefinitionPopover`, `ConfidenceInterval`
- `StatusChip`, `ThreeValuedResult`, `FreshnessBadge`, `ApplicabilityBadge`
- `RevisionBadge`, `OperationIdentity`, `ReceiptLink`, `ClaimPermitLink`
- `EventTimeline`, `TimelineTrack`, `CausalEdge`, `BarrierMarker`, `RawEventDrawer`
- `AppointmentForm`, `ConflictDialog`, `ExpectedVersionField`
- `TranscriptViewer`, `AudioSegmentBar`, `PlaybackSpan`, `RepairAlert`
- `DataTable`, `FilterBar`, `Pagination`, `ExportMenu`
- `EmptyState`, `DegradedState`, `RecoveringState`, `ProblemDetailsPanel`
- `ExperimentManifest`, `ArmSelector`, `FaultScheduleBuilder`, `ReplayCommand`

---

## 3. Complete 17-Screen Route Map

### Caller Journey (`S01`–`S03`)
- **`S01` `/` (Landing & Consent):** Explains synthetic prototype, requires explicit microphone/recording consent checkbox before enabling `Start conversation`, calls `GET /v1/public/config` and `POST /v1/calls` (idempotent against double-click; creates `call_id` before LiveKit room join). States: *"Consequential outcomes are confirmed only after verification."*
- **`S02` `/call/[callId]` (Live Voice Session):** LiveKit audio controls (mute, speaker, end call), elapsed time, transcript drawer, safe progress caption, and compact state drawer displaying `conversation_phase`, `current_revision`, and the 4 orthogonal operation dimensions + `RepairAlert` badge. Posts playback exposure events (`POST /v1/calls/{id}/playback-events`) and subscribes to `WS /v1/calls/{id}/timeline`.
- **`S03` `/call/[callId]/summary` (Call Outcome Summary):** Reads `GET /v1/calls/{id}/summary`. Renders 5 explicit variants: `RESOLVED_VERIFIED`, `RESOLVED_REFUSED`, `UNRESOLVED_RECOVERING`, `HANDOFF_CREATED`, `REPAIR_PENDING`. Visually separates superseded historical requests (e.g., 3 PM) from current verified state (e.g., 4 PM).

### Operations (`S04`–`S13`)
- **`S04` `/dashboard` (Operations & Research Health):** KPI cards with denominators & time ranges (clean task success, correction success, unsupported confirmation rate, unresolved count, stale confirmation rate, p95 response latency, overdue repairs), charts (calls/day, P0–P9 distribution, outcomes by arm), active recovery queue.
- **`S05` `/calendar` (Appointment Calendar):** Day/week/month views. Confirmed appointments render solid emerald; `UNKNOWN` operations render striped amber placeholders (never fake confirmed blocks). Mutations require `expected_resource_version`.
- **`S06` `/appointments` (Appointment List):** Server-side paginated table with URL-synced filters (`date`, `status`, `freshness`, `reconciliation_required`) and UTC + IANA timezone CSV export.
- **`S07` `/appointments/[appointmentId]` (Appointment Detail):** Authoritative state, `lock_version`, linked workflow/revision, `effect_ledger` history, verification receipts, linked compensation operations (history is never erased), and audit events.
- **`S08` `/residents` & `S09` `/residents/[residentId]`:** Synthetic resident directory and profile tabs (overview, appointments, tickets, notes/preferences, calls, workflow history). Explicitly excludes allergy/medical fields; labels all records as synthetic demo data.
- **`S10` `/notes` (Scoped Notes & Preferences):** Categories (`scheduling_preference`, `access_instruction`, `maintenance_context`, `communication_preference`, `follow_up`), provenance (`HUMAN`, `CALL_EXTRACTED`, `SYSTEM`), utterance span, and `superseded_at` tracking.
- **`S11` `/calls` (Call History):** Separates `media_status` from `business_resolution`, shows revision count, handoff flag, and links to summary, trace, transcript, and replay bundle.
- **`S12` `/calls/[callId]/trace` (Workflow Trace & Replay):** Primary demonstration screen. Multi-track synchronized timeline (utterances, revisions, candidate intents, operation dimension transitions, provider send/commit/response, receipts, permits, audio segments, playback ACKs, repairs, barriers, oracle grade) + right-hand inspector + replay command copy & B3/P1/P2 overlay.
- **`S13` `/handoffs` (Human Handoff Queue):** Lists unresolved workflows with `known_facts`, `unknown_facts`, linked operations, SLA deadline, and actions (`acknowledge`, `add_note`, `link_observed_state`, `resolve` requiring evidence or explicit administrative closure).

### Research & Configuration (`S14`–`S17`)
- **`S14` `/evaluation` (Evaluation Overview):** Compares `B0`–`B3`, `P1`, `P2` with raw numerators/denominators, confidence intervals, exclusions, timeouts, and category/fault/timing breakdowns.
- **`S15` `/evaluation/runs/[runId]` (Run Detail):** Displays frozen manifest hashes, model/simulator/oracle versions, execution status, failure traces, and replay/export triggers.
- **`S16` `/experiments/new` (Experiment Launcher):** Research-mode launcher configuring scenario fixture, P0–P9 barrier, fault schedule, system arms, seeds, and retry budgets. Blocks production credentials and displays exact execution count confirmation.
- **`S17` `/settings` (System & Thresholds):** Read-only build/dependency hashes, active voice profile (cascade vs. native audio), endpointing/VAD thresholds, speech policy version, and retention settings (never reveals secrets).

---

## 4. Mandatory Playwright E2E Scenarios (`tests/e2e`)
Every route requires component tests (`Vitest`) and a happy-path Playwright test. Critical routes (`S02`, `S03`, `S05`, `S12`, `S14`, `S16`) must pass failure-path Playwright tests against real FastAPI + PostgreSQL + Provider Simulator:
1. Normal 3 PM booking end-to-end.
2. Hidden 3 PM commit + lost response + mid-call correction to 4 PM.
3. Stale 3 PM confirmation queued but invalidated before playout.
4. Stale 3 PM confirmation partly played -> `RepairObligation` created -> repaired after recovery.
5. Stale resource version (`409 Conflict`) dialog and reload.
6. Redis unavailable / flushed mid-session with intact PostgreSQL recovery.
7. Browser disconnect while background reconciliation completes.
8. Replay bundle download and deterministic rerun.
