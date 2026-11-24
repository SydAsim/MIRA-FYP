# ADR 0004: Model Proposal vs. Deterministic Authorization Boundary

## Status
Accepted

## Context
Large Language Models (LLMs) and Speech-to-Text (STT) models are probabilistic systems susceptible to hallucination, misinterpretation, prompt injection, and premature claims of task completion. If an LLM is permitted to directly construct database queries, decide business validity, claim success to a caller, or trigger external side effects, the system cannot guarantee transactional consistency or correctness.

## Decision
We establish a **strict architectural boundary** between probabilistic model proposals and deterministic authorization:
1. **The Model Proposes; Deterministic Code Authorizes:**
   - An LLM or STT engine never writes to PostgreSQL directly.
   - An LLM never generates raw SQL, chooses `actor_id` or `resident_id`, selects external provider URLs, or directly updates business entities.
   - Model transcript extractions are treated strictly as **candidate intent proposals** until validated and committed inside a PostgreSQL transaction via `AcceptIntentRevision`.
2. **Speech Requires a Claim Permit:**
   - No LLM response or raw HTTP 200 from a provider can authorize spoken confirmation of an appointment booking, cancellation, or reschedule.
   - Decisive speech requires a single-use `ClaimPermit` backed by an applicable, verified `SATISFIED` `VerificationReceipt` matching the current `intent_revision` and observed resource version.
   - Decisive spoken outcomes must be rendered exclusively from versioned deterministic templates, never from free-form model generation.

## Consequences
- **Positive:** Completely prevents hallucinated confirmations, phantom bookings, and unauthorized operations.
- **Positive:** Clear auditability: every spoken decisive word links causally to a cryptographic/deterministic receipt and committed intent revision.
- **Negative:** Conversational phrasing for final confirmations is governed by deterministic templates rather than arbitrary generative prose.

## Invariants Enforced
- **Invariant 1:** Accepted intent is durable.
- **Invariant 5:** Evidence is revision-bound.
- **Invariant 6:** Speech requires a claim permit.
- **Invariant 11:** The model proposes; deterministic code authorizes.
