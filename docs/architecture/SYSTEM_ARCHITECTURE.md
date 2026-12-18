# System architecture

| | |
| --- | --- |
| Status | Phase 0 baseline |
| Version | 0.1.0 |
| Date | 2026-12-17 |

Confirmed product behavior is in the [requirements specification](../product/SOFTWARE_REQUIREMENTS_SPECIFICATION.md). This document describes the structure that satisfies those requirements. Choices and their alternatives are in `docs/adr/`.

## 1. Architectural style

SkillForge is a **modular monolith control plane** plus **separately deployed workers** and, from Phase 2, an **execution plane** for untrusted candidate workloads.

The control plane is one deployable API. Modules communicate through in-process application services and through a transactional outbox for work that must survive a crash. They do not communicate through ad hoc HTTP calls to themselves.

Workers run the same domain code in another process so a long evaluation or a sandbox reconciliation loop cannot starve API requests. Phase 2 may split a second image when sandbox libraries should not ship inside the API container. That split is a packaging change, not a new domain model.

What this structure deliberately excludes in phases 0–4:

- A microservice per domain module.
- Kafka or another log platform.
- A service mesh.
- A dependency on CTFd.

## 2. System context

```mermaid
flowchart LR
  staff[Staff browser]
  candidate[Candidate browser]
  subgraph skillforge [SkillForge installation]
    app[Control plane and workers]
  end
  idp[OIDC provider]
  mail[Mail system]
  operator[Operator backups and identity]

  staff -->|HTTPS session| app
  candidate -->|HTTPS session| app
  app -->|OIDC| idp
  app -->|SMTP or capture| mail
  operator -->|backup and realm admin| app
  operator --> idp
```

The OIDC provider is Keycloak in local and self-hosted installs. Microsoft Entra ID is another issuer behind the same adapter, scheduled for the enterprise phase. Mail in local development is Mailpit. Object storage, PostgreSQL, and the broker sit inside the installation boundary; they are containers in the container diagram, not separate products the user integrates one by one.

## 3. Container architecture

```mermaid
flowchart TB
  browser[Browser Next.js]
  api[API process FastAPI]
  worker[Worker process Celery]
  pg[(PostgreSQL application)]
  kcpg[(PostgreSQL Keycloak)]
  broker[(Valkey Redis protocol)]
  objects[(S3-compatible objects)]
  kc[Keycloak]
  exec[Execution plane Phase 2]

  browser -->|cookie and HTTPS| api
  api --> pg
  api --> broker
  api --> objects
  api -->|OIDC| kc
  kc --> kcpg
  worker --> pg
  worker --> broker
  worker --> objects
  worker -->|provider API Phase 2| exec
  api -.->|no candidate code| exec
```

The API does not run candidate commands in-process. From Phase 2 the worker calls a provider. The execution plane has its own nodes or cluster, its own network policies, and no platform database credentials.

Keycloak uses a separate database so an application migration cannot take identity down with it, and so application row-level security is not applied to identity tables it does not own.

## 4. Component architecture

Modules and the direction of dependencies:

```mermaid
flowchart TB
  http[HTTP and realtime adapters]
  authn[Identity]
  org[Organizations]
  cand[Candidates]
  chal[Challenges]
  asmt[Assessments]
  inv[Invitations]
  sub[Submissions]
  ev[Evaluation]
  ws[Workspaces]
  rep[Reporting]
  notif[Notifications]
  aud[Audit]
  admin[Administration]
  outbox[Outbox]
  pg[(PostgreSQL)]
  obj[(Object storage)]

  http --> authn
  http --> org
  http --> cand
  http --> chal
  http --> asmt
  http --> inv
  http --> sub
  http --> ev
  http --> ws
  http --> rep
  http --> aud
  http --> admin
  asmt --> chal
  asmt --> cand
  inv --> cand
  inv --> asmt
  sub --> asmt
  ev --> sub
  ws --> asmt
  rep --> ev
  admin --> org
  authn --> aud
  org --> aud
  inv --> notif
  rep --> notif
  sub --> outbox
  ws --> outbox
  ev --> outbox
  outbox --> pg
  authn --> pg
  chal --> obj
```

