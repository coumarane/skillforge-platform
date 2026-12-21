# API design

| | |
| --- | --- |
| Status | Phase 0 contract. OpenAPI will be generated from code in Phase 1 and must match this document. |
| Version | 0.1.0 |
| Date | 2026-12-17 |
| Base path | `/api/v1` |

## 1. Conventions

| Topic | Rule |
| --- | --- |
| Protocol | HTTPS JSON except local compose |
| CORS | Explicit origins from `SKILLFORGE_CORS_ORIGINS`. `*` is refused with credentials. Allowed methods are `GET`, `POST`, `PUT`, `PATCH`, `DELETE`. Allowed headers are `content-type`, `x-csrf-token`, `idempotency-key`, `x-correlation-id`. |
| API docs | `/docs`, `/redoc` and `/openapi.json` are served only when `SKILLFORGE_ENV=local`. |
| Resource names | Plural nouns, kebab-case path segments if a name is ever multi-word. Current resources are single words. |
| Identifiers | UUID in the path |
| Timestamps | ISO-8601 UTC |
| Auth | Session cookie for browser traffic. Bearer is not offered in Phase 1. |
| Tenant | Taken from the session's active organization. Clients do not send `X-Organization-Id` as authority. A mismatch header, if sent, is ignored. |
| Correlation | `X-Correlation-Id` echoed on every response. Generated if absent or malformed. |
| Idempotency | `Idempotency-Key` header on the POSTs listed below. UUID, unique per logical action, reused on retry. |
| CSRF | State-changing requests send `X-CSRF-Token`, matched to a non-HTTP-only cookie issued with the session. Safe methods do not require it. |
| Success codes | 200 read or replace, 201 create, 204 delete or action with no body |
| Errors | `application/problem+json` |

Custom methods that are not CRUD use a colon suffix, for example `POST /challenge-versions/{id}:publish`. This keeps verbs out of the resource namespace and makes the action auditable.

### Request validation and code layout

Approved by the owner on 2026-12-19 (S1). It applies to every route that is added or rebuilt. Existing body-taking routes now declare Pydantic request models and return this 422 problem body. Response models stay with the later rebuild of each route so current response shapes do not change.

| Topic | Rule |
| --- | --- |
| Request bodies | Each body-taking route declares a Pydantic v2 model. Models use `ConfigDict(extra="forbid", str_strip_whitespace=True)`, camelCase JSON aliases (`alias_generator=to_camel`, `populate_by_name=True`) and explicit bounds (`max_length`, `ge`/`le`, enums as `Literal` or `Enum`). No handler takes `dict` or reads `request.json()` itself. |
| Query and path | Typed parameters: `UUID` for ids, `Literal` for enumerated filters, bounded `int` for `limit`. |
| Responses | Each route declares `response_model`. The response model is the allowlist of fields: a field not in the model is never serialized. Candidate and staff projections are separate models, never one model with optional confidential fields. |
| Validation errors | 422 `urn:skillforge:problem:validation`. `errors[]` holds `{ "field": "/options/0/markdown", "code": "string_too_long", "message": "…" }`, with `field` as a JSON Pointer into the request. The input value is never echoed, so a token or answer key cannot reach a log or a response. A malformed path id is also 422. |
| Domain errors | Raised as `SkillForgeError` subclasses from `errors.py`; handlers do not build problem bodies. New problem types are added to `errors.py` and to this document in the same change. |
| Access | Every route uses exactly one of `requires`, `signed_in`, `public` from `authorization.py` (`SECURITY_ARCHITECTURE.md` §4). The route inventory test and the role matrix fail CI when a new route is omitted. |
| Code layout | New domain code lives in a package per module named in `AGENTS.md`: `skillforge/<module>/api.py` (an `APIRouter`, declarations, request/response models in `schemas.py`), `service.py` (domain logic, no FastAPI or HTTP types), and SQL in the service or a `repository.py`. `main.py` only includes routers. No new code goes into `services.py`; code moves out of it when an issue rebuilds that area, not in a separate big-bang refactor. |
| Transactions | One database transaction per request, opened by `get_session`. Services do not commit. Side effects that must survive a crash (mail, scoring) go through the outbox (ADR 0006). |

### Problem document

```json
{
  "type": "urn:skillforge:problem:deadline-passed",
  "title": "Deadline passed",
  "status": 409,
  "detail": "The server deadline for this attempt has passed.",
  "instance": "/api/v1/attempts/018f.../submit",
  "correlationId": "018f...",
  "errors": []
}
```

`type` is a URN until the product has a documentation host. The catalog of types is closed and documented in OpenAPI. Unknown server failures use `urn:skillforge:problem:internal`.

503 with `urn:skillforge:problem:erasure-reconciliation-pending` and `Retry-After: 30` is returned by every route except `/health` while the database lacks an erasure the erasure ledger records, or either cannot be read, which happens after a restore from an older backup until `skillforge erasures reconcile` has run ([ADR 0015](../adr/0015-erasure-ledger-outside-the-restore-boundary.md)).

401 with `urn:skillforge:problem:unauthenticated` is used when the session cookie is missing, expired or revoked. 403 with `urn:skillforge:problem:organization-required` is used when a staff session belongs to two or more organizations and none is active yet; the client shows the organization picker. Sign-in makes the organization active by itself when the user has exactly one staff membership. 404 is used when the principal must not learn that an id exists outside their scope. 403 is used when the resource is in scope and the action is forbidden.

Every route declares the permission it needs (see `docs/security/SECURITY_ARCHITECTURE.md` section 4). The declared permission is checked before the handler reads anything, so a session without it gets 403 `urn:skillforge:problem:forbidden` whatever the id. That answer depends only on the session, not on the resource, so it does not reveal whether an id exists. A session with the permission then gets 404 for an id outside its scope. A route may accept any one of several permissions: `GET /attempts/{id}` accepts `attempts.take`, `assessments.monitor` or `assessments.score`.

