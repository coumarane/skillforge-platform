# SkillForge

**Assess skills. Not just answers.**

SkillForge is a standalone, self-hosted technical assessment platform for hiring and internal engineering evaluation. Candidates demonstrate how they investigate, implement, review, and explain technical work. The platform supports knowledge checks now and isolated practical environments in later phases.

This repository is at **version 0.1.0-rc.1**, the Phase 1 release candidate. It is not production-ready, and the final 0.1.0 release waits for the owner's acceptance walkthrough. Current status is `docs/project/PROJECT_STATUS.md`.

| | |
| --- | --- |
| Repository | [skillforge-labs/skillforge-platform](https://github.com/skillforge-labs/skillforge-platform) |
| API prefix | `/api/v1` |
| Kubernetes namespace | `skillforge` |
| Architecture | Cloud-native modular monolith with isolated execution workers |
| License | Pending owner approval. All rights reserved until a license is chosen. |

SkillForge does not integrate CTFd and does not depend on it.

## What the platform is for

SkillForge evaluates software engineering, DevOps, cloud engineering, SRE, platform engineering, cybersecurity, infrastructure and solution architecture, data engineering, and system administration.

It supports:

- Asynchronous take-home assessments.
- Live, interviewer-led technical interviews.
- Knowledge questions first, then practical sandboxed challenges.
- Human scoring, with automated checks where the result is reproducible.
- Organization-scoped data for a future multi-tenant SaaS shape.

It is not an automated hiring system. Scores are traceable to criteria. Optional AI assistance, planned for a later phase, stays advisory.

## Repository status

| Phase | Scope | Status |
| --- | --- | --- |
| 0 | Requirements, architecture, security, operations, backlog | Baseline written in this tree |
| 1 | Identity, tenancy, knowledge assessments, scoring, basic reporting | Started locally. Not complete. See `docs/project/PROJECT_STATUS.md`. |
| 2 | Browser workspace and isolated practical execution | Not started |
| 3 | Kubernetes, Terraform, CI/CD, Challenge as Code | Not started |
| 4 | Live observation, enterprise SSO UX, advanced reporting, advisory AI | Not started |

Phase 1 does not start without explicit approval.

## Documentation map

### Product

- [Product vision](docs/product/PRODUCT_VISION.md)
- [Software requirements](docs/product/SOFTWARE_REQUIREMENTS_SPECIFICATION.md)
- [User stories](docs/product/USER_STORIES.md)
- [Implementation roadmap](docs/product/IMPLEMENTATION_ROADMAP.md)
- [Product backlog](docs/product/PRODUCT_BACKLOG.md)

### Architecture

- [System architecture](docs/architecture/SYSTEM_ARCHITECTURE.md)
- [Database design](docs/architecture/DATABASE_DESIGN.md)
- [Backend architecture](docs/architecture/BACKEND_ARCHITECTURE.md)
- [Frontend architecture](docs/architecture/FRONTEND_ARCHITECTURE.md)
- [API design](docs/api/API_DESIGN.md)
- [Challenge engine](docs/architecture/CHALLENGE_ENGINE_DESIGN.md)
- [Evaluation engine](docs/architecture/EVALUATION_ENGINE_DESIGN.md)
- [Sandbox orchestration](docs/architecture/SANDBOX_ORCHESTRATION_DESIGN.md)
- [Architecture decision records](docs/adr/README.md)

### Security and privacy

- [Security architecture](docs/security/SECURITY_ARCHITECTURE.md)
- [Threat model](docs/security/THREAT_MODEL.md)
- [Privacy and compliance](docs/security/PRIVACY_AND_COMPLIANCE.md)
- [Vulnerability reporting](SECURITY.md)

### Operations

- [Deployment strategy](docs/operations/DEPLOYMENT_STRATEGY.md)
- [Observability strategy](docs/operations/OBSERVABILITY_STRATEGY.md)
- [Testing strategy](docs/operations/TESTING_STRATEGY.md)
- [Disaster recovery](docs/operations/DISASTER_RECOVERY.md)
- [Contributing](CONTRIBUTING.md)
- [Agent guide](AGENTS.md)

## Architecture in one page

```text
Browser (Next.js)
    │  session cookie, no access token in browser storage
    ▼
Control plane (FastAPI modular monolith, /api/v1)
    │  PostgreSQL + RLS          Redis-protocol broker          S3-compatible storage
    │  transactional outbox
    ▼
Workers (Celery, same domain code, separate process)
    │
    ▼
Execution plane (Phase 2+)
    isolated providers: containers, later Kubernetes, VMs, cloud accounts
    candidate workloads never receive platform credentials
```

The control plane is a modular monolith. Workers and sandbox execution are separate processes. A Kubernetes namespace is not treated as a security boundary for untrusted candidate code.

Confirmed product requirements and proposed technical decisions are separated in the architecture documents and in the ADRs.

## Technology baseline

Versions below were checked on **2026-12-17**. Exact pins and lockfiles are created in Phase 1, after a resolution check. Do not use floating image tags.

| Area | Baseline |
| --- | --- |
| Web | Node.js 24 LTS, Next.js 16.5.x, React 19.3.x, TypeScript strict, Tailwind CSS 4.3.x |
| API | Python 3.13, FastAPI 0.168.x, Pydantic 2.14.x, SQLAlchemy 2.1.x, Alembic, uv |
| Data | PostgreSQL 17, Valkey as the default Redis-protocol broker, MinIO locally |
| Identity | Keycloak 26.8.x for self-hosted OIDC; Microsoft Entra ID later through the same OIDC adapter |
| Jobs | Celery 5.7.x |
| Production runtime | Kubernetes, Helm, Terraform-compatible IaC. No cloud resources are provisioned without approval |

See [ADR 0003](docs/adr/0003-technology-stack.md) for compatibility notes, including the Redis license, the Terraform license, and the Coder evaluation.

## Intended repository layout

Phase 0 creates documentation and project rules only. Application and infrastructure directories are created when their first real files exist, so the tree does not fill with empty packages.

```text
skillforge-platform/
├── apps/
│   └── web/                 # Phase 1, Next.js
├── apps/api/                # Phase 1, FastAPI and the worker entrypoint
├── packages/                # Created when a second runtime needs a shared library
├── challenges/              # Phase 3, Challenge as Code packages
├── infrastructure/          # Phase 1 local compose; Helm and Terraform with real stacks
├── docs/
├── .cursor/rules/
├── .github/workflows/       # Phase 1, when CI has a codebase to run
└── tests/
```

`apps/worker` from the original sketch is a second container command on the API image, not a second copy of the domain. The split is revisited when sandbox dependencies should not ship inside the API image. See [ADR 0002](docs/adr/0002-monorepo-strategy.md).

## Local development

**Simple local run on fixed ports, debuggable from VS Code:** see [LOCAL_DEVELOPMENT.md](docs/operations/LOCAL_DEVELOPMENT.md).

```sh
python3.13 scripts/dev/local.py up     # infrastructure, migrations and demo accounts
python3.13 scripts/dev/local.py run    # API :8000, worker, beat and web :3000; open http://localhost:3000
```

**Isolated stacks for parallel worktrees:** requires Docker, Python 3.13 with `uv`, and Node.js. Each worktree gets its own isolated stack (PostgreSQL, Valkey, MinIO, Mailpit and Keycloak) on random loopback ports.

```sh
(cd apps/api && uv sync --locked) && (cd apps/web && npm ci)
python3 scripts/dev/environment.py start      # containers, about 30 s the first time
python3 scripts/dev/environment.py accounts   # demo sign-in emails and password
python3 scripts/dev/environment.py serve      # prints the Web URL; Ctrl-C stops it
```

Open the printed Web URL and choose **Continue to sign in**. Details are in [the workflow guide](docs/agents/WORKFLOW.md#runtime-isolation). No paid cloud infrastructure is involved.

## Security posture

Candidate code, files, commands, and network traffic are untrusted. Practical execution stays disabled until the numbered checklist in the [security architecture](docs/security/SECURITY_ARCHITECTURE.md) is met and explicitly approved. The [threat model](docs/security/THREAT_MODEL.md) maps those checks to threats.

Report vulnerabilities through the process in [SECURITY.md](SECURITY.md). Do not open public issues for undisclosed security defects.

## Contributing

Read [AGENTS.md](AGENTS.md) and [CONTRIBUTING.md](CONTRIBUTING.md) before changing the design or, after approval, the implementation. Significant technical decisions go into `docs/adr/`.
