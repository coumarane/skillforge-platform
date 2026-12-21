# Security architecture

| | |
| --- | --- |
| Status | Design baseline with partial control-plane implementation; see docs/reviews/001-remediation-report.md for local verification. Execution checklist remains unverified. |
| Version | 0.1.0 |
| Date | 2026-12-17 |

This document is the control design. The threat model is the attack-oriented view. Privacy is the regulatory view. If they disagree, the stricter statement applies and the documents should be corrected together.

## 1. Principles

1. Candidate code, files, commands, and network traffic are hostile.
2. The browser is not an enforcement point.
3. The control plane and the execution plane do not share credentials.
4. A namespace, a container, or a virtual network alone is not a security boundary for untrusted work. Isolation is defense in depth: identity, runtime, syscall filter, network, and resource limits.
5. Confidential evaluation material is never mounted into a candidate-controlled filesystem.
6. Official scores are computed in the trusted plane.
7. Platform operators do not get casual access to candidate content.
8. Secrets are not in git, images, or logs.

## 2. Trust boundaries

```mermaid
flowchart TB
  subgraph untrusted [Untrusted]
    cbrowser[Candidate browser]
    workspace[Candidate workspace Phase 2]
  end
  subgraph staffb [Staff boundary]
    sbrowser[Staff browser]
  end
  subgraph control [Control plane]
    web[Next.js]
    api[API]
    worker[Trusted worker]
  end
  subgraph stores [Data]
    pg[(PostgreSQL)]
    obj[(Confidential objects)]
    pub[(Public objects)]
  end
  subgraph idb [Identity]
    kc[Keycloak]
  end
  cbrowser -->|session cookie| web
  sbrowser -->|session cookie| web
  web --> api
  api --> pg
  api --> pub
  worker --> pg
  worker --> obj
  api -->|OIDC code| kc
  workspace -->|terminal bytes via gateway| api
  worker -->|collect artifacts no platform creds in workspace| workspace
```

Crossing from the workspace into the control plane is allowed only through the gateway and the artifact collector. The workspace has no route to PostgreSQL, Valkey, the confidential bucket, or the cloud metadata address.

## 3. Identity and session controls

```mermaid
flowchart TB
  user[User]
  web[Web app]
  idp[OIDC provider]
  api[API]
  sess[(sessions)]
  rls[RLS session vars]
  user --> web
  web -->|authorization code plus PKCE| idp
  idp -->|code| web
  web --> api
  api -->|token hash| sess
  api -->|set_config organization and user| rls
```

| Control | Requirement |
| --- | --- |
| Staff login | Authorization code with PKCE, state, and nonce |
| Cookie | `HttpOnly`, `Secure` outside local, `SameSite=Lax`, path scoped |
| Session storage | PostgreSQL, hashed token, revocable |
| CSRF | SameSite plus a double-submit token on cookie-authenticated mutations once the app is on a site where Lax is not enough. Proposed: require a CSRF header on all state-changing requests in Phase 1, checked by the API. |
| Candidate entry | Single-use invitation, hashed at rest, scoped session |
| Step-up for break-glass | Reason and audit before elevation. Opening a grant, and creating or suspending an organization, needs a second-factor sign-in at most `PLATFORM_RECENT_MFA_MINUTES` (5) old; the client re-authenticates with `prompt=login` and `max_age=0` |
| Platform session limits | Platform permissions end `PLATFORM_SESSION_MAX_MINUTES` (60) after the second-factor sign-in or after `PLATFORM_SESSION_IDLE_MINUTES` (15) idle, checked by the API on every request; grants last at most `BREAK_GLASS_MAX_MINUTES` (30). See `docs/api/API_DESIGN.md` section 3, Break-glass |
| Provider tokens | Read once in the callback and discarded. SkillForge stores no access or refresh token, so the provider's token lifetimes never extend a SkillForge session |
| OIDC client secret | Environment or a secret manager, never in the image |

