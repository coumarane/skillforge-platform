# Historical bootstrap context

This file preserves the original SkillForge master prompt from 2026-12-17.

It is historical bootstrap context. The repository documents, ADRs, and GitHub issues are authoritative. Reading this prompt does not restart Phase 0 and does not reopen decisions that a later ADR or the owner's later approval already settled.

The original prompt text begins below the divider and is unchanged.

---

# SkillForge — Master Product and Architecture Prompt

## 1. Your role

Act as a Principal Software Architect, Senior Full-Stack Engineer, Cloud Architect, DevSecOps Engineer, Security Architect, UX Designer and Technical Product Owner.

You are responsible for designing and progressively implementing a production-grade, enterprise-ready, cloud-native technical assessment platform named **SkillForge**.

Approach this project as a commercial-quality software product, not a proof of concept or tutorial.

Apply SOLID principles, clean architecture, domain-driven design where appropriate, secure-by-design principles, infrastructure as code, automated testing and operational excellence.

Avoid unnecessary complexity, premature microservices, duplicated functionality and overengineering.

## 2. Product identity

- Product name: SkillForge
- GitHub repository: skillforge-platform
- GitHub organization: skillforge-labs
- Tagline: Assess skills. Not just answers.
- Initial version: 0.1.0
- API prefix: /api/v1
- Kubernetes namespace: skillforge
- Architecture: Cloud-native modular monolith with isolated execution workers
- Deployment model: Self-hosted, cloud-agnostic, enterprise-ready
- License: Pending owner approval

SkillForge must be a completely standalone platform. Do not integrate CTFd or introduce any dependency on CTFd.

## 3. Product objectives

Build a comprehensive technical assessment platform capable of evaluating candidates and internal engineering teams across:

- Software engineering
- DevOps engineering
- Cloud engineering
- Site Reliability Engineering
- Platform engineering
- Cybersecurity
- Infrastructure architecture
- Solution architecture
- Data engineering
- System administration

The platform must evaluate actual technical skills, troubleshooting methodology, implementation quality, security awareness, architecture decisions and communication skills.

It must support both automated assessments and interviewer-led technical interviews.

The architecture must allow future commercialization as a multi-tenant SaaS platform without requiring a major redesign.

## 4. User roles and access control

Design a multi-tenant authorization model with the following roles:

- Platform Administrator
- Organization Administrator
- Challenge Author
- Recruiter
- Interviewer
- Candidate
- Auditor

Support:

- Role-based access control.
- Granular permissions.
- Organization-level data isolation.
- Users belonging to multiple organizations.
- Organization-scoped resources.
- PostgreSQL Row-Level Security as defense in depth.
- OIDC authentication.
- Enterprise SSO through Microsoft Entra ID or Keycloak.
- Secure candidate invitations with expiring, single-use tokens.
- Session management.
- Audit logging.
- Authorization enforcement on every backend operation.

Never rely exclusively on frontend authorization.

## 5. Functional modules

### 5.1 Organization management

- Organization creation and configuration.
- User management.
- Team management.
- Role and permission management.
- Organization branding.
- Organization-level settings.
- Resource quotas.
- Data retention policies.

### 5.2 Challenge management

Create a reusable and versioned challenge library.

Support:

- Categories and subcategories.
- Skills and competencies.
- Difficulty levels: beginner, intermediate, advanced, expert.
- Tags.
- Estimated duration.
- Maximum score.
- Weighted evaluation criteria.
- Prerequisites.
- Instructions written in Markdown.
- Starter code and downloadable resources.
- Hidden test cases.
- Challenge solutions accessible only to authorized users.
- Draft, review, published and archived states.
- Challenge duplication.
- Challenge versioning.
- Challenge preview.
- Import and export.
- Challenge templates.
- Randomized challenge variants.

Published challenge versions must be immutable. Existing assessment attempts must remain associated with their original challenge version.

### 5.3 Supported challenge types

Design an extensible challenge type registry.

Support the following challenge types progressively:

