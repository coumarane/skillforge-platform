# Architecture decision records

Decisions that are expensive to reverse are recorded here. Requirements stay in the software requirements specification. This index is the map.

| ADR | Title | Status |
| --- | --- | --- |
| [0001](0001-modular-monolith.md) | Modular monolith control plane | Accepted |
| [0002](0002-monorepo-strategy.md) | Monorepo layout and when packages appear | Accepted |
| [0003](0003-technology-stack.md) | Technology stack and version baseline | Accepted, with owner choices open |
| [0004](0004-multi-tenancy-and-isolation.md) | Shared-schema multi-tenancy and row-level security | Accepted |
| [0005](0005-authentication-strategy.md) | OIDC, server sessions, and invitation entry | Accepted |
| [0006](0006-asynchronous-task-processing.md) | Transactional outbox and Celery | Accepted |
| [0007](0007-sandbox-isolation.md) | Execution-plane isolation | Accepted |
| [0008](0008-workspace-provisioning.md) | Provider interface and Coder evaluation | Accepted |
| [0009](0009-challenge-as-code.md) | Declarative challenge packages | Accepted |
| [0010](0010-evaluation-engine-extensibility.md) | Strategy registry for scoring | Accepted |
| [0011](0011-object-storage.md) | S3-compatible object storage | Accepted |
| [0012](0012-ai-assisted-evaluation.md) | Advisory-only AI evaluation | Accepted |
| [0013](0013-specification-driven-development.md) | Specification layout without Spec Kit initialization | Accepted |

| [0014](0014-safe-local-agent-validation.md) | Safe local agent coordination and disposable validation | Accepted |
| [0015](0015-erasure-ledger-outside-the-restore-boundary.md) | Erasure ledger outside the restore boundary | Accepted |

Status values:

- **Accepted** — the design baseline follows this unless a newer ADR supersedes it.
- **Proposed** — used inside an ADR for a default the owner has not confirmed. The ADR itself can still be accepted as the working decision.
- **Superseded** — a later ADR names this one and replaces it.

## Template

```markdown
# ADR NNNN: Title

- Status: Accepted
- Date: YYYY-MM-DD
- Deciders: Phase 0 architecture baseline

## Context

## Decision

## Consequences

## Alternatives considered
```

Add a new file with the next number. Do not renumber. To change a decision, write a new ADR that supersedes the old one and set the old status to Superseded.
