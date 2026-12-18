# ADR 0001: Modular monolith control plane

- Status: Accepted
- Date: 2026-12-17
- Deciders: Phase 0 architecture baseline

## Context

SkillForge needs clear boundaries for identity, organizations, challenges, assessments, evaluation, and workspaces. It also needs transactions that cover an attempt submission and its audit row. The team is not operating a platform that has proven a need for independent scaling of each domain. Premature services would duplicate authorization, complicate tenant context, and make the outbox a network protocol.

The product does need a separate failure domain for untrusted candidate code and a separate process for slow work.

## Decision

The control plane is one modular monolith deployed as an API process. Background work runs in a worker process from the same codebase. Sandbox execution, when enabled, runs in a separate plane behind a provider interface.

Modules communicate in-process through application services. Reliable asynchronous work uses a transactional outbox in PostgreSQL. Kafka, a service mesh, and per-domain network services are out of scope unless a future ADR shows a concrete limit this design cannot meet.

## Consequences

- One database transaction can update an aggregate, the audit log, and the outbox.
- A bug in a module can still take down the API process. Mitigate with tests and horizontal replicas, not with a network boundary between every module.
- Workers scale separately from the API.
- The execution plane does not import the monolith's database credentials.

## Alternatives considered

- Microservices per bounded context. Rejected for Phase 1–4. The operational cost is not justified by a scaling story we do not have.
- A single process that also runs candidate code. Rejected. Untrusted code does not share a process or a credential with the API.