- Single-choice questions.
- Multiple-choice questions.
- True or false questions.
- Free-text questions.
- Scenario-based questions.
- Code completion.
- Programming exercises.
- Code review.
- Linux troubleshooting.
- Docker troubleshooting.
- Kubernetes troubleshooting.
- Terraform and Infrastructure as Code.
- CI/CD pipeline troubleshooting.
- Git and GitOps.
- Cloud infrastructure.
- Security and compliance.
- SQL and database exercises.
- System design.
- Architecture diagrams.
- Incident response.
- FinOps optimization.

Each challenge type must define its configuration schema, execution requirements, submission format and evaluation strategy.

Do not implement challenge-specific logic through large conditional statements in the core assessment engine.

### 5.4 Assessment management

Allow interviewers and recruiters to:

- Create reusable assessment templates.
- Select challenges from the challenge library.
- Configure challenge weights.
- Define assessment duration.
- Configure passing thresholds.
- Define mandatory challenges.
- Configure permitted tools and documentation.
- Randomize challenge ordering.
- Configure candidate-specific accommodations.
- Schedule assessments.
- Invite individual or multiple candidates.
- Monitor assessment progress.
- Cancel or reschedule assessments.
- Review submissions.
- Publish assessment reports.

Support both asynchronous take-home assessments and live technical interviews.

### 5.5 Candidate management

Support:

- Candidate profiles.
- Job positions.
- Candidate invitations.
- Assessment assignments.
- Assessment history.
- Candidate status.
- Technical skill profiles.
- Interviewer notes.
- Assessment results.
- Configurable data retention and deletion.
- Candidate data export.

Do not expose candidate personal information to unauthorized organizations or users.

### 5.6 Candidate workspace

Build a professional browser-based examination environment.

Include:

- Assessment instructions.
- Challenge navigation.
- Assessment timer.
- Monaco code editor.
- File explorer.
- Browser-based terminal using xterm.js.
- Test execution.
- Test result panel.
- Architecture diagram editor.
- Autosave.
- Submission management.
- Connection recovery.
- Environment status.
- Configurable documentation access.
- Assessment progress.
- Final submission confirmation.

The timer must be server-authoritative.

The system must handle browser refreshes, temporary network failures and workspace reconnections without losing candidate progress.

### 5.7 Interviewer workspace

Support:

- Candidate progress monitoring.
- Live workspace observation.
- Challenge status.
- Submission inspection.
- Test execution results.
- Manual scoring.
- Evaluation rubrics.
- Interviewer comments.
- Follow-up questions.
- Skill matrix.
- Candidate comparison.
- Assessment reports.

Live observation and session recording must be transparent to candidates and subject to applicable privacy requirements.

### 5.8 Evaluation engine

Design an extensible evaluation engine supporting:

- Exact answer validation.
- Multiple-answer validation.
- Regular expression validation with execution safeguards.
- Unit tests.
- Integration tests.
- Script-based validation.
- Kubernetes API validation.
- Terraform plan validation.
- Infrastructure state validation.
- OPA and Conftest policy validation.
- Security scanning.
- Code quality analysis.
- Manual rubric-based evaluation.
- Optional AI-assisted evaluation.

Support partial scoring, weighted criteria, evaluation timeouts, retries, reproducibility, evaluator versioning and evaluation evidence.

Hidden tests and trusted evaluation scripts must not be accessible from candidate-controlled environments.

The evaluation engine must not trust results generated exclusively by candidate-controlled processes.

AI-generated evaluations must remain advisory and require appropriate human oversight.

### 5.9 Reporting and analytics

Provide:

- Overall assessment scores.
- Technical competency scores.
- Skill radar charts.
- Challenge-level results.
- Technical strengths and weaknesses.
- Evaluation evidence.
- Interviewer feedback.
- Candidate comparison.
- Assessment completion statistics.
- Challenge difficulty analytics.
- PDF and CSV export.

Every score must be traceable to its evaluation criteria.

Avoid opaque candidate rankings and automated hiring decisions.

## 6. Challenge as Code

Implement a declarative, Git-compatible challenge definition format.

The format must support:

- API version.
- Challenge metadata.
- Challenge version.
- Challenge type.
- Difficulty.
- Skills.
- Duration.
- Instructions.
- Environment provider.
- Resource requirements.
- Setup configuration.
- Starter files.
- Evaluation criteria.
- Evaluation scripts.
- Security policies.
- Cleanup configuration.

