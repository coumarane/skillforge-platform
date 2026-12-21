# Security policy

SkillForge 0.1.0-rc.1 is a Phase 1 release candidate. It runs locally, with OIDC sign-in through Keycloak. There is no production deployment, and candidate code execution remains disabled. This policy applies now to the implementation and its tooling.

## Reporting a vulnerability

The repository is `coumarane/skillforge-platform`. Use its private vulnerability reporting channel if the owner has enabled it; availability has not been remotely verified. If unavailable, request a private contact channel from the owner without disclosing vulnerability details publicly. No reporting email address has been verified. Do not send sensitive reports to the historical `skillforge-labs` location.

Include:

- A description of the issue and the impact.
- The version, commit, or document section affected.
- The steps required to reproduce it, if a build exists.
- Any logs with secrets and personal data removed.

Do not include live candidate data, access tokens, or exploit payloads aimed at a third party.

## Response targets

These are design targets for when a release exists. They have not been exercised.

| Severity | First response | Mitigation target |
| --- | --- | --- |
| Critical (sandbox escape, cross-tenant data access, auth bypass) | 1 business day | Contain immediately, patch or disable the feature as soon as a fix is verified |
| High | 2 business days | Next patch release |
| Medium | 5 business days | Scheduled release |
| Low | 10 business days | Backlog |

Critical execution flaws disable candidate code execution until the fix is verified. Disabling execution is preferable to leaving a sandbox online.

## Supported versions

| Version | Supported |
| --- | --- |
| 0.1.0-rc.1 (release candidate, local only) | Best-effort review; no production support claim |
| Future 0.x releases | Will be listed here when they exist |

## Scope

In scope once the system runs:

- Authentication and session handling.
- Authorization and cross-tenant access.
- Invitation token handling.
- Candidate data exposure.
- Sandbox isolation and network controls.
- Evaluation integrity and hidden-test exposure.
- Dependency and supply-chain issues in supported releases.

Out of scope:

- Issues that require physical access to a self-hosted operator's machines.
- Social engineering of an operator's staff.
- Vulnerabilities in unmodified upstream products that are not reachable through SkillForge's configuration. Report those upstream, and still tell us if our documented configuration is unsafe.

## Safe harbor

The project will not pursue legal action against people who, in good faith:

- Test only systems they own or are explicitly authorized to test.
- Avoid privacy violations, data destruction, and service degradation.
- Give the maintainers a reasonable window to mitigate before public disclosure.

Self-hosted deployments are operated by their owners. A report about a third party's deployment must go to that operator unless the defect is in this project.

## Hardening expectations for later phases

The security architecture requires isolated execution, non-root workloads, default-deny networking, no platform credentials in candidate environments, encrypted transport, encrypted sensitive data at rest, tenant isolation, and tamper-evident audit records. Those controls are specified in `docs/security/SECURITY_ARCHITECTURE.md`. Some control-plane protections have local integration evidence; the execution checklist is still unverified and execution remains disabled. Refer to the remediation report for exact commands, results and limitations.
