# Threat model

| | |
| --- | --- |
| Status | Phase 0 baseline |
| Method | STRIDE against the trust boundaries in the security architecture, plus the abuse cases named in the product prompt |
| Version | 0.1.0 |
| Date | 2026-12-17 |

This is a design threat model. It identifies what we will build controls and tests for. It is not a pentest report and it records no exploit procedures.

## 1. Assets

| Asset | Why it matters |
| --- | --- |
| Candidate personal data | Legal duty and personal harm if leaked |
| Submissions | Integrity of the assessment |
| Hidden tests and solutions | Fairness and intellectual property of the organization |
| Official scores and reports | Decisions about people depend on them being explainable and unaltered |
| Session and invitation secrets | Account takeover |
| Platform credentials | Full compromise if they reach a sandbox |
| Audit log | The evidence that the other controls worked |
| Availability of the control plane | Candidates mid-attempt cannot be stranded by a trivial flood |

## 2. Actors

| Actor | Position |
| --- | --- |
| External candidate | Untrusted, holds a scoped session and, later, a shell |
| Malicious candidate | Same access, hostile intent |
| Curious staff member | Authenticated, may lack a given permission |
| Compromised staff account | Authenticated with real permissions |
| Platform operator | Infrastructure access, should not have casual content access |
| Another tenant | Authenticated in a different organization |
| Internet client | No session |
| Supply-chain attacker | Malicious dependency or image |

## 3. System decomposition

Boundaries are the browser, the control plane, the data stores, the identity provider, and the execution plane. Data flows that cross them are the places controls have to exist, not only inside one service.

## 4. Threat register

Severity is the design priority: **Critical** must be mitigated before the feature ships, **High** before the phase exits, **Medium** scheduled, **Low** accepted with a note.

