# ADR 0002: PostgreSQL FOR UPDATE SKIP LOCKED Queue vs. Heavy Distributed Brokers

## Status
Accepted

## Context
Background tasks in MIRA—such as external provider dispatch, reconciliation after timeout, verification receipt evaluation, outbox publishing, and stale audio repair—require durable worker leasing, idempotency, and ordered processing per workflow.

Common distributed messaging systems (Kafka, RabbitMQ, Celery, Temporal) introduce operational complexity, additional external consensus clusters (ZooKeeper, KRaft, Redis, etcd), non-transactional handoffs (dual-write problem between database and message queue), and complex local reproduction environments.

## Decision
We implement background job queues using **PostgreSQL `FOR UPDATE SKIP LOCKED`**:
1. Jobs, dispatch attempts, and state transitions reside directly inside PostgreSQL tables.
2. The `durable_worker` leases pending jobs atomically using `SELECT ... FOR UPDATE SKIP LOCKED` with a lease timeout (`lease_until`) and worker identifier (`lease_owner`).
3. Outbox events and background jobs are committed in the **same database transaction** that modifies the workflow or operation state, eliminating the dual-write problem.
4. Heavy brokers (Kafka, Celery, Temporal, Kubernetes) are explicitly excluded from the technology stack per `AGENTS.md`.

## Consequences
- **Positive:** Zero dual-write risk; transactional enqueueing; exact correlation between workflow state and pending work.
- **Positive:** Drastically simpler deployment and testing harness: requires only PostgreSQL 16+.
- **Negative:** Requires disciplined query indexing and periodic dead-letter cleanup to maintain table performance under high row churn.

## Invariants Enforced
- **Invariant 2:** Stable logical operation identity.
- **Invariant 3:** Unknown is not failure.
- **Invariant 4:** Reconcile before retry.
- **Rule 00.6:** Durable worker leasing exclusively via PostgreSQL `FOR UPDATE SKIP LOCKED`.