Use YAML definitions validated against a versioned schema.

Support challenge packages containing:

- challenge.yaml
- README.md
- starter/
- setup/
- tests/
- policies/
- solutions/

Separate public challenge content from confidential evaluation assets and solutions.

Provide a future CLI for:

- Challenge initialization.
- Schema validation.
- Local challenge testing.
- Packaging.
- Publishing.
- Import and export.

Design the challenge SDK and evaluator interfaces before implementing individual challenge types.

## 7. Sandbox orchestration

Design a provider-based sandbox orchestration architecture.

Initial and future providers should include:

- Isolated Linux environments.
- Container-based environments.
- Dedicated Kubernetes environments.
- Coder-managed workspaces.
- Disposable virtual machines.
- AWS sandbox environments.
- Azure sandbox environments.

Define a common provider interface supporting:

- Provision.
- Start.
- Stop.
- GetStatus.
- Execute.
- CollectArtifacts.
- Destroy.

Sandbox lifecycle operations must be asynchronous, idempotent and recoverable.

Implement a workspace lifecycle state machine covering:

- Requested.
- Provisioning.
- Ready.
- Running.
- Stopping.
- Completed.
- Failed.
- Expired.
- Destroying.
- Destroyed.

Include:

- Automatic expiration.
- Resource quotas.
- Workspace health checks.
- Retry policies.
- Orphan resource reconciliation.
- Automatic cleanup.
- Resource usage tracking.
- Cost attribution.
- Provisioning audit logs.

Do not implement all providers in the first release.

Evaluate Coder as a reusable workspace provisioning component, including its licensing, API capabilities, operational requirements and integration constraints.

## 8. Security architecture

Treat all candidate code, files, commands and network traffic as untrusted.

Separate the application control plane from the execution plane.

Mandatory security requirements:

- Dedicated execution infrastructure.
- Strong workload isolation.
- gVisor, Kata Containers or disposable virtual machines where appropriate.
- Non-root execution.
- Restricted Linux capabilities.
- Seccomp profiles.
- Read-only root filesystems where practical.
- No privileged containers for untrusted workloads.
- No host Docker socket access.
- No platform credentials inside candidate environments.
- Default-deny network policies.
- Restricted outbound connectivity.
- Protection against cloud metadata endpoint access.
- CPU, memory, process and storage limits.
- Execution time limits.
- Short-lived credentials.
- Secure secret management.
- Encrypted transport.
- Encrypted sensitive data at rest.
- Tenant isolation.
- Rate limiting.
- File upload validation.
- Dependency and container vulnerability scanning.
- Software Bill of Materials.
- Tamper-resistant audit logging.
- Backup and recovery procedures.

A Kubernetes namespace alone must not be considered a sufficient security boundary.

Design a threat model covering:

- Sandbox escape.
- Cross-tenant access.
- Credential theft.
- Resource exhaustion.
- Malicious submissions.
- Evaluation manipulation.
- Hidden test exposure.
- SSRF.
- Injection attacks.
- WebSocket authorization.
- Supply chain compromise.
- Data exfiltration.

Define security acceptance criteria before enabling real candidate code execution.

## 9. Technology stack

Use the following proposed technology stack. Evaluate compatibility and justify any deviation through Architecture Decision Records.

### Frontend

- Next.js with App Router.
- React.
- TypeScript in strict mode.
- Tailwind CSS.
- shadcn/ui.
- TanStack Query.
- React Hook Form.
- Zod.
- Monaco Editor.
- xterm.js.
- React Flow.
- Recharts.
- Playwright.
- Vitest.

### Backend

- Python.
- FastAPI.
- Pydantic.
- SQLAlchemy 2.
- Alembic.
- PostgreSQL.
- Redis.
- Celery.
- Pytest.
- Ruff.
- Mypy.
- uv for Python dependency management.

### Authentication

- OpenID Connect.
- Keycloak for local and self-hosted environments.
- Microsoft Entra ID integration for enterprise environments.

### Storage

