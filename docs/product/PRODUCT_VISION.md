# Product vision

| | |
| --- | --- |
| Status | Phase 0 baseline |
| Version | 0.1.0 |
| Date | 2026-12-17 |

## Purpose

SkillForge exists so engineering organizations can see how a person works a technical problem, not only whether they picked a correct option. The product serves recruiting and internal assessment for software, infrastructure, reliability, security, data, and architecture skills.

The tagline is the product constraint: **Assess skills. Not just answers.**

## Who it is for

| Actor | Need |
| --- | --- |
| Organization Administrator | Run the tenant, its people, its retention rules, and its quotas |
| Challenge Author | Build a versioned library of tasks with clear criteria |
| Recruiter | Assemble an assessment, invite candidates, and follow progress |
| Interviewer | Watch an attempt, score judgment-based work, and explain the result |
| Candidate | Complete a fair, recoverable assessment without leaking other tenants' data |
| Auditor | Reconstruct who did what, without casual access to answer content |
| Platform Administrator | Operate the installation and its tenants, with audited break-glass access |

A person may belong to more than one organization and hold different roles in each.

## Product principles

1. **Evidence over rank.** Every official score points at a criterion, a submission, and an evaluation record. The product does not emit an opaque "hire / no hire" decision.
2. **The same attempt is reproducible.** A published challenge version does not change under an attempt that already started.
3. **The server owns time and trust.** The timer, the deadline, and the score are computed on the server. Candidate-controlled processes are inputs, not authorities.
4. **Isolation is a feature.** Organizations cannot read each other's candidates, challenges, or results. Candidates cannot read solutions, hidden tests, or other candidates.
5. **Practical work runs outside the control plane.** Untrusted code executes in a separate plane with a provider interface. The first release does not pretend that plane exists.
6. **Humans remain accountable.** Automated checks score what they can prove. Rubrics and any future AI assistance require a person before a result is official.
7. **Privacy is a requirement, not a setting buried in phase four.** Retention, export, and deletion are part of the core candidate model.
8. **Commercialize later without a rewrite.** Shared-schema multi-tenancy, organization ownership, and an OIDC boundary are present from the first schema so a hosted SaaS offering does not require a new data model.

## In scope

- Knowledge and scenario assessments in Phase 1.
- Practical Linux, coding, and container challenges in Phase 2, after security acceptance.
- Kubernetes, Terraform, CI/CD, security, and architecture challenges in Phase 3, plus a Git-compatible challenge package.
- Live observation, session replay where authorized, enterprise identity configuration, branding, cloud sandboxes, cost attribution, and advisory AI in Phase 4.

The full requirement list is the [software requirements specification](SOFTWARE_REQUIREMENTS_SPECIFICATION.md). The delivery order is the [roadmap](IMPLEMENTATION_ROADMAP.md).

## Out of scope

- CTFd integration or migration.
- Biometric identification, emotion recognition, and covert monitoring.
- AI that independently accepts, rejects, or ranks candidates for hire.
- A marketplace, billing, or payment product in the current roadmap.
- Peer-to-peer candidate chat.
- Mobile native applications. The candidate workspace is a browser application.
- Replacing a customer's identity provider. SkillForge consumes OIDC.

## Experience

The interface should feel like a serious engineering tool: calm, dense, and keyboard-friendly, in the spirit of Linear, GitHub, Vercel, and VS Code. The candidate view is an examination environment, not an administration console. Light and dark themes, accessible components, and an internationalization-ready structure are part of the design target (WCAG 2.2 AA).

Five layouts stay distinct:

- Platform administration.
- Organization administration.
- Recruiter and interviewer workspace.
- Challenge author workspace.
- Candidate examination workspace.

## Commercial shape

The first deployments are self-hosted and cloud-agnostic. The data model is multi-tenant from the start so a later hosted service can run many organizations on one control plane. Isolation is application authorization plus PostgreSQL row-level security. Hosted billing, customer-managed keys, and region routing are future work; the schema keeps an organization region and quota record so those features have a place to attach.

## Success for the product

SkillForge is succeeding when an organization can:

- Publish a versioned assessment and invite a candidate with an expiring single-use link.
- Survive a browser refresh without losing answers or the official deadline.
- Score objective items automatically and narrative items with a rubric.
- Hand the candidate and the hiring manager a report where each point is explainable.
- Show an auditor who invited, who scored, and who exported data.
- Add a new challenge type without branching the core assessment loop on that type.

## Non-goals for the first build

Phase 1 does not include a terminal, a sandbox, live proctoring, or AI scoring. Shipping those early would either be fake or unsafe. The vision describes the destination; the roadmap describes the gate.