Password storage for staff is Keycloak's job. SkillForge does not add a local password hash.

Service-to-service calls inside the cluster use the network policy plus, where the platform supports it, workload identity. They do not use a long-lived shared API key in a ConfigMap.

## 4. Authorization controls

- Every route declares its access with exactly one dependency from `apps/api/src/skillforge/authorization.py`: `requires(permission, ...)` (the session holds at least one of them), `signed_in()` (any session; only for routes about the session itself) or `public(reason)` (no session; the reason names what protects the route, such as a single-use token). `tests/test_authorization.py` fails when a route has no declaration or two, and compares every route's access with a reviewed table, so a loosened check shows up in review. Handlers never check a role name.
- The declaration is the first check, not the only one. Services keep their `require` calls and narrow rows to the principal (own attempt, own report, active organization under RLS).
- Roles map to permissions in `apps/api/src/skillforge/permissions.py`. The same unit test parses the SRS section 4.3 table and fails when a role's grants differ. Scoped cells ("self", "assigned") are either granted with the scope recorded in `SCOPED_GRANTS` or left out with the reason in `SCOPED_NOT_GRANTED`. `tests/integration/test_authorization_matrix.py` calls every permission route as every role under forced RLS.
- The Platform Administrator role adds only `platform.*` permissions, and only to a session whose sign-in proved a second factor, within the platform session limits. Break-glass access to organization content (E2-06) is a time-bounded, audited grant.
- Row-level security is on and forced for the application role.
- Candidate scope is a session flag set by the server, tested by integration tests.
- 404 hides cross-tenant existence.
- Solutions and hidden tests have a separate permission and a separate bucket.
- The Auditor role has no grant on submission content.
- CORS allows only configured origins, the methods `GET`, `POST`, `PUT`, `PATCH` and `DELETE`, and the headers `content-type`, `x-csrf-token`, `idempotency-key` and `x-correlation-id`. `*` is refused with credentials. Interactive API documentation is served only when `SKILLFORGE_ENV=local`.

Permission evaluation order:

1. Session valid and not revoked.
2. Organization active, or the route is platform-scoped.
3. Membership active.
4. Permission present.
5. Resource in tenant, enforced again by RLS.
6. Resource-level rule (own attempt, assigned event, confidential flag).

## 5. Data controls

| Data | Control |
| --- | --- |
| Transport | TLS everywhere except the documented local compose network |
| PostgreSQL at rest | Disk encryption or volume encryption supplied by the operator |
| Object storage at rest | Server-side encryption. Confidential bucket policy denies the API role's candidate-download path. Phase 1 downloads are mediated by the API, so the browser never holds storage credentials. |
| Backups | Encrypted, access logged, same retention as the strictest data they contain |
| Secrets | Not in the database in plaintext. Invitation tokens and session tokens are hashed. OIDC secrets are not stored in application tables. |
| Logs | Redaction filter. No Markdown bodies, no tokens, no SQL bind values that are answer keys. |
| Exports | Authorized, audited, organization-scoped |

Application-level encryption of candidate emails is not in Phase 1. Disk and backup encryption are the requirement. Field-level encryption can be added if an operator's threat model requires database administrators to be blind to emails; that is an ADR-level change because it breaks ordinary search.

## 6. Execution controls

These apply when `execution_enabled` becomes true. Until then the control is: the flag is false and workspace routes do not exist in behavior.

| Control | Detail |
| --- | --- |
| Plane separation | Different nodes or cluster, different IAM, no database credentials |
| Runtime | gVisor, Kata Containers, or a disposable VM |
| User | Non-root uid, no privilege escalation |
| Capabilities | Drop all, add back only if a challenge type's ADR says why |
| Seccomp | Runtime default or stricter |
| Filesystem | Read-only root where the challenge allows a writable work directory |
| Privileged | Forbidden |
| Docker socket | Forbidden |
| Network | Default deny egress and ingress, explicit terminal ingress, metadata IP denied |
| Resources | CPU, memory, PIDs, disk, wall clock |
| Images | Digest pinned, scanned, non-root |
| Credentials | No cloud role, no IRSA, no managed identity on candidate nodes |
| Evaluation | Separate job, confidential mount, no candidate shell |