| ID | Threat | STRIDE | Sev | Mitigation | Phase |
| --- | --- | --- | --- | --- | --- |
| T-01 | Sandbox escape to the node | Elevation | Critical | gVisor, Kata, or VM; non-root; no privileged; dropped caps; seccomp; dedicated node pool without platform IAM | 2, gate |
| T-02 | Escape leading to platform credentials | Elevation, Information disclosure | Critical | No platform roles on candidate nodes; no injected secrets; metadata IP blocked | 2, gate |
| T-03 | Cross-tenant read or write | Information disclosure, Tampering | Critical | Application checks, RLS forced, 404 on foreign ids, integration tests | 1 |
| T-04 | Candidate reads another candidate in the same org | Information disclosure | Critical | Candidate-scope session flag and RLS predicate, tests | 1 |
| T-05 | Stolen session cookie | Spoofing | High | HttpOnly, Secure, SameSite, revocation, short session for candidates, CSRF header | 1 |
| T-06 | Invitation token theft or replay | Spoofing | High | Single use, hashed storage, expiry, rate limit, not logged | 1 |
| T-07 | Staff token or OIDC secret in the repository | Information disclosure | High | Secret scanning, no defaults in production, `.gitignore` | 1 |
| T-08 | Resource exhaustion via attempts or, later, workspaces | Denial of service | High | Rate limits, quotas, statement timeouts, workspace cpu/memory/pid limits | 1 and 2 |
| T-09 | Malicious upload | Tampering, Denial of service | High | Size and type limits, no archive extraction on the API, generated keys | 1 |
| T-10 | Candidate influences the official score | Tampering | Critical | Server-side scoring; untrusted processes are not score authorities; hidden tests not in the workspace | 1 for knowledge, 2 for practical |
| T-11 | Hidden test exposure through API, snapshot, error, or mount | Information disclosure | Critical | Public projection, separate bucket, evidence redaction, mount tests | 1 and 2 |
| T-12 | SSRF from the API or the workspace | Elevation, Information disclosure | High | API does not fetch candidate URLs in Phase 1. Workspace egress default deny. Metadata denied. | 1 and 2 |
| T-13 | SQL injection | Tampering | High | SQLAlchemy parameters, ban on raw SQL string concat, review rule | 1 |
| T-14 | Markdown or stored XSS | Tampering | High | Sanitized Markdown, React escaping | 1 |
| T-15 | WebSocket subscribes to another user's channel | Elevation | Critical | Channel-bound single-use ticket, re-check on upgrade, tests | 2 |
| T-16 | Evaluation regex denial of service | Denial of service | High | Linear-time engine, length caps, timeout. Strategy not shipped in Phase 1. | 2 |
| T-17 | Supply-chain compromise of a dependency or base image | Tampering | High | Lockfiles, digest pins, scanning, SBOM, pinned Actions | 1 |
| T-18 | Log or trace leakage of answers or tokens | Information disclosure | High | Redaction filter, tests that a known token does not appear in log capture | 1 |
| T-19 | Audit log alteration | Repudiation | High | Application role has `SELECT` only on `audit_events`. Appends lock `audit_chain_heads` and write through `skillforge_append_audit`. Hash version 2 covers every stored field. Triggers refuse `UPDATE` and `DELETE`. `POST /audit-events:verify` and `skillforge audit verify` recompute the chain. | 1 |
| T-20 | Platform admin browses candidate content | Information disclosure | High | Platform permissions grant no candidate read. `GET /attempts/{id}/submissions` requires an unexpired `break_glass_grants` row, sets `app.break_glass` for that organization only, and writes the grant audit row before any elevated read. Denial without a grant is audited. Grants last at most 60 minutes, the database refuses to extend or reinstate them, and any platform administrator can revoke one early. Grant, read and revocation are audited in the platform chain and in the organization's own chain. Platform permissions require an MFA sign-in, checked by SkillForge from the ID token `amr` claim, not only by the identity provider. Local Keycloak tags password and OTP steps and the seeded platform administrator has an OTP credential. | 1 |
| T-21 | Clock tampering to extend an attempt | Tampering | High | Server deadline, client clock ignored | 1 |
| T-22 | Stale published challenge mutated | Tampering | High | Trigger plus digest, test update fails | 1 |
| T-23 | Outbox replay double-scores | Tampering | Medium | Idempotent evaluation on attempt id, latest success wins without summing duplicates | 1 |
| T-24 | Data exfiltration from a workspace via allowed egress | Information disclosure | High | Default deny, explicit hosts reviewed with the challenge, no platform network route | 2 |
| T-25 | Compromised author publishes a challenge image that phones home | Information disclosure | High | Image review and scan gate, default deny egress, digest pin | 2 |
| T-26 | AI suggestion treated as a decision or sent hidden tests | Information disclosure, Repudiation | High | Advisory flag cannot be official; prompt excludes hidden tests; feature default off | 4 |
| T-27 | Retention job deletes the wrong tenant | Denial of service, Tampering | High | Job sets tenant GUC per row, test with two orgs, legal hold | 1 |
| T-28 | CSRF on cookie session | Elevation | High | CSRF header on mutations | 1 |
| T-29 | Insecure direct object reference on assets | Information disclosure | High | Asset read checks visibility and permission, 404 otherwise | 1 |
| T-30 | Keycloak misconfiguration (open registration, weak redirect) | Spoofing | High | Documented realm baseline: no open registration, exact redirect URIs, confidential client, S256 PKCE required, no direct password grant. The generated local realm matches any loopback port (RFC 8252) because dev ports are random; production must not | 1 |
| T-31 | Backup restored into a less protected environment and forgotten | Information disclosure | Medium | Restore drill procedure, access control on backup buckets, labeling | 1 ops |
| T-32 | Denial of service through expensive reports | Denial of service | Medium | Pagination, export size caps, async export if a candidate's history is large | 1 |
| T-33 | Observer watches a candidate without disclosure | Repudiation, privacy | Critical | Observation flag fail-closed, candidate-visible banner, audit | 4 |
| T-34 | Shared Kubernetes namespace treated as isolation between candidates | Elevation | Critical | Not an accepted design. Providers must use the stronger controls. A namespace-only provider cannot be registered. | 2 |
| T-35 | Login CSRF, code interception or token substitution in the OIDC callback | Spoofing | High | Single-use hashed `state` with 10-minute expiry, S256 PKCE, `nonce` bound to the ID token, signature/issuer/audience/expiry checks, asymmetric algorithms only, same-origin `returnTo`; tests in `tests/test_identity.py` and `tests/integration/test_oidc.py` | 1 |
| T-36 | Staff session reaches another organization by switching, or a membership listing leaks other tenants | Elevation, Information disclosure | High | The active organization is stored on the server session and changed only by `POST /me/organization`, which accepts only an active staff membership in an active organization (404 otherwise, including for candidate sessions). Memberships are listed by the `SECURITY DEFINER` function `skillforge_staff_memberships()`, which returns only rows of `app.current_user_id`; RLS on `membership_roles` and `organizations` is unchanged. Staff routes refuse with `organization-required` until a choice is made. Switching is audited in the new organization without the previous organization's id. | 1 |
| T-37 | Staff navigation or organization data rendered to a candidate session, or hidden UI treated as the authorization control | Information disclosure, Elevation | Medium | The staff shell renders nothing from an organization unless `/me` reports a staff session whose active organization matches the URL; a candidate session gets a notice without navigation or organization names. Navigation hides items the role lacks, and a direct URL renders "Page not found", but every API route still declares and checks its permission (`authorization.requires`, then `services.require`). Shell tests in `apps/web/components/staff-shell.test.tsx` and `apps/web/lib/session.test.ts`; API refusal of a role without the permission in `tests/integration/test_flow.py`. | 1 |
| T-38 | Account takeover through a forwarded staff invitation | Spoofing | High | Invitation tokens are hashed, single use and expire. Acceptance requires a completed OIDC sign-in whose verified email matches the invited email. `(issuer, subject)` is immutable. Tests in `tests/integration/test_members.py`. | 1 |

