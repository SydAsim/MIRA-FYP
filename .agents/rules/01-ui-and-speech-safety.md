---
trigger: glob
globs: "**/*.ts, **/*.tsx, **/apps/web/**, **/speech_policy/**"
description: "Enforce Indigo Intelligence design tokens, mandatory UI semantic corrections, optimistic-UI restrictions, and claim-permit speech gating."
---

# UI & Speech Safety Rules

1. **Never Overclaim Certainty in UI:**
   - Never render `Confirmed`, `Cancelled`, or `Compensated` badges solely from an LLM response, tool 200 response, or optimistic TanStack Query mutation.
   - Display `Confirmed` **only** when backed by an applicable `SATISFIED` `VerificationReceipt`. Otherwise render `Still checking` (amber), `Unresolved` (amber), `Violated` (red), or `Human follow-up created`.
2. **Mandatory Mockup Corrections:**
   - **Footer:** Label database as `PostgreSQL` (never `Supabase`).
   - **Live Call Drawer (`S02`):** Separate `conversation_phase` (`LISTENING`, `INTERPRETING`, `CLARIFYING`, `SPEAKING_PROGRESS`, `SPEAKING_OUTCOME`, `YIELDING`, `CLOSED`) from the 4 orthogonal operation dimensions. Never show a single linear `PLAN COMPLETE` bar.
   - **Resident Profile (`S08`/`S09`/`S10`):** Remove all allergy/medical UI fields. Show synthetic maintenance access instructions, property/unit details, and scheduling/communication preferences.
   - **Workflow Trace (`S12`):** Display all 4 orthogonal operation dimensions alongside explanatory stage labels, plus exact causal event order and receipt predicates.
   - **Human Handoffs (`S13`):** Never use "Emergency Dispatch" or authority notification controls. Priority means urgent maintenance review only.
   - **Verification Display:** Show three-valued `SATISFIED` / `VIOLATED` / `UNKNOWN`, evidence source, observed version, and freshness window—never model confidence probability as authority.
   - **Evaluation Overview (`S14`):** Always display system arm, independent scenario denominator, repetitions, exclusions, timeouts, and confidence intervals—never a bare pass count like `472/500`.
3. **Design Tokens & Accessibility:**
   - Fonts: `Geist` (headings/labels), `Inter` (body/tables), `JetBrains Mono` (IDs/hashes/payloads).
   - Colors: Primary `#5D5FEF`, background `#F9FAFB`, cards `#FFFFFF`. Status colors reserved: Emerald (`SATISFIED`/verified), Amber (`UNKNOWN`/pending/reconciling), Red (`VIOLATED`/failed/urgent handoff), Violet (informational protocol state). Every status chip must include text/icon in addition to color.
   - Minimum interactive target `44px`; respect `prefers-reduced-motion` and keyboard navigation.
4. **Optimistic Concurrency in Frontend:**
   - TanStack Query caches reads only. Every mutation sends `expected_intent_revision` or `expected_resource_version`. On `409 Conflict`, open `ConflictDialog` and refetch authoritative state—never auto-replay a changed mutation.
5. **Deterministic Speech Gate:**
   - Free-form LLM speech is allowed only for greetings, clarification, and approved progress/uncertainty phrases.
   - Every decisive outcome sentence must render from a versioned deterministic template authorized by a single-use `ClaimPermit` that passes an applicability recheck immediately before audio publication and playback start.