Rules:

- A module's HTTP adapter is the only component that knows status codes and cookies.
- Application services own transactions.
- Domain types do not import FastAPI, SQLAlchemy, or the object-store SDK.
- Cross-module calls use the target module's application service. There is no shared "god service".
- The audit module is append-only. Other modules call `AuditRecorder.record` inside the same transaction as the change being audited.
- Notifications are a port. The Phase 1 adapter sends mail. It does not decide policy.

Challenge-type behavior and evaluation strategies are registries inside `challenges` and `evaluation`. The assessment module asks the registry to validate a snapshot; it does not switch on type names.

## 5. Deployment architecture

Local development is Docker Compose on one machine. Deployed environments are Kubernetes in the `skillforge` namespace for the control plane. The execution plane, when it exists, is a **separate** node pool or cluster with different network policies and no shared service account that can read the application database.

```mermaid
flowchart TB
  subgraph edge [Edge]
    ingress[Ingress TLS]
  end
  subgraph ns [Namespace skillforge]
    web[web Deployment]
    apiDep[api Deployment]
    workerDep[worker Deployment]
    kcDep[keycloak Deployment]
  end
  subgraph data [Data stores]
    pgDep[(PostgreSQL)]
    brokerDep[(Valkey)]
    s3Dep[(Object storage)]
  end
  subgraph execplane [Execution plane separate boundary]
    nodes[Isolated nodes]
  end
  ingress --> web
  ingress --> apiDep
  web --> apiDep
  apiDep --> pgDep
  apiDep --> brokerDep
  apiDep --> s3Dep
  workerDep --> pgDep
  workerDep --> brokerDep
  workerDep --> s3Dep
  kcDep --> pgDep
  workerDep -->|Phase 2 restricted identity| nodes
```

Keycloak's database is logically separate even if it runs on the same PostgreSQL server in small installs: different database, different credentials. Production should use a distinct instance when the operator can.

The web Deployment is the Next.js server. The browser's cookie is scoped to the site the operator publishes. See the frontend architecture for the BFF boundary.

No environment in Phase 0 or Phase 1 provisions AWS or Azure resources. Helm and Terraform layouts are specified in the deployment strategy so they exist before anyone is tempted to click apply.

## 6. Runtime view of an assessment

The diagram is the business path across assignment, attempt, and report. Persisted values use the snake_case states in the requirements specification and the database design (`invited`, `in_progress`, `submitted`, and so on). `published` is a report state, not an attempt state. The attempt is the aggregate that scoring reads. The assignment is the right to start. The event is the schedule.

```mermaid
stateDiagram-v2
  [*] --> Pending: assignment created
  Pending --> Invited: invitation issued
  Invited --> Accepted: token redeemed
  Accepted --> InProgress: attempt started inside window
  InProgress --> Submitted: confirm before deadline
  InProgress --> Expired: deadline passed
  Invited --> Expired: window ended unused
  Submitted --> Evaluating: outbox consumed
  Evaluating --> Evaluated: strategies finished
  Evaluated --> Published: report published
  Pending --> Cancelled: event cancelled
  InProgress --> Cancelled: cancel confirmed
```

Start transaction:

1. Authorize `attempts.take` for this assignment.
2. Lock the assignment row.
3. Reject unless the event window contains `now()` and no submitted attempt exists.
4. Copy challenge version ids, weights, mandatory flags, criteria, duration, accommodation, policy text, and content hashes into `attempts.snapshot`.
5. If the template randomizes order, shuffle once and store the order.
6. Set `server_started_at` and `server_deadline_at`.
7. Commit. The client then polls or reloads. It does not tell the server what the deadline is.