### Pagination, filter, sort

List endpoints use cursor pagination.

```json
{
  "data": [],
  "page": { "nextCursor": null, "limit": 50 }
}
```

`limit` default 50, maximum 100. `cursor` is opaque. Sort is `sort=createdAt` or `sort=-createdAt`. Each resource publishes an allowlist. Unknown sort fields return 422.

Filters are explicit query parameters: `status`, `type`, `difficulty`, `q` for a simple name search. There is no generic filter language in v1.

### Idempotent POSTs

`POST /attempts`, `POST /attempts/{id}:submit`, `POST /invitations`, `POST /invitations:batch`, `POST /reports`, `POST /workspaces`.

When `Idempotency-Key` is present, the server stores `(organization, principal, key, request hash, status, response)` in `idempotency_keys` under RLS. The same key and the same request return the first status and body. The same key with a different request returns 422 `urn:skillforge:problem:idempotency-key-reuse`. A missing key is accepted and behaves as a non-idempotent POST. Keys expire after 24 hours.

## 2. Authentication endpoints

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| GET | `/auth/login` | public | Query `returnTo` (same-origin path; anything else becomes `/`) and optional `reauthenticate=true`. 302 to the OIDC provider with S256 PKCE, `state` and `nonce`; with `reauthenticate`, also `prompt=login` and `max_age=0`, so the provider asks for credentials even when its own session is live. 404 when OIDC is not configured. |
| GET | `/auth/callback` | public | Validates the single-use `state`, exchanges the code, verifies the ID token, sets the session and CSRF cookies, revokes the session the browser presented before, 302 to `returnTo`. On failure, 302 to `/sign-in?login_error=<code>` and no cookie. A platform administrator without a membership whose provider sign-in is older than `PLATFORM_SESSION_MAX_MINUTES` is sent to `/auth/login?reauthenticate=true` instead. |
| POST | `/auth/logout` | session | Revokes the server session and clears cookies. Returns `{ "status", "userId", "logoutUrl" }`; `logoutUrl` is the provider's end-session URL or `null`. |
| GET | `/me` | session | User id, `email`, `displayName`, `organizationId`, `activeOrganization`, `memberships`, `candidateId`, permissions. `memberships` lists active staff memberships in active organizations as `{ organizationId, slug, name, roles }`; it is empty for a candidate session. `activeOrganization` is one of them, or `null` until the user chooses. `platformAccess` is `null` unless the session holds platform permissions; then it is `{ expiresAt, idleTimeoutMinutes, recentAuthenticationUntil }`. |
| POST | `/auth/dev-login` | local only | Off unless `SKILLFORGE_ENV=local` and `SKILLFORGE_DEV_LOGIN=true`; 404 otherwise. Used by API tests, never by the web app. |
| POST | `/me/organization` | session, CSRF | Body `{ "organizationId" }`. Sets the session's active organization and returns `{ "activeOrganization" }`. Anything other than an active staff membership in an active organization returns 404, as does any candidate session. The first choice after sign-in is audited as `auth.login`, later ones as `auth.organization_switched`, in the chosen organization. |
| POST | `/invitations:redeem` | public, rate limited | Body `{ "token" }`. Sets a candidate session. |

`login_error` codes are fixed strings, never provider text: `cancelled`, `expired`, `invalid_token`, `token_exchange_failed`, `no_account`, `no_membership`, `invitation_invalid`, `invitation_email_mismatch`, `provider_unavailable`, `provider_error`, `provider_misconfigured`, `mfa_required`, `reauthentication_failed` (a re-authentication returned an `auth_time` older than the request, that is, the provider reused an earlier sign-in). Sign-in never creates an account: an identity with no matching `users(issuer, subject)` row gets `no_account`. A staff invitation is the exception: `POST /auth/login:invitation` starts sign-in that may create the user after a verified email match. Provider tokens are not stored and never reach the browser.

`GET /health` and `GET /ready` are on the API origin and are not under business authorization. `/ready` checks PostgreSQL. Neither returns dependency hostnames beyond a status.

## 3. Resources

### Organizations and people

| Method | Path | Permission |
| --- | --- | --- |
| POST | `/organizations` | `platform.organizations.manage` |
| GET | `/organizations` | `platform.organizations.manage` |
| GET | `/organizations/{id}` | member of that org, or platform manage |
| PATCH | `/organizations/{id}` | `org.settings.manage`; also `org.retention.manage` when `retentionDays` or `retentionAutoDelete` is present |
| POST | `/organizations/{id}:suspend` | `platform.organizations.manage`. Sets `status` to `suspended`, revokes every session in that organization, and writes `organization.suspended`. Later staff sign-in and candidate redeem for that organization fail. |
| GET | `/members` | `org.members.manage`; other staff get the reduced DTO (name and roles, no email) |
| GET | `/members/{id}` | `org.members.manage` |
| PUT | `/members/{id}/roles` | `org.members.manage` |
| POST | `/members/{id}:suspend` | `org.members.manage` |
| POST | `/members/{id}:reactivate` | `org.members.manage` |
| DELETE | `/members/{id}` | `org.members.manage` (status `removed`; the row stays for audit) |
| GET, POST | `/member-invitations` | `org.members.manage` |
| POST | `/member-invitations/{id}:revoke` | `org.members.manage` |
| POST | `/auth/login:invitation` | public, rate limited; body `{ "token" }`; 200 `{ "authorizationUrl" }`; unknown, expired, used or revoked tokens return 404 `invitation-invalid` |

`GET /organizations/{id}` returns `{ id, slug, name, status, region, retentionDays, retentionAutoDelete, invitationTtlHours, branding, quotas, privacyNoticeUrl, lawfulBasisNote, version }`. Empty privacy values are allowed. A new organization has `retentionDays = null`, `retentionAutoDelete = false` and `region = local`. A staff session reads only its active organization; any other id is 404. A platform administrator with `platform.organizations.manage` may read any organization. A candidate session gets 404. `lawfulBasisNote` is shown to staff and is not legal advice. The product does not choose a lawful basis.