## 5. Abuse cases from the product prompt

| Case | Register |
| --- | --- |
| Sandbox escape | T-01, T-02, T-34 |
| Cross-tenant access | T-03 |
| Credential theft | T-02, T-05, T-06, T-07 |
| Resource exhaustion | T-08, T-16, T-32 |
| Malicious submissions | T-09, T-10, T-13 |
| Evaluation manipulation | T-10, T-23 |
| Hidden test exposure | T-11 |
| SSRF | T-12 |
| Injection | T-13, T-14 |
| WebSocket authorization | T-15 |
| Supply chain | T-17, T-25 |
| Data exfiltration | T-04, T-11, T-18, T-24, T-29 |

## 6. Accepted risks

| Risk | Acceptance | Review |
| --- | --- | --- |
| A determined candidate with a Phase 1 knowledge exam can use another device. Phase 1 is not a proctored lockdown browser. | Accepted for Phase 1. The product measures answers, not physical presence. | Revisit if a customer requires proctoring. Proctoring must not become covert surveillance. |
| Email delivery can be delayed, so an invitation sits unused. | Accepted. The token expires. The recruiter can reissue, which revokes the previous hash. | Phase 1 |
| An Organization Administrator can read candidates in their own organization. | Accepted. They are the data controller's staff. Audit and deletion still apply. | Ongoing |
| Disk encryption is an operator control. The application cannot prove it. | Accepted as a deployment requirement, verified by the operator's checklist rather than by unit tests. | Before production data |
| gVisor does not stop every kernel bug in the host. | Accepted only as one layer. Node isolation and no platform IAM remain mandatory. | Phase 2 gate |

## 7. Security test mapping

| Test | Threats |
| --- | --- |
| RLS and candidate-scope integration suite | T-03, T-04, T-27 |
| Route permission inventory and role matrix, including signed-in session routes and the examination-shell attempt read (`apps/api/tests/test_authorization.py`, `tests/integration/test_authorization_matrix.py`) | T-03, T-20, T-37 |
| Immutability trigger test | T-22 |
| Deadline test with a skewed client fixture | T-21 |
| Log redaction test | T-18 |
| Asset visibility test | T-11, T-29 |
| Invitation replay test | T-06 |
| Execution checklist in the security architecture | T-01, T-02, T-10, T-11, T-12, T-15, T-24, T-34 |
| Advisory score cannot publish | T-26 |
| Observation flag test | T-33 |

## 8. Residual risk before Phase 2

Until the execution checklist is signed, the residual risk of sandbox escape is avoided by not running candidate code. Any pull request that sets `execution_enabled` true by default is a defect.

## 9. Review cadence

Update this register when a phase adds a boundary, when a provider is added, and when a test reveals a missing case. Close a threat only by pointing at the test or the operational record that demonstrates the mitigation. Do not close T-01 by linking to this document.