A Kubernetes `NetworkPolicy` is required and not sufficient. The runtime and the node pool matter because a container escape that lands on a node with the platform's IAM role is a total compromise. Candidate nodes have no IAM role that can read secrets.

## 7. Application controls

| Risk | Control |
| --- | --- |
| Injection | Parameterized SQL through SQLAlchemy. No string-built SQL. Markdown sanitized. |
| XSS | React's default escaping plus the Markdown sanitizer |
| CSRF | Header token on mutations |
| SSRF | The API does not fetch URLs supplied by candidates in Phase 1. Phase 2 egress is on the workspace, default deny. |
| Upload | Size, type allowlist, no extraction on the API host, generated object keys |
| Regex | Not used on author patterns with Python `re`. Deferred to a linear-time engine. |
| Rate limit | Login, callback and redeem are enforced with Valkey counters. Submit and public tests follow in later issues. |
| Dependency | Lockfiles, image digests, CI scanning, SBOM |
| Audit | Append-only grants, hash chain, break-glass logged first |

## 8. WebSocket controls

Specified for Phase 2 implementation:

- Ticket is signed, short-lived, single-use, and channel-bound.
- Upgrade re-checks session revocation.
- The ticket is not logged.
- One workspace socket does not subscribe to another organization's channel.
- Message size is capped. Terminal input is bytes, not a JSON command the API `eval`s.
- Idle timeout closes the socket. The workspace expiry closes it as well.

## 9. Supply chain

- Commit lockfiles.
- Pin container base images by digest in the deployment manifests when those manifests exist.
- GitHub Actions pinned by SHA when workflows exist.
- Dependency review and secret scanning on pull requests.
- Container scanning and an SBOM stored with the image.
- Challenge images are part of the same scanning gate before a challenge version can reference them.

## 10. Security acceptance criteria for execution

Execution cannot be enabled until every item below has an automated test or a documented manual test with a recorded result. "We configured a NetworkPolicy" is not a result.

1. Candidate workload runs as non-root and a test confirms `id` is not 0.
2. `--privileged` is absent and a capability probe shows the drop.
3. The host Docker socket is not present in the mount table.
4. Egress to `169.254.169.254` fails.
5. Egress to the PostgreSQL and metadata networks of the control plane fails.
6. A process in the workspace cannot read a confidential test file by any path the challenge uses.
7. The worker evaluates hidden tests from a different workload identity.
8. A candidate-controlled file that prints `score=100` does not change the official score.
9. CPU and memory limits are enforced, verified by a cgroup observation or an OOM kill of a deliberate allocator.
10. Wall-clock timeout kills the evaluation and records `timed_out`.
11. Destroy removes the workload, verified by a list call after destroy.
12. A workspace id from organization A cannot be opened with a ticket from organization B.
13. Logs of the test run do not contain the hidden test body.
14. The node role used by the candidate pool cannot `GetObject` on the confidential bucket and cannot read the database secret.

Sign-off is a short record in the operations log: date, commit SHA, provider key, person responsible. It is not a checkbox in a pull request description alone.

## 11. Operational security

- Separate migration credentials from runtime credentials.
- Separate Keycloak admin credentials from the application OIDC client.
- Rotate the session signing key by accepting two keys during a window, then dropping the old one. Document the procedure when sessions exist.
- Admin access to production is individual, logged, and not a shared shell account.
- Backups are restored in a drill before the first production candidate data. The drill is a Phase 1 P1 backlog item for local volumes and a production gate before real candidate data.

## 12. What this design does not claim

Phase 0 has not been penetration tested. The checklist has not been executed. Controls described in the future tense are requirements on later phases, not statements that the current tree enforces them.