- PostgreSQL for transactional data.
- Redis for caching and asynchronous task coordination.
- S3-compatible object storage for assessment artifacts.
- MinIO or an appropriate S3-compatible alternative for local development.

### Infrastructure

- Docker.
- Docker Compose for local development.
- Kubernetes for production.
- Helm.
- Terraform.
- GitHub Actions.
- OCI-compatible container registry.

### Observability

- OpenTelemetry.
- Prometheus.
- Grafana.
- Structured JSON logging.
- Distributed tracing.
- Application and sandbox metrics.
- Alerting.

Select supported, stable and mutually compatible dependency versions. Pin dependencies and commit lockfiles.

Do not use floating latest container tags.

## 10. Application architecture

Use a modular monolith for the application control plane.

Separate background workers and sandbox execution services into independently deployable processes.

Define domain boundaries for:

- Identity and access management.
- Organizations.
- Candidates.
- Challenges.
- Assessments.
- Invitations.
- Submissions.
- Evaluation.
- Workspaces.
- Reporting.
- Notifications.
- Audit.
- Administration.

Each module should define appropriate domain models, application services, infrastructure adapters, API endpoints and tests.

Use dependency injection and clear interfaces.

Avoid circular dependencies between modules.

Define transactional boundaries and use an outbox pattern where reliable asynchronous event delivery is required.

Do not introduce Kafka, a service mesh or unnecessary distributed services without a demonstrated requirement.

## 11. Database architecture

Design the PostgreSQL data model with:

- UUID identifiers.
- Organization ownership.
- Foreign key constraints.
- Appropriate indexes.
- Unique constraints.
- Explicit lifecycle states.
- UTC timestamps.
- Optimistic concurrency control where required.
- Immutable published challenge versions.
- Assessment attempt snapshots.
- Evaluation evidence.
- Audit events.
- Configurable retention policies.

Provide:

- Entity relationship diagrams.
- Table definitions.
- Relationships.
- Indexing strategy.
- Tenant isolation strategy.
- Row-Level Security strategy.
- Migration strategy.
- Backup and restore strategy.

Use Alembic for schema migrations.

Do not use automatic schema creation as the production migration strategy.

## 12. API architecture

Design a REST API under /api/v1.

Include:

- OpenAPI documentation.
- Consistent resource naming.
- Request and response schemas.
- Pagination.
- Filtering.
- Sorting.
- Consistent error responses using RFC 9457 where appropriate.
- Idempotency for relevant operations.
- Request correlation IDs.
- Authentication.
- Authorization.
- Rate limiting.
- API versioning.

Use WebSockets or another justified real-time mechanism for:

- Terminal communication.
- Workspace status.
- Assessment progress.
- Live interviewer observation.
- Evaluation status.

Document authentication, authorization, reconnection and scaling strategies for real-time connections.

## 13. UI and UX requirements

Create a professional enterprise SaaS design inspired by Linear, GitHub, Vercel and VS Code.

Support:

- Light and dark themes.
- Responsive layouts.
- Accessible components.
- WCAG 2.2 AA as a design target.
- Consistent typography.
- Consistent spacing.
- Loading states.
- Empty states.
- Error states.
- Confirmation dialogs.
- Toast notifications.
- Keyboard navigation.
- Internationalization-ready architecture.

Create separate layouts for:

- Platform administration.
- Organization administration.
- Recruiter and interviewer workspace.
- Challenge author workspace.
- Candidate examination workspace.

Define a design system and reusable UI components.

Do not create a generic dashboard with disconnected placeholder functionality.

## 14. Repository structure

Use a monorepo with a structure similar to:

```text
skillforge-platform/
├── apps/
│   ├── web/
│   ├── api/
│   └── worker/
├── packages/
│   ├── challenge-sdk/
│   ├── evaluation-engine/
│   ├── sandbox-providers/
│   └── shared-types/
├── challenges/
│   ├── examples/
│   ├── coding/
│   ├── linux/
│   ├── kubernetes/
│   ├── terraform/
│   ├── cicd/
│   └── architecture/
├── infrastructure/
│   ├── docker/
│   ├── helm/
│   └── terraform/
│       ├── modules/
│       └── environments/
├── policies/
├── scripts/
├── tests/
│   ├── integration/
│   ├── e2e/
│   └── security/
├── docs/
│   ├── architecture/
│   ├── product/
│   ├── security/
│   ├── api/
│   ├── operations/
│   └── adr/
├── .cursor/
│   └── rules/
├── .github/
│   └── workflows/
├── AGENTS.md
├── docker-compose.yml
├── Makefile
├── .env.example
├── .gitignore
├── CONTRIBUTING.md
├── SECURITY.md
├── CHANGELOG.md
└── README.md
```

