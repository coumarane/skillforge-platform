# Backend architecture

| | |
| --- | --- |
| Status | Phase 0 baseline. No Python package is implemented. |
| Version | 0.1.0 |
| Date | 2026-12-17 |

The backend is a FastAPI application in `apps/api` with a Celery worker entrypoint. One codebase, two processes, one container image until sandbox dependencies justify a second image.

## 1. Layering

```text
skillforge/
  main.py                 # API process
  worker.py               # Celery process
  modules/
    identity/
      domain.py
      service.py
      repository.py       # interface
      sqlalchemy.py       # adapter
      router.py
    organizations/
    candidates/
    challenges/
    assessments/
    invitations/
    submissions/
    evaluation/
    workspaces/
    reporting/
    notifications/
    audit/
    administration/
  platform/
    config.py
    db.py
    errors.py
    logging.py
    rls.py
    outbox.py
    authz.py
```

Dependency direction:

```text
router → service → domain
                 ↘ repository interface
sqlalchemy adapter → repository interface
router does not import sqlalchemy adapter types in function signatures
```

Wiring happens in one composition root that builds repositories and passes them to services. Tests replace repositories with fakes for unit tests and use the real database for integration tests. There is no service locator hidden in domain code.

Domain modules do not import each other's SQLAlchemy models. When assessments need a published challenge, they call `ChallengeService.get_published_version`.

## 2. Request lifecycle

```mermaid
sequenceDiagram
  participant Client
  participant Router
  participant Session as Session dependency
  participant Authz
  participant Service
  participant DB
  Client->>Router: HTTPS
  Router->>Session: resolve cookie
  Session->>DB: set tenant GUC and open transaction
  Router->>Authz: require permission
  Authz->>Service: call
  Service->>DB: read and write
  Service->>DB: audit and outbox in the same transaction
  DB-->>Client: commit then JSON or problem
```

The session dependency is the only code that reads the cookie. Authorization receives a `Principal` with user id, organization id, candidate id if scoped, and the permission set. It does not re-parse cookies.

A route declares its permission:

```python
@router.post("/challenges/{challenge_id}/versions/{version_id}:publish")
def publish(..., principal: Principal = Depends(require("challenges.publish"))):
    ...
```

`require` checks the permission and, for candidate-scoped sessions, checks resource ownership inside the service as well. The dependency is necessary and not always sufficient. Ownership rules that need the row live in the service so they can see the data.

Cross-tenant and cross-candidate misses return **404**, not 403, when the principal should not learn that the id exists. A principal who can see the resource type but lacks the action receives **403**. Example: an Auditor can know an audit event exists; an Auditor requesting a submission receives 404 if candidate scoping would hide it, and 403 if we decide auditors can see submission ids in the audit metadata. Proposed rule: submission fetches by auditors are 404.

## 3. Transactions

A service method is one transaction by default. The repository does not commit. The session dependency commits on success and rolls back on exception.

Outbox inserts and audit inserts use the same session. A helper `after_commit` is not used for anything that must not be lost. Mail and evaluation are outbox events.

Idempotency: for the POSTs listed in `API_DESIGN.md`, the API hashes the canonical request, looks up `idempotency_keys`, and returns the stored response if the key and hash match. A key reused with a different hash returns 422 `urn:skillforge:problem:idempotency-key-reuse`. Keys expire after 24 hours.

## 4. Configuration

`pydantic-settings` reads the environment. Required secrets have no default. The process refuses to boot in `SKILLFORGE_ENV=production` if `SESSION_SECRET` is empty or if `OIDC_CLIENT_SECRET` is empty.

Local compose may use a documented development secret **only** when `SKILLFORGE_ENV=local`, and the sample file still leaves it blank so nobody copies a shared secret from git. The README for Phase 1 will tell the developer to generate one.

## 5. Errors

Unhandled exceptions become a problem document with status 500 and a correlation id. The exception message is logged server-side and is not the HTTP `detail` if it might contain SQL or a path. Domain errors are typed:

| Error | HTTP |
| --- | --- |
| `NotFound` | 404 |
| `PermissionDenied` | 403 |
| `Conflict` | 409, including a stale draft `draftVersion` or organization `version` |
| `ValidationFailed` | 422 |
| `IdempotencyKeyReuse` | 422 `urn:skillforge:problem:idempotency-key-reuse` |
| `DeadlinePassed` | 409 |

422 payloads include `errors: [{ "pointer": "/weight", "detail": "must be > 0" }]`.

## 6. Worker

Celery 5.7 with the Redis transport against Valkey. Queues:

| Queue | Work |
| --- | --- |
| `default` | Mail, exports |
| `evaluation` | Strategy execution |
| `workspaces` | Phase 2 provisioning and reconcile |

Tasks are thin. They load an id, open a transaction, set the tenant GUC from the payload's organization id, and call a service. Business rules do not live in the task function.

Task payloads contain ids, never a submission body and never a token. The worker loads the body from the database.

A beat schedule runs:

- Attempt expiry, every 15 seconds. The task lists due `in_progress` attempts and expires each one once.
- Outbox dispatch, every 2 seconds, in addition to a `NOTIFY` wakeup if we add it. Polling is acceptable at Phase 1 volume. Invitation mail and evaluation scoring both leave unpublished outbox rows until the worker succeeds.
- Retention, hourly.
- Workspace reconcile, Phase 2, every minute, plus the five-minute orphan scan.

Beat runs as a single replica. A lock row or Redlock-style lock is unnecessary if the deployment runs one beat. The deployment strategy says one beat replica and documents it.

## 7. Object storage adapter

One protocol:

```python
class ObjectStore(Protocol):
    def put(self, bucket: str, key: str, body: BinaryIO, media_type: str) -> str: ...
    def get(self, bucket: str, key: str) -> BinaryIO: ...
    def delete(self, bucket: str, key: str) -> None: ...
```

The MinIO adapter and a future AWS or compatible adapter implement it. Keys are generated by the service, not accepted from the client, except as an opaque asset id that is then mapped through the database. The client never supplies a raw object key.

## 8. Observability hooks

Each request log line includes `correlation_id`, `organization_id`, `user_id`, `route`, `status`, and `duration_ms`. The logging filter drops keys named `token`, `authorization`, `cookie`, `secret`, and `correctOptionIds`.

OpenTelemetry spans wrap the request, the SQLAlchemy session, and the Celery task. The trace id is the correlation id when the incoming header is a valid trace id; otherwise the API generates a new one and returns it as `X-Correlation-Id`.

## 9. Testing layout

| Kind | Where | Database |
| --- | --- | --- |
| Domain unit | `modules/*/tests/test_*.py` | No |
| Service unit with fake repos | same | No |
| Repository and RLS | `tests/integration` | PostgreSQL, app role |
| API | `tests/api` | PostgreSQL |
| Migration | `tests/migration` | Empty database upgraded to head |

HTTP tests use the real permission dependencies. A fixture that disables authorization is not allowed in the API test package. Unit tests of a pure function do not need it.

## 10. Packaging

`uv` manages the project. The API image is a multi-stage build from a pinned Python 3.13 slim base, copied lockfile, non-root user, and a `tini` or the image's init. The image tag is the git SHA. The Dockerfile does not use `latest`.

The worker command is `celery -A skillforge.worker worker`. The API command is `uvicorn skillforge.main:app`.

Phase 2 sandbox libraries, if they pull in a container runtime SDK, go into an extra dependency group `sandbox` and a second image target `worker-exec`. The API image does not install that extra.
