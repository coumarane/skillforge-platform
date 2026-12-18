# ADR 0006: Asynchronous task processing

- Status: Accepted
- Date: 2026-12-17
- Deciders: Phase 0 architecture baseline

## Context

Scoring, mail, retention, and later sandbox provisioning must survive process crashes. They must not run inside the request that the candidate is waiting on, except for the cheap knowledge strategies which still go through the same pipeline so there is one scoring path.

The volume for Phase 1 is small. The consistency requirement is high: a submitted attempt must not lose its evaluation because a worker was restarting.

## Decision

Write an outbox row in the same PostgreSQL transaction as the state change. A dispatcher publishes to Celery. Celery uses the Redis protocol against Valkey. Handlers load ids and perform the work. They are idempotent.

Beat runs as one replica and schedules expiry, outbox dispatch, and retention.

Kafka is not introduced. The broker is not a system of record. If it is empty, the outbox still has the work.

## Consequences

- Submit latency stays a database commit.
- At-least-once delivery is the model. Handlers and the scoring rollup tolerate duplicates.
- Operational surface is Celery and Valkey, which the team must run. That is accepted in exchange for not running a log platform.
- A poison message needs a dead-letter state on the evaluation or notification row, not an infinite retry.

## Alternatives considered

- Celery without an outbox, enqueue before commit. Rejected. A crash between enqueue and commit, or the reverse, loses or double-fires work in the worst way.
- A database-only poller with no Celery. Considered and rejected for Phase 2 execute timeouts and concurrency controls Celery already provides. The outbox poller still exists as the dispatcher.
- Kafka or NATS as a requirement. Rejected until a measured throughput or fan-out case exceeds this design.