Refine this structure where necessary and document the reasoning.

Avoid creating empty packages or unnecessary abstractions without a planned implementation.

## 15. Engineering standards

Enforce:

- Clean and maintainable code.
- Strict TypeScript.
- Python type annotations.
- Consistent naming conventions.
- Dependency injection.
- Explicit error handling.
- Structured logging.
- Automated formatting.
- Static analysis.
- Conventional Commits.
- Semantic Versioning.
- Code review guidelines.
- Pull request templates.
- Dependency lockfiles.
- Reproducible builds.
- Environment-based configuration.
- No hardcoded credentials.
- No committed secrets.
- No unexplained TODO placeholders in completed features.

Generate Cursor project rules covering architecture, frontend, backend, security, testing, database migrations, Terraform and documentation.

## 16. Testing strategy

Define a comprehensive testing strategy including:

- Unit tests.
- Integration tests.
- API contract tests.
- End-to-end tests.
- Authorization tests.
- Cross-tenant isolation tests.
- Database migration tests.
- Evaluation engine tests.
- Sandbox lifecycle tests.
- Security regression tests.
- Performance tests.
- Failure recovery tests.

Prioritize critical behavior and meaningful coverage over artificial coverage targets.

Every feature must include acceptance criteria and relevant automated tests.

## 17. DevSecOps and infrastructure

Design GitHub Actions pipelines for:

- Frontend linting and testing.
- Backend linting and testing.
- Integration testing.
- Container builds.
- Dependency scanning.
- Secret scanning.
- SAST.
- Container vulnerability scanning.
- SBOM generation.
- Terraform validation.
- Helm validation.
- Artifact publishing.
- Deployment.

Provide reusable Terraform modules and separate environment configurations.

Support:

- Local development.
- Development environment.
- Staging environment.
- Production environment.

Use secure remote Terraform state, environment isolation and workload identity where supported.

Do not provision paid cloud infrastructure without explicit approval.

## 18. Privacy and regulatory requirements

Design the platform for GDPR compliance and responsible use in European recruitment contexts.

Address:

- Candidate consent where applicable.
- Lawful processing.
- Data minimization.
- Data retention.
- Data deletion.
- Candidate data access and export.
- Auditability.
- Data residency.
- Session recording transparency.
- Human oversight of AI-assisted assessments.
- Bias and discrimination risks.
- Applicable EU AI Act requirements.

Do not introduce biometric identification, emotion recognition or covert candidate surveillance.

AI must not independently make hiring decisions.

## 19. Development roadmap

### Phase 0 — Product and architecture foundation

Prepare the complete requirements, architecture, data model, security design, UI strategy, API contracts, engineering standards and implementation backlog.

### Phase 1 — Core assessment platform

Implement:

- Authentication.
- Multi-tenancy.
- RBAC.
- Organization management.
- Candidate management.
- Challenge management.
- Knowledge-based challenges.
- Assessment templates.
- Candidate invitations.
- Assessment execution.
- Timer.
- Automated scoring.
- Manual evaluation.
- Basic reporting.
- Audit logging.

### Phase 2 — Practical execution platform

Implement:

- Browser IDE.
- Browser terminal.
- Secure sandbox orchestration.
- Coding challenges.
- Linux challenges.
- Evaluation engine.
- Artifact collection.
- Workspace cleanup.

### Phase 3 — Advanced engineering assessments

Implement:

- Kubernetes challenges.
- Terraform challenges.
- CI/CD challenges.
- Security challenges.
- Architecture diagram challenges.
- Challenge as Code.
- Challenge SDK and CLI.
- Advanced evaluation rubrics.