`PATCH /organizations/{id}` requires the current `version`. The body may set `retentionDays` (null or 1–3650), `retentionAutoDelete` (boolean), `region` (a recorded label), `invitationTtlHours` (null or 1–720), `quotas` (`members`, `activeAttempts`, `workspaceSlots`), `branding` (`logoAssetId`, `accentColor` as `#RRGGBB` or empty, `candidateFacingName`), `privacyNoticeUrl` (empty, or an `http` or `https` URL) and `lawfulBasisNote` (staff-only text, no HTML). Branding cannot store HTML and is size-bounded. A stale `version` returns 409. Cross-tenant ids return 404. Changing retention does not rewrite existing `retention_delete_at` values. Turning `retentionAutoDelete` on needs `retentionDays` in the same request, otherwise 422; a period stored earlier does not count. While it is on, `retentionDays` cannot be cleared. Any change to either field is audited as `organization.retention_changed` with the new and previous values (Owner decision 2026-12-20).

Staff members join by invitation only. The contract, including how the invitation is bound to an OIDC identity, is [specs/001-staff-members-and-invitations](../../specs/001-staff-members-and-invitations/spec.md). The Members screen calls these routes. `POST /member-invitations` returns `acceptUrl` once; the browser shows that link and does not store the token. `/staff/invite` posts the token to `/auth/login:invitation`.

| Method | Path | Permission |
| --- | --- | --- |
| GET, POST | `/teams` | `org.teams.manage` |
| GET | `/teams/{id}` | `org.teams.manage` |
| POST | `/teams/{id}/members` | `org.teams.manage` |

`POST /teams` body: `{ "name" }`. Duplicate names in the same organization return 409. `POST /teams/{id}/members` body: `{ "membershipId" }`. The membership must be active in the caller's organization; a membership from another organization is 404. `GET /teams/{id}` returns the team and its members.

Staff list DTOs do not include candidate emails. Candidate endpoints are separate.

### Candidates

| Method | Path | Permission |
| --- | --- | --- |
| GET, POST | `/candidates` | `candidates.read`, `candidates.write` |
| GET, PATCH | `/candidates/{id}` | `candidates.read`, `candidates.write` |
| POST | `/candidates/{id}:withdraw` | `candidates.write` |
| POST | `/candidates/{id}:archive` | `candidates.write` |
| POST | `/candidates/{id}:export` | `candidates.export` and the row is self or the actor has org-level export |
| POST | `/candidates/{id}:delete` | `candidates.delete` |
| POST | `/candidates/{id}:hold` | `candidates.delete` |
| POST | `/candidates/{id}:release-hold` | `candidates.delete` |
| GET, POST | `/positions` | `candidates.read`, `candidates.write` |

