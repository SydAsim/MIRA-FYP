# ADR 0001: Modular Monolith Architecture vs. Distributed Microservices

## Status
Accepted

## Context
The Commit-Aware Voice Agent (`MIRA`) coordinates real-time speech events, intent revisions, transactional appointment booking, external provider mutations under failure, deterministic receipt verification, claim permits, and background repair. 

A distributed microservice topology with independent network boundaries for intent acceptance, verification, and dispatch introduces distributed transaction hazards (e.g. dual writes, two-phase commits, partial network partitions between co-dependent business services). Furthermore, distributed network boundaries add non-deterministic serialization latency that harms sub-second conversational speech turn dynamics.

## Decision
We adopt a **modular monolith** repository and runtime architecture:
1. Code is organized into co-located, strictly isolated packages (`packages/domain`, `packages/protocol`, `packages/speech_policy`, `packages/provider_adapters`, `packages/observability`) and focused runtime processes (`apps/api_controller`, `apps/voice_worker`, `apps/durable_worker`, `apps/web`).
2. `packages/domain` and `packages/protocol` must remain pure Python with zero imports from web frameworks (FastAPI), ORMs/drivers (SQLAlchemy, asyncpg), WebRTC engines (LiveKit), caches (Redis), or LLM SDKs.
3. All authoritative state transitions occur within single-database PostgreSQL transactions rather than cross-service two-phase commits.
4. Services run as decoupled operating system processes or containers connected to the shared authoritative PostgreSQL database, communicating asynchronously through database tables and transactional outbox patterns.

## Consequences
- **Positive:** Eliminates distributed transactions; guarantees atomic local commits for intent revisions and state updates; enables deterministic testing with real PostgreSQL instances.
- **Positive:** Clear in-process type safety and shared domain invariants without network serialization overhead.
- **Negative:** Enforces strict code boundary discipline to prevent accidental coupling or cross-domain imports into pure packages.

## Invariants Enforced
- **Invariant 1:** Accepted intent is durable in PostgreSQL.
- **Invariant 9:** PostgreSQL owns correctness; Redis is disposable.