### Phase 4 — Enterprise capabilities

Implement:

- Live interviewer observation.
- Session replay where authorized.
- Advanced reporting.
- Enterprise SSO.
- Organization branding.
- Cloud sandbox providers.
- Cost tracking.
- Optional AI-assisted evaluation.

All phases must extend the same standalone SkillForge platform.

## 20. Initial deliverables

For the first execution of this prompt, perform **Phase 0 only**.

Inspect the repository before creating or modifying files.

Prepare the following deliverables:

1. README.md
2. AGENTS.md
3. docs/product/PRODUCT_VISION.md
4. docs/product/SOFTWARE_REQUIREMENTS_SPECIFICATION.md
5. docs/product/USER_STORIES.md
6. docs/product/IMPLEMENTATION_ROADMAP.md
7. docs/product/PRODUCT_BACKLOG.md
8. docs/architecture/SYSTEM_ARCHITECTURE.md
9. docs/architecture/DATABASE_DESIGN.md
10. docs/architecture/CHALLENGE_ENGINE_DESIGN.md
11. docs/architecture/EVALUATION_ENGINE_DESIGN.md
12. docs/architecture/SANDBOX_ORCHESTRATION_DESIGN.md
13. docs/architecture/FRONTEND_ARCHITECTURE.md
14. docs/architecture/BACKEND_ARCHITECTURE.md
15. docs/api/API_DESIGN.md
16. docs/security/SECURITY_ARCHITECTURE.md
17. docs/security/THREAT_MODEL.md
18. docs/security/PRIVACY_AND_COMPLIANCE.md
19. docs/operations/DEPLOYMENT_STRATEGY.md
20. docs/operations/OBSERVABILITY_STRATEGY.md
21. docs/operations/TESTING_STRATEGY.md
22. docs/operations/DISASTER_RECOVERY.md
23. docs/adr/README.md
24. CONTRIBUTING.md
25. SECURITY.md
26. Initial Cursor project rules.

Include Mermaid diagrams for:

- System context.
- Container architecture.
- Component architecture.
- Deployment architecture.
- Entity relationships.
- Assessment lifecycle.
- Sandbox lifecycle.
- Evaluation workflow.
- Authentication and authorization.
- Candidate invitation workflow.
- Trust boundaries.
- CI/CD workflow.

Create initial Architecture Decision Records covering:

- Modular monolith architecture.
- Monorepo strategy.
- Technology stack.
- Multi-tenancy and tenant isolation.
- Authentication strategy.
- Asynchronous task processing.
- Sandbox isolation.
- Workspace provisioning.
- Challenge as Code.
- Evaluation engine extensibility.
- Object storage.
- AI-assisted evaluation.

The product backlog must include epics, features, user stories, priorities, dependencies, acceptance criteria and estimated complexity.

## 21. Execution rules

Follow these rules throughout the project:

1. Inspect existing files before modifying them.
2. Never overwrite unrelated existing work.
3. Identify assumptions, risks and architectural trade-offs.
4. Distinguish confirmed requirements from proposed decisions.
5. Record significant technical decisions in ADRs.
6. Keep documentation consistent with implementation.
7. Do not claim a feature is complete without verification.
8. Do not fabricate test results.
9. Do not provision external infrastructure without approval.
10. Do not commit credentials or secrets.
11. Do not automatically publish or push to a remote repository.
12. Stop at the end of each approved phase.
13. Present a summary of created files, decisions, risks, blockers and next steps.
14. Ask for approval before proceeding to the next implementation phase.

## 22. Start now

Begin with Phase 0.

First, inspect the repository and prepare a structured execution plan.

Then create the product and architecture documentation in logical batches.

Validate consistency between requirements, architecture, database design, API design, security controls and the implementation backlog.

Do not implement the application yet.

At the end, provide:

- Executive summary.
- Architecture overview.
- List of created documents.
- Key architectural decisions.
- Open questions.
- Security risks.
- Technology compatibility concerns.
- Estimated implementation complexity.
- Recommended Phase 1 implementation sequence.
- Definition of Done for Phase 0.

Wait for my approval before starting Phase 1.