`POST /candidates/{id}:delete` requires `candidates.delete`. A legal hold returns 409. The request sets `deletion_pending` and returns 202 `{ jobId, candidateId, status: "deletion_pending" }`. The request is audited as `candidate.deletion_requested` with the actor and no name or email. The worker then, in one transaction: replaces email and display name with NULL; clears drafts and submission payloads; clears manual review comments, follow-up notes and published report comments; erases the recipient from invitation and report mail sent for this candidate (unsent mail is cancelled); removes stored idempotent responses that name the candidate, the assignment, or an address the candidate held; revokes the candidate's sessions and unused invitations; sets status `deleted`; and writes `erasure_events`. Scores remain, attached to the anonymous candidate. Every row is found through the candidate's id and the organization, never by an email address alone, so another candidate with the same address, in this organization or another, keeps its data, and mail sent before an address change is still erased (issue #247). Concurrent runs for one candidate serialize on the candidate row; the second finds it deleted. A legal hold placed after the request wins: the job closes, the earlier status is restored and `candidate.deletion_skipped` is audited. A job whose candidate is no longer `deletion_pending` closes without erasing anything and is audited as `candidate.deletion_skipped` with reason `stale`; a job naming a candidate outside its organization is dead-lettered. A failing job retries with exponential backoff and equal jitter from 30 seconds to one hour and is dead-lettered after 8 attempts; each failure is logged as a structured warning with the exception class only. While the candidate is `deletion_pending` and the earlier job was dead-lettered, a new delete request queues a fresh job, audited with `source: retry`. An invitation for a candidate pending deletion or deleted cannot be redeemed. A second delete of an already deleted candidate returns 200 `{ candidateId, status: "deleted" }` and does not write another audit row. Cross-tenant ids return 404.

`POST /candidates/{id}:hold` and `POST /candidates/{id}:release-hold` set or clear `legalHold` and return `{ candidateId, legalHold }`. Both routes require `candidates.delete`. A held candidate cannot be deleted. Cross-tenant ids return 404. Recruiter, interviewer and candidate sessions cannot change a hold. The Candidates screen shows whether a candidate is on hold and, when the session holds `candidates.delete`, offers hold and release controls.

`GET /candidates` accepts `email` for an exact lowercase match. Deleted candidates are omitted. `GET /candidates` and `GET /positions` require `candidates.read`. `POST /candidates`, `PATCH /candidates/{id}` and `POST /positions` require `candidates.write`. Create stores email in lowercase. A duplicate live email in the same organization is 409. Cross-tenant candidate ids return 404. Candidate sessions do not receive `candidates.read`. The positions screen lists `GET /positions` and, when the session holds `candidates.write`, creates a position through `POST /positions`.

The retention sweep considers only organizations with `retentionAutoDelete = true` and a period (Owner decision 2026-12-20: there is no approved default period, and no organization is swept until an administrator activates it). It runs every minute. It queues deletion, audited with `source: retention`, when `retention_delete_at` is in the past, or when that column is null, the candidate has at least one assignment, no event window is open, and the last `window_end` plus the organization `retention_days` has passed. A candidate never assigned to an event is not swept; staff delete it explicitly. Legal hold skips the candidate. The 30-day operational completion target is unchanged. This is not a legal retention opinion.

The Candidates screen lists `GET /candidates`. A session with `candidates.write` can create a profile through `POST /candidates`, update display name and job position through `PATCH /candidates/{id}`, and withdraw or archive a candidate. Export appears only when the session holds `candidates.export`. Hold and release appear only when the session holds `candidates.delete`. The screen does not offer deletion. `POST /candidates/{id}:export` requires `candidates.export`. A candidate session may export only its own id. The examination shell offers that export when `GET /me` returns a `candidateId`. The JSON contains that candidate's profile, assignments, final submitted answers, and published scores. It omits other candidates, draft reports, hidden tests and answer keys. The action is audited with the candidate id and without email. Cross-tenant ids return 404.

Status transitions: `invited → active | withdrawn`, `active → withdrawn | archived`, `withdrawn → archived`. `POST /candidates/{id}:withdraw` and `POST /candidates/{id}:archive` require `candidates.write`. An illegal transition is 409. A withdrawn or archived candidate cannot start a new attempt.

### Challenges

| Method | Path | Permission |
| --- | --- | --- |
| GET, POST | `/challenges` | `challenges.read`, `challenges.write` |
| GET, POST | `/challenge-categories` | `challenges.read`, `challenges.write` |
| GET | `/challenges/{id}` | `challenges.read` |
| POST | `/challenges/{id}/versions` | `challenges.write` |
| GET | `/challenge-versions/{id}` | `challenges.read` for public projection; authors receive confidential fields |
| PATCH | `/challenge-versions/{id}` | `challenges.write`, draft or in review only, requires `version` |
| PUT | `/challenge-versions/{id}/prerequisites` | `challenges.write`, draft or in review only |
| POST | `/challenge-versions/{id}:submit-review` | `challenges.write` |
| POST | `/challenge-versions/{id}:publish` | `challenges.publish` |
| POST | `/challenge-versions/{id}:archive` | `challenges.publish` |
| POST | `/challenges/{id}:duplicate` | `challenges.write` |
| GET | `/challenge-versions/{id}:preview` | `challenges.write` |
| POST | `/challenge-versions/{id}/assets` | `challenges.write`. Multipart `kind` and `file`. The API chooses the bucket and object key. |
| GET | `/assets/{id}` | `challenges.read` or `attempts.take`. Public assets stream to authorized callers. Confidential assets require `challenges.solutions.read`. Candidate sessions receive 404 for confidential ids and for a public asset that is not on one of their attempts. Responses never include `objectKey` or `bucket`. |

The candidate attempt DTO does not use these challenge routes. It uses the attempt projection, which cannot be switched into confidential mode by a query parameter.

`POST /challenge-versions/{id}/assets` stores a public object in `skillforge-assets` and a confidential object in `skillforge-confidential`. Size above 20 MiB is 413 `urn:skillforge:problem:payload-too-large`. An unknown kind or media type is 422. `GET /assets/{id}` streams the bytes after authorization. Integration tests start a disposable MinIO-compatible server because official `minio/minio` images are no longer anonymously pullable.

`POST /challenge-versions/{id}:submit-review` moves a draft to `in_review`. `POST /challenge-versions/{id}:publish` accepts a draft or in-review version. `POST /challenge-versions/{id}:archive` archives a published version without changing instructions, options or criteria. `POST /challenges/{id}/versions` copies the latest published or archived version into a new draft. A published instruction body cannot be updated. The challenge editor offers submit for review on a draft, archive on a published version, and both a new draft version and duplicate when a published or archived version exists.

`POST /challenges/{id}:duplicate` copies the latest published or archived version into a new challenge draft in the same organization. Confidential assets are copied and stay confidential. The published source is unchanged. Cross-tenant ids return 404.

`POST /challenges` looks up `type` in the challenge type registry. An unknown key, including a workspace type that is not registered in Phase 1, returns 422 `urn:skillforge:problem:validation` with `errors[]` naming `/type`. The public projection is an allowlist built by the type, never a denylist of known secret keys. A draft stores options, the confidential correct option, difficulty, duration, skills, tags, category and maximum score. Difficulty is one of `beginner`, `intermediate`, `advanced`, `expert`. Instructions and option Markdown reject raw HTML and null bytes. The examination shell and the author preview render the stored Markdown as sanitized HTML. `GET /challenge-versions/{id}` returns the public projection to `challenges.read`, including public assets. Authors and callers with `challenges.solutions.read` also receive `configuration` with the answer key and confidential assets. Asset rows omit `objectKey` and `bucket`. The candidate attempt DTO never includes `correctOptionIds`. Each attempt item lists public assets and omits confidential assets.

`POST /challenges` for `free_text` and `scenario` may include named `criteria` with `key`, `name`, `weight`, `maxScore` and confidential `notes`, plus `authorNotes`. Weights persist on `evaluation_criteria`. Candidate attempt JSON omits criteria notes and author notes. The create form and the draft editor let an author with `challenges.write` set those named criteria and notes. A recruiter without `challenges.solutions.read` does not receive criterion notes or author notes.

`POST /challenges` and `PATCH /challenge-versions/{id}` accept `scoring` as `all_or_nothing` or `proportional` for `multiple_choice`. The default remains `all_or_nothing`. `penalizeExtra` applies only when scoring is `proportional`. The create form and the draft editor let an author choose the mode and whether extra selections are penalized. Authors receive those fields in `configuration`. The candidate attempt DTO and the preview omit `correctOptionIds`. A published version rejects a scoring patch with 409. Cross-tenant ids return 404. Evaluation still computes the official score on the server.

`GET /challenges` lists the latest version of each challenge in the active organization. `GET /challenges/{id}` returns the challenge slug and its versions. Neither response includes `correctOptionIds`. Cross-tenant ids return 404.

`PATCH /challenge-versions/{id}` requires `challenges.write` and the current `version`. It updates a draft or in-review version, including options, the confidential answer key, multiple-choice scoring, named rubric criteria, confidential notes, difficulty, estimated duration, skills and tags. Category is set on `POST /challenges` and is not changed by this patch. A stale `version` is 409. A published or archived version is 409. Cross-tenant ids return 404. The create form sends difficulty, duration, skills, tags and category. The editor saves those version fields on a draft or in-review version, lists `GET /challenge-categories`, and creates a category through `POST /challenge-categories`.

`GET /challenge-versions/{id}:preview` requires `challenges.write`. It returns the candidate projection: title, instructions, public configuration and public assets. It omits answer keys and confidential assets. Preview creates no attempt and writes no report. Cross-tenant ids return 404. The challenge editor uploads a public or confidential asset through `POST /challenge-versions/{id}/assets` and lists those assets. The candidate preview lists only the public assets.

`PUT /challenge-versions/{id}/prerequisites` replaces the prerequisite published version ids on a draft or in-review version. `GET /challenge-versions/{id}` returns those ids to callers with `challenges.read`. A published version rejects the replacement with 409. Cross-tenant ids return 404. The challenge editor saves that set on a draft or in-review version and shows it read-only after publish.

### Assessments

| Method | Path | Permission |
| --- | --- | --- |
| GET, POST | `/assessments` | `assessments.read`, `assessments.write` |
| GET, PATCH | `/assessments/{id}` | same, PATCH requires `version` |
| GET | `/assessments/{id}/completion` | `assessments.monitor` |
| POST | `/assessments/{id}/items` | `assessments.write` |
| GET, POST | `/events` | `assessments.read`, `assessments.schedule` |
| GET | `/events/{id}` | `assessments.read` |
| POST | `/events/{id}:cancel` | `assessments.schedule`. Body `{ "cancelInProgress": false }`. In-progress attempts stay open unless `cancelInProgress` is true. Submitted attempts stay readable. |
| POST | `/events/{id}:reschedule` | `assessments.schedule`. Body `{ "windowStart", "windowEnd" }`. |
| POST | `/events/{id}:open` | `assessments.schedule`. A draft or scheduled event becomes `open`. An already open event stays open. |
| POST | `/events/{id}:close` | `assessments.schedule`. An open event becomes `closed`. Closing writes `retention_delete_at` and does not delete candidate data. |
| GET | `/events/{id}/assignments` | `assessments.monitor` |
| POST | `/invitations` | `assessments.invite` |
| POST | `/invitations:batch` | `assessments.invite` |
| PATCH | `/assignments/{id}` | `assessments.invite` |

`POST /assessments` creates a draft template with title, duration, optional pass threshold, and `randomizeOrder`. An unset threshold stores scores later without a pass flag. `PATCH /assessments/{id}` requires `assessments.write`, the current `version`, and draft status. It can change title, duration, pass threshold, `randomizeOrder`, tools policy and documentation policy. A stale `version` or a published template returns 409. Cross-tenant ids return 404. The template editor shows those stored fields and, while the template is draft and the session holds `assessments.write`, saves them through this PATCH. `POST /assessments/{id}/items` accepts only a published challenge version, a weight greater than 0, and an optional `mandatory` flag that defaults to true. `GET /assessments/{id}` returns each item's stored `mandatory` value. The template editor can add an item as mandatory or optional and shows that flag on the item list. Adding an item to a published template returns 409. A session without `assessments.write` receives 403. Cross-tenant ids return 404. `GET /assessments/{id}` and item assembly include `warnings` when a selected version lists a prerequisite that is not also on the template. Phase 1 records the warning and still accepts the item.

`GET /assessments/{id}/completion` returns submitted, expired and cancelled attempt counts for that template. Submitted includes `submitted`, `evaluating` and `evaluated`. The same response includes in-progress count, average submitted duration, and a score distribution of official totals. It does not list candidates or produce a shortlist. A candidate session receives 403. Cross-tenant ids return 404.

`POST /events` accepts either `assessmentId` for a template with at least one item, or the prototype `challengeVersionId` plus `title`. `mode` is `asynchronous` or `live` and defaults to `asynchronous`. Live records the mode and does not enable observation. The template schedule form lets a session with `assessments.schedule` choose the mode. A session without `assessments.schedule` receives 403. Cross-tenant template ids return 404. `windowEnd` must be after `windowStart`. A candidate start before `windowStart` or after `windowEnd` returns 409. `GET /events` lists events in the active organization. `GET /events/{id}` returns the stored mode and window. `GET /events/{id}/assignments` requires `assessments.monitor` and returns each assignment's id, candidate display name, status, accommodation seconds, and attempt id and state when an attempt exists. The list omits candidate email, drafts and answer keys. A candidate session receives 403. Cross-tenant ids return 404.

Cancel is audited. A cancelled event rejects new starts and invitations. Cancel does not delete submitted attempts. If any attempt is in progress, cancel returns 409 unless `cancelInProgress` is true. Reschedule updates the window and does not rewrite an in-progress deadline. Close is audited. A closed event rejects new starts, invitations and reschedule. Closing writes `retention_delete_at` to now plus the organization `retention_days` when the candidate has no other open assignment. A candidate with another open assignment keeps a later existing date and does not start retention yet. Closing does not delete candidate data.

Invitation create body:

```json
{
  "eventId": "018f...",
  "candidate": { "email": "ada@example.com", "displayName": "Ada" },
  "accommodationSeconds": 0
}
```

Response 201 includes the assignment id and the invitation expiry. It does **not** include the raw token. The token is mailed. A local-only debug flag may return the token when `SKILLFORGE_ENV=local`. That flag is refused in production. The stored invitation value is a hash. The notification row keeps the organization name, assessment title, retention period and privacy notice URL, never the token or the staff purpose note. The outbox holds an encrypted token until the worker sends the message and then discards the ciphertext. Invitation mail includes the organization name, the assessment title, the retention period, the statement that the submission will be scored, and the privacy notice URL when one is stored. It does not include the lawful basis note, scores, or the raw token beyond the existing single-use link. Report-published mail uses a template that includes the organization name. Local delivery lands in Mailpit. A second `POST /invitations` for a candidate who already has an assignment on that event returns 409. The existing assignment is unchanged. Cross-tenant event ids return 404.

`POST /invitations:batch` accepts `{ "eventId", "rows": [{ "email", "displayName", "accommodationSeconds" }] }` with 1 to 100 rows. Each successful row creates its own assignment and invitation. A failed row, including a duplicate assignment on that event, does not roll back rows already committed. The response lists per-row `status` of `invited` or `failed`. Successful assignment ids are distinct. A candidate session cannot open another candidate's assignment.

### Attempts

| Method | Path | Permission |
| --- | --- | --- |
| POST | `/attempts` | `attempts.take`, body `{ "assignmentId" }` |
| GET | `/attempts/{id}` | owner candidate or `assessments.monitor` |
| PUT | `/attempts/{id}/items/{itemId}/draft` | owner, body includes `draftVersion`. A stale `draftVersion` returns 409. |
| POST | `/attempts/{id}:submit` | owner. The exam UI asks for confirmation before this call. A replay with the same `Idempotency-Key` returns the first body. Submit after `serverDeadlineAt` returns 409 `urn:skillforge:problem:deadline-passed` and moves an open attempt to `expired`. The response state is `submitted`. Official scores are not computed in this request. |
| GET | `/attempts/{id}/items/{itemId}/evaluations` | `assessments.score` or `assessments.monitor`. Each automated row has `score`, `maxScore`, `strategyKey`, `strategyVersion`, `state`, and evidence without the answer key. The same response lists the item criteria and every `manualReviews` row, with `reviewerUserId`, `createdAt`, and `official` on the latest row per criterion. A candidate session receives 403. A foreign attempt or item returns 404. |
| GET | `/attempts/{id}/submissions` | `assessments.score` in the active organization, or a platform administrator with an unexpired break-glass grant for the attempt's organization |
| POST | `/manual-reviews` | `assessments.score`. Body `{ "attemptId", "itemId", "criterionId", "score", "comments" }`. `criterionId` may be omitted only when the item has one manual criterion. The row stores the reviewer id and time. A later review keeps the earlier row. The official score is the latest submitted manual score. Scoring before submit returns 409. |

The worker expiry sweep runs every 15 seconds. A due attempt that was not submitted becomes `expired` exactly once. A submitted attempt stays readable and is not expired.

Each invitation creates one assignment for one candidate. A second invitation for a candidate already assigned on that event returns 409 and leaves the existing assignment unchanged. A candidate session that posts another candidate's `assignmentId`, or reads another candidate's attempt, receives 404. The two assignment ids on the same event stay distinct.

`PATCH /assignments/{id}` accepts `accommodationSeconds` from a caller with `assessments.invite`. The value is applied when the attempt starts. If the attempt is already in progress and the new deadline is later, `serverDeadlineAt` moves immediately to start plus duration plus the new accommodation. A shorter value on an open attempt returns 409. A client-supplied deadline on `POST /attempts` is rejected. Cross-tenant assignment ids return 404.

Attempt response, candidate view:

```json
{
  "id": "018f...",
  "state": "in_progress",
  "serverNow": "2026-12-17T18:00:00Z",
  "serverDeadlineAt": "2026-12-17T19:00:00Z",
  "policy": { "tools": "No external collaboration.", "documentation": "Language docs allowed." },
  "items": [
    {
      "id": "018f...",
      "position": 1,
      "title": "NULL in a primary key",
      "instructionsMarkdown": "...",
      "type": "single_choice",
      "publicConfig": { "options": [{ "id": "a", "markdown": "..." }] },
      "assets": [{ "id": "018f...", "kind": "starter", "visibility": "public", "mediaType": "text/plain", "byteSize": 12 }],
      "draft": { "optionId": "a" },
      "draftVersion": 3
    }
  ]
}
```

The attempt snapshot stores challenge version ids, weights, criteria, duration, tools and documentation policy, item order, and content hashes. If the template randomizes order, start shuffles once and stores that order. Reload returns the last acknowledged draft, the frozen policy text, and the same item order. `serverNow` and `serverDeadlineAt` come from the server. The deadline equals start plus duration plus accommodation. The examination shell at `/exam/[attemptId]` recomputes remaining time from those two server timestamps and resyncs on poll. A refresh reloads the last acknowledged draft. Each item lists public assets and downloads them through `GET /assets/{id}`. Confidential assets stay off that list. A candidate session can export its own data from the examination shell through `POST /candidates/{id}:export`. A candidate session can download a public asset only when it belongs to a challenge version on one of that candidate's attempts. Submit stays behind a confirmation dialog. After the deadline the shell does not offer submit. After submit the candidate can open `/exam/[attemptId]/report`, which shows the published snapshot or a pending message while `GET /attempts/{id}/report` still returns 404. Phase 1 shows the policy and does not block external websites. Staff monitor view adds candidate display name, item state, and scores when evaluations exist. It still omits answer keys unless the caller has `challenges.solutions.read`.

Submit requires the candidate confirmation in the exam UI. A second submit is idempotent and does not create another attempt or submission. Submit writes `submitted` and an unpublished `evaluation.requested` outbox row in the same transaction. The worker dispatcher scores through the strategy registry. If the worker is down after commit, the unpublished row remains and scoring runs when the worker returns. A second delivery does not add another evaluation row. Each evaluation row records strategy key, strategy version, attempt number, state, score, maximum, timestamps and evidence. `exact_match` awards the criterion maximum only when the chosen option matches. `multi_match` follows the criterion `scoring` value: `all_or_nothing` requires the exact set, and `proportional` awards partial credit. A candidate draft may include a `score` field; the server drops it and does not trust it. Staff with `assessments.score` or `assessments.monitor` read those criterion rows from `GET /attempts/{id}/items/{itemId}/evaluations`. The scoring screen lists each automated row with the criterion, score, maximum, strategy key, strategy version and evidence. Manual rubric rows keep the score form. Evidence never contains `correctOptionIds`. A candidate session receives 403 from the evaluations route. A strategy that exceeds `timeout_seconds` is stored as `timed_out`. The attempt then leaves `evaluating`. Evidence never contains `correctOptionIds`. A handler failure retries with exponential backoff and equal jitter (30 seconds doubling, capped at one hour); after 8 failures the outbox row is dead-lettered and the attempt stays `evaluating`. After scoring, the attempt total is the sum of item scores. Each item score is the weighted official criterion scores divided by the criterion weight sum, then multiplied by the template item weight. An unscored required manual criterion leaves `scoreTotal` null.

### Reports and audit

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/attempts/{id}/report` | `reports.read` and in scope |
| POST | `/attempts/{id}/report:publish` | `reports.publish` |
| GET | `/attempts/{id}/report.csv` | `reports.read` |
| GET | `/attempts/{id}/notes` | `assessments.score` or `assessments.monitor` |
| POST | `/attempts/{id}/notes` | `assessments.score` |
| GET | `/audit-events` | `org.audit.read` for the active organization, or `platform.audit.read` with `organizationId` |
| GET | `/platform/audit-events` | `platform.audit.read`; the platform chain (events with no organization) |
| POST | `/audit-events:verify` | `org.audit.read`; checks the organization's hash chain ([specs/003-audit-trail-integrity](../../specs/003-audit-trail-integrity/spec.md)) |

`GET /audit-events` returns the active organization's events newest first, with cursor pagination and filters `action`, `resourceType`, `actorUserId`, `from` and `to`. The Audit log screen uses those filters and does not offer a control that fetches submission bodies. A platform administrator with `platform.audit.read` passes `organizationId` and can still read a suspended organization's trail. `POST /audit-events:verify` returns `{ verified, checked, legacy, firstFailure }`. Version 1 rows report as `legacy` rather than failing.

When scoring is complete the worker or the last manual review writes a `draft` report. Staff with `reports.read` can read that draft. The Reports screens at `/orgs/[slug]/reports` list events, then assignments, then the submitted answer and a rubric form per manual criterion. Publish stays disabled until every required manual criterion has an official review. Publish copies the scores into `reports.snapshot` and sets `published`. A candidate `GET /attempts/{id}/report` returns 404 until that candidate's report is published. `GET /attempts/{id}/report.csv` uses the same authorization and only a published snapshot. Draft CSV returns 404. Columns are `attemptId`, `scoreTotal`, `scoreMax`, `itemId`, `itemScore`, `criterionKey`, `score`, `maxScore`, `skills` and `comments`. Those figures match the published snapshot. Skill keys are semicolon-separated. The CSV has no solution column. A `comments` cell is empty unless the publisher included that official review. Publish returns 409 with `urn:skillforge:problem:manual-score-missing` when a required manual criterion has no review. The report text states that a person decides employment outcomes. Criteria inherit the challenge version skills. The snapshot groups those criterion scores under `skillGroups`. Strengths list skills whose published ratio is at or above the assessment `passingThresholdPercent`, or 50 when that threshold is unset. Weaknesses list the remaining scored skills. Those listings are descriptive and are not a hiring rank. `POST /attempts/{id}/report:publish` accepts `{ "includedReviewIds" }`. Only those official reviews appear in `snapshot.comments` and in the candidate report. Unchosen comments stay on the staff scoring screen. The report does not include a composite rank.

`POST /attempts/{id}/notes` stores a follow-up note on a submitted attempt. The body is `{ "body" }`. Raw HTML is rejected. The note does not change `scoreTotal` and is not copied into `reports.snapshot` or the CSV. `GET /attempts/{id}/notes` returns `{ attemptId, data }` for a session with `assessments.score` or `assessments.monitor`. A recruiter with monitor can read notes and cannot add them. A candidate session receives 403. Cross-tenant attempt ids return 404. Adding a note is audited as `attempt.note_added` without the note body.

### Workspaces (Phase 2, specified now)

| Method | Path | Permission |
| --- | --- | --- |
| POST | `/attempts/{id}/workspace` | `attempts.take`, idempotent |
| GET | `/workspaces/{id}` | owner or `assessments.monitor` |
| POST | `/realtime/tickets` | owner or `workspaces.observe` |

While `execution_enabled` is false, workspace routes return 404.

### Break-glass

| Method | Path | Permission |
| --- | --- | --- |
| POST | `/break-glass` | platform administrator with a recent second factor, body `{ "organizationId", "reason", "durationMinutes" }`; `durationMinutes` defaults to `BREAK_GLASS_MAX_MINUTES` |
| GET | `/break-glass?active=true` | `platform.organizations.manage`; the 50 most recent grants, or only active ones |
| POST | `/break-glass/{id}:revoke` | `platform.organizations.manage`; any platform administrator can end any grant early. Idempotent: a revoked grant returns 200 unchanged. Unknown id 404. |

Maximum duration `BREAK_GLASS_MAX_MINUTES`, 30 minutes by default and never more than 60; a longer request is 422. The database enforces the 60-minute ceiling and allows only `revoked_at` to change, so a grant cannot be extended; a trigger lets `revoked_at` change only once, from null to a time, so a revoked grant cannot be reinstated. `break_glass.opened`, `break_glass.submission_read` and `break_glass.revoked` are written to the platform chain and to the affected organization's own chain, so its auditors see platform access to its data. The read gains `app.break_glass=on` for the grant's organization only. The grant and its `break_glass.opened` audit row commit in the `POST /break-glass` request, before any elevated read.

Platform permissions require a session whose sign-in proved a second factor: the ID token's `amr` claim must name one of `PLATFORM_ADMIN_MFA_AMR` (default `otp,hwk,swk,mfa`). Startup refuses an empty `PLATFORM_ADMIN_MFA_AMR` and any value naming a single-factor method (`pwd`, `kba`, `pin`). A platform administrator with no organization membership and no second factor is refused with `login_error=mfa_required`, audited as `auth.mfa_required`. One with a membership and no second factor gets an ordinary staff session without platform permissions. A platform administrator may sign in with no organization membership.

Platform session limits (issue #246) are enforced by the API on every request, not by the identity provider:

| Limit | Setting | Default | Effect |
| --- | --- | --- | --- |
| Maximum platform session | `PLATFORM_SESSION_MAX_MINUTES` | 60 | Platform permissions end this long after the provider's `auth_time`. Activity does not extend it. A provider session reused without a fresh sign-in keeps the old `auth_time`, so it does not restart the clock. |
| Idle timeout | `PLATFORM_SESSION_IDLE_MINUTES` | 15 | Platform permissions end after this much inactivity. |
| Recent second factor | `PLATFORM_RECENT_MFA_MINUTES` | 5 | `POST /organizations`, `POST /organizations/{id}:suspend` and `POST /break-glass` need a second-factor sign-in at most this old; otherwise 401 `urn:skillforge:problem:reauthentication-required`. Reads, and revoking a grant, do not. |
| Emergency access grant | `BREAK_GLASS_MAX_MINUTES` | 30 | Longest grant (1–60). |

When the maximum or the idle timeout passes, platform permissions end for good in that session and `auth.platform_access_ended` is written to the platform audit trail with `reason` `max_age` or `idle`. A session with no active organization is revoked (401). A platform administrator who is also staff keeps the staff session without platform permissions (403 on platform routes). Coming back needs `GET /auth/login?reauthenticate=true`; the callback refuses a re-authentication whose `auth_time` predates the request (`reauthentication_failed`) and revokes the session it replaces. Removing a user from `platform_administrators` takes effect on that user's next request. SkillForge keeps no provider access or refresh token, so the provider's token lifetimes do not extend a SkillForge session. `POST /organizations`, `GET /organizations` and `POST /organizations/{id}:suspend` require `platform.organizations.manage`. `GET /organizations` returns `{ data, page }`. `GET /platform/audit-events` requires `platform.audit.read`. `GET /attempts/{id}/submissions` is available to a scorer in the active organization. A platform administrator without an unexpired grant receives 403 and the denial is audited as `authz.break_glass_required`. An unknown attempt id is 404.

## 4. Realtime

Phase 1 does not require WebSockets. The exam UI polls `GET /attempts/{id}` every 15 seconds.

Phase 2 and Phase 4 channels:

| Channel | Purpose | Auth |
| --- | --- | --- |
| `terminal:{workspaceId}` | xterm.js bytes | Ticket, candidate owns workspace |
| `workspace:{workspaceId}` | State changes | Ticket, owner or monitor |
| `attempt:{attemptId}` | Progress for interviewers | Ticket, `assessments.monitor` |
| `observe:{attemptId}` | Live view | Ticket, `workspaces.observe`, and observation flag on |

Ticket request:

```json
{ "channel": "terminal:018f..." }
```

Ticket response: `{ "ticket": "...", "expiresAt": "..." }`. The upgrade URL is `wss://<host>/api/v1/realtime?ticket=...`. Tickets last 60 seconds, are single use, and are bound to user, organization, and channel. The gateway checks the binding again when the socket opens and drops the socket if the session was revoked. A revoked session does not keep a live terminal.

Scale-out: any gateway replica can validate a ticket because the ticket is a signed payload (user, org, channel, expiry) plus a `jti` stored in Valkey for single use. Pub/sub on the broker fans out workspace state. Connection state is not stored in PostgreSQL.

Reconnection: the client requests a new ticket and opens a new socket. Terminal scrollback for the exam is the shell's responsibility inside the workspace, not the browser's, so a reconnect attaches to the same shell session id stored on the workspace row.

Authorization is checked on ticket issuance and on upgrade. A valid ticket for channel A cannot be presented to channel B.

## 5. Rate limits

Approved defaults (S4), enforced at the API:

| Route | Limit |
| --- | --- |
| `/auth/login`, callback and `/auth/login:invitation` | 20 per minute per IP hash |
| `/invitations:redeem` | 10 per minute per IP hash and 10 per minute per invitation hash |
| draft PUT | 120 per minute per attempt |
| submit | 10 per minute per attempt |
| workspace execute / public tests | 30 per minute per workspace |

429 responses use `urn:skillforge:problem:rate-limited` and `Retry-After`.

## 6. Versioning

`/api/v1` is stable once Phase 1 ships. Additive fields are allowed. Removing or renaming a field, changing an error type's meaning, or tightening authorization in a way that breaks a supported client requires `/api/v2` or a deprecation window recorded in the changelog.

The OpenAPI document is served at `/api/v1/openapi.json` for authenticated staff in non-production, and published as a build artifact. Production does not need to expose the schema publicly.

## 7. Correlation with modules

Each route's service is the module of the same name in the backend architecture. Routers do not query another module's tables to "save a call".

## 8. Invitation sequence

The business sequence is in the system architecture. The HTTP shape is:

1. `POST /invitations` → 201, mail contains `https://<app>/exam/invite?token=`.
2. The exam app reads the token from the query string, immediately `POST /invitations:redeem`, then `history.replaceState` to remove the token from the URL.
3. `POST /attempts` with the assignment id.
4. Poll and draft as above.
5. `POST /attempts/{id}:submit`.

If redeem succeeds and attempt start fails because the window is not open, the candidate sees the window times and does not receive a second token. Their session remains valid until expiry so they can start when the window opens.