Submit transaction:

1. Reject if `now()` is after `server_deadline_at`.
2. Persist final submissions and mark the attempt `submitted`.
3. Insert an outbox row `evaluation.requested`.
4. Commit. Only then is the submission durable. The worker may be down.

## 7. Candidate invitation workflow

```mermaid
sequenceDiagram
  participant Recruiter
  participant API
  participant DB
  participant Mail
  participant Candidate
  Recruiter->>API: POST invitation
  API->>DB: store token hash, expiry, assignment
  API->>DB: audit invitation.issued
  API->>Mail: link with raw token once
  Candidate->>API: POST redeem token
  API->>DB: match hash, unused, unexpired
  API->>DB: mark used, open scoped session
  API-->>Candidate: Set-Cookie session
  Candidate->>API: GET attempt
  API-->>Candidate: public snapshot only
```

The raw token exists in the mail body and in that response path's memory. It is not logged, not stored, and not placed in the audit payload.

## 8. Trust boundaries, short form

```mermaid
flowchart LR
  candidateZone[Candidate browser and Phase 2 workspace]
  staffZone[Staff browser]
  control[Control plane]
  data[Databases and objects]
  exec[Execution plane]
  candidateZone -->|untrusted answers| control
  staffZone -->|authenticated session| control
  control --> data
  control -->|no shared credentials| exec
  exec -->|artifacts only| control
```

The full trust-boundary diagram and the controls on each edge are in `docs/security/SECURITY_ARCHITECTURE.md`.

## 9. Consistency and transactions

| Concern | Boundary |
| --- | --- |
| Member change and its audit row | One database transaction |
| Attempt start and snapshot | One transaction |
| Submit and outbox row | One transaction |
| Evaluation evidence | One transaction per strategy completion |
| Object upload | Upload first, then commit the asset row with the digest. A daily sweep deletes unreferenced objects. |
| Mail | After commit, via outbox. A crashed mailer retries. Duplicate mail is possible and the invitation remains single-use. |

Optimistic concurrency uses an integer `version` on organizations, challenge drafts, assessment templates, and attempt-item drafts. Published challenge versions do not use optimistic updates for content because content updates are forbidden.

## 10. Failure behavior

| Failure | Behavior |
| --- | --- |
| API process dies after commit | Client retries with the idempotency key. No second attempt or second submit. |
| API dies before commit | Client retries. Nothing was saved. |
| Worker dies mid-evaluation | Row stays `running` with a lease expiry. Another worker takes it. Completed strategies are not repeated unless the strategy declares itself retryable. |
| Broker dies | API still accepts submits because the outbox is in PostgreSQL. Dispatch catches up when the broker returns. |
| Object store dies | Asset upload fails the request. Attempts already snapshotted keep their digests and fail closed on download. |
| Clock skew on the client | Irrelevant to scoring. The server clock defines the deadline. |

## 11. Scaling shape

Scale the API and worker horizontally. PostgreSQL is the consistency bottleneck and the right one for this product. Read replicas are not required for Phase 1 and must not be used for authorization decisions until lag is understood.

Realtime fan-out, when it arrives in Phase 2, uses the broker's pub/sub. WebSocket processes are stateless aside from the connection. A reconnect uses a new ticket. Sticky sessions are not required.

A future SaaS deployment adds more API replicas and a larger database. It does not require a new tenant column or a new service per customer. Noisy-neighbor controls are organization quotas plus database statement timeouts.

## 12. Repository mapping

| Runtime | Code home when implementation starts |
| --- | --- |
| Web | `apps/web` |
| API and domain | `apps/api` |
| Worker | same image as the API, different command, until sandbox dependencies force a split |
| Challenge packages | `challenges/` in Phase 3 |
| Schema | Alembic inside `apps/api` |

Shared TypeScript types are generated from OpenAPI if a generator is adopted. They are not hand-copied into a `packages/shared-types` library in Phase 1.
