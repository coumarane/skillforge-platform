# Database design

| | |
| --- | --- |
| Status | Phase 0 baseline. Tables here are the contract for the first Alembic revision. |
| Version | 0.1.0 |
| Date | 2026-12-17 |

Engine: PostgreSQL 17. Identifiers are UUID v7, generated in the application, stored as `uuid`. Timestamps are `timestamptz` in UTC. Money is out of scope; durations are integers in seconds. JSON documents are `jsonb` and are validated by Pydantic before insert.

The application role is `NOSUPERUSER NOBYPASSRLS NOCREATEDB`. Migrations create `skillforge_app` without a password. The operator, local environment, or test fixture then sets the password from configuration (`DATABASE_URL`) with `ALTER ROLE`. Migrations never contain that password. An installation that already applied revision `0001` keeps its current password until the operator runs `ALTER ROLE skillforge_app PASSWORD ...` and updates `DATABASE_URL`. Migrations run as a separate role that is not used by the API or the worker.

Production schema changes are Alembic revisions only. `metadata.create_all()` is forbidden in application startup and in migration tests.

## 1. Entity relationships

### Identity and organization

```mermaid
erDiagram
  USER ||--o{ MEMBERSHIP : has
  ORGANIZATION ||--o{ MEMBERSHIP : employs
  MEMBERSHIP ||--o{ MEMBERSHIP_ROLE : granted
  ROLE ||--o{ MEMBERSHIP_ROLE : is
  ROLE ||--o{ ROLE_PERMISSION : bundles
  PERMISSION ||--o{ ROLE_PERMISSION : named
  ORGANIZATION ||--o{ TEAM : contains
  TEAM ||--o{ TEAM_MEMBER : includes
  MEMBERSHIP ||--o{ TEAM_MEMBER : joins
  USER ||--o{ SESSION : opens
  ORGANIZATION ||--o{ AUDIT_EVENT : records
```

### Catalog and assessment

```mermaid
erDiagram
  ORGANIZATION ||--o{ CANDIDATE : owns
  ORGANIZATION ||--o{ JOB_POSITION : defines
  JOB_POSITION ||--o{ CANDIDATE : targets
  ORGANIZATION ||--o{ CHALLENGE : owns
  CHALLENGE ||--o{ CHALLENGE_VERSION : revisions
  CHALLENGE_VERSION ||--o{ CRITERION : scores
  CHALLENGE_VERSION ||--o{ ASSET : stores
  ORGANIZATION ||--o{ ASSESSMENT : templates
  ASSESSMENT ||--o{ ASSESSMENT_ITEM : includes
  CHALLENGE_VERSION ||--o{ ASSESSMENT_ITEM : pins
  ASSESSMENT ||--o{ EVENT : schedules
  EVENT ||--o{ ASSIGNMENT : grants
  CANDIDATE ||--o{ ASSIGNMENT : receives
  ASSIGNMENT ||--o| INVITATION : delivers
  ASSIGNMENT ||--o| ATTEMPT : starts
  ATTEMPT ||--o{ ATTEMPT_ITEM : contains
  ATTEMPT_ITEM ||--o{ SUBMISSION : answers
  ATTEMPT_ITEM ||--o{ EVALUATION : scored_by
  ATTEMPT_ITEM ||--o{ MANUAL_REVIEW : reviewed_by
  ATTEMPT ||--o| REPORT : publishes
  ATTEMPT ||--o| WORKSPACE : runs
```

`ATTEMPT` to `ASSIGNMENT` is one current attempt. A cancelled attempt can be replaced only by an explicit new assignment, not by a silent second start. The unique partial index is `assignment_id WHERE state IN ('created','in_progress','submitted','evaluating','evaluated')`.

## 2. Conventions

| Convention | Rule |
| --- | --- |
| Primary key | `id uuid` |
| Tenant | `organization_id uuid not null` on every tenant-owned table except pure junction rows that are reachable only through a tenant-owned parent. Junctions that are queried directly still carry `organization_id`. |
| Users | Global. A user has no `organization_id`. |
| Audit of platform actions | `organization_id` nullable |
| Optimistic lock | `version integer not null default 1` on mutable aggregates listed below |
| Created | `created_at timestamptz not null default now()` |
| Updated | `updated_at timestamptz not null default now()` on mutable rows |
| State | `text` with a `CHECK` constraint, not a native enum, so adding a state is an ordinary migration |

Mutable aggregates with `version`: `organizations`, `challenge_versions` while draft or in review, `assessments`, `attempt_items` for drafts.

## 3. Tables

### 3.1 `users`

| Column | Notes |
| --- | --- |
| `id` | PK |
| `issuer` | OIDC issuer URL |
| `subject` | OIDC `sub` |
| `email` | Nullable for invitation-only candidates until they have an email on the profile |
| `display_name` | |
| `created_at`, `updated_at` | |

Unique `(issuer, subject)`. A trigger refuses any later change to `issuer` or `subject`.

Invitation-only candidates may have a user row with `issuer = 'urn:skillforge:invitation'` and `subject` equal to the candidate id, so sessions have a single user foreign key. This is a proposed identity representation, not a second login protocol.

### 3.2 `organizations`

`id`, `slug` unique, `name`, `status` in `active | suspended | archived`, `region`, `retention_days` nullable with no default, `retention_auto_delete` default false (a CHECK requires a period while it is true; migration 0024), `invitation_ttl_hours` nullable, `branding jsonb`, `quotas jsonb`, `settings jsonb`, `version`, timestamps.

`settings.privacyNoticeUrl` and `settings.lawfulBasisNote` are the recorded privacy notice URL and the staff-only purpose note. Empty values are allowed. The note is not mailed and is not legal advice.

A suspended organization rejects new staff sessions, invitation redemption, and new attempts. `skillforge_organization_status(id)` returns only the status so a candidate session can learn that its organization is no longer active.

### 3.3 `organization_memberships`

`id`, `organization_id`, `user_id`, `status` in `invited | active | suspended | removed`, timestamps.

Unique `(organization_id, user_id)`.

### 3.4 `permissions`, `roles`, `role_permissions`, `membership_roles`

`permissions.key` is the primary key, text, matching the catalog in the requirements specification.

`roles`: `id`, `key` unique, `scope` in `platform | organization`. System roles are seeded by a migration. They are not tenant-owned in Phase 1.

`role_permissions(role_id, permission_key)`.

`membership_roles(membership_id, role_id, organization_id)`.

`skillforge_staff_memberships()` (migration `0003_staff_memberships`) returns `(organization_id, slug, name, roles text[])` for the user in `app.current_user_id`: active memberships in active organizations, staff roles only (`candidate` is excluded). It is `SECURITY DEFINER` with a fixed `search_path`, executable only by `skillforge_app`, because RLS deliberately hides other organizations' `membership_roles` and `organizations` rows and the organization picker needs exactly those. It returns nothing when no user is set.

Platform Administrator is a role on a membership to a designated platform organization created at install, **or** a row in `platform_administrators(user_id)`. The design uses `platform_administrators(user_id primary key, created_at)` so platform power is not an ordinary tenant role that an Organization Administrator could grant. **This is the chosen shape.**

### 3.5 `teams`, `team_members`

`teams(id, organization_id, name, timestamps)`, unique `(organization_id, name)`.

`team_members(team_id, membership_id, organization_id)`, primary key `(team_id, membership_id)`. A membership from another organization cannot be inserted: the service looks the membership up under the active organization, and RLS hides every other tenant's rows.

### 3.6 `sessions`

`id`, `user_id`, `organization_id` nullable until selected (set at sign-in when the user has one staff membership, otherwise by `POST /me/organization`), `token_hash` unique, `expires_at`, `revoked_at`, `user_agent`, `ip_hash`, `created_at`, `mfa`, `auth_time`, `last_seen_at`, `platform_expires_at`.

`auth_time` is the identity provider's time of the user's last interactive sign-in (the ID token's `auth_time`). `platform_expires_at` is set only for a platform administrator whose sign-in proved a second factor: `auth_time` plus `PLATFORM_SESSION_MAX_MINUTES`. `last_seen_at` is refreshed at most every 30 seconds while platform permissions are active and drives the idle timeout. When either limit passes, the API clears `platform_expires_at`, so the session never regains platform permissions, and revokes the session if it has no organization (migration `0025_platform_session_limits`, issue #246).

The cookie stores the raw session id. The table stores `sha256` of that id. Raw session ids are not logged.

### 3.6a `oidc_login_requests`

`id`, `state_hash` unique, `nonce`, `code_verifier`, `return_to`, `expires_at`, `created_at`, `member_invitation_id`, `reauthenticate`. Added by migration `0002_oidc_login_requests`; `reauthenticate` by `0025_platform_session_limits`.

One row per sign-in started with `GET /auth/login` or `POST /auth/login:invitation`. The callback deletes the row before doing anything else, so a `state` works once even if the rest of the callback fails. Rows live 10 minutes; expired rows are purged when a new sign-in starts. `return_to` is constrained to a same-origin path. `member_invitation_id` is set when the sign-in accepts a staff invitation. The table holds pre-authentication data with no organization, so it has no RLS policy; the runtime role has `SELECT`, `INSERT` and `DELETE` only. Provider tokens are never stored.

### 3.6b `member_invitations`

Added by migration `0005_member_invites`. `id`, `organization_id`, `email`, `display_name`, `roles text[]`, `token_hash` unique, `invited_by`, `expires_at`, `used_at`, `accepted_user_id`, `revoked_at`, `created_at`. Forced RLS, organization-scoped. The raw token is shown once and never stored. `skillforge_lookup_member_invitation(hash)` and `skillforge_lookup_member_invitation_id(id)` are `SECURITY DEFINER` with a fixed `search_path`, executable only by `skillforge_app`, because acceptance happens before a tenant is set.

### 3.7 `job_positions`, `candidates`

`job_positions(id, organization_id, title, description, status, timestamps)`.

`candidates`:

| Column | Notes |
| --- | --- |
| `id`, `organization_id` | |
| `user_id` | Nullable until the invitation user is linked |
| `email`, `display_name` | |
| `job_position_id` | Nullable |
| `status` | `invited \| active \| withdrawn \| archived \| deletion_pending \| deleted` |
| `legal_hold` | `boolean not null default false`. Set by `POST /candidates/{id}:hold` and cleared by `:release-hold`. Deletion skips a held candidate. |
| `retention_delete_at` | Nullable until the event closes |
| timestamps | |

Unique index `(organization_id, email)` where `status <> 'deleted'` and `email` is not null.

### 3.8 Challenges

`challenge_categories(id, organization_id, name, parent_id nullable)`.

`skills(id, organization_id, key, name)`, unique `(organization_id, key)`.

`tags(id, organization_id, name)`, unique `(organization_id, name)`.

`challenges(id, organization_id, slug, category_id, timestamps)`, unique `(organization_id, slug)`.

`challenge_versions`:

| Column | Notes |
| --- | --- |
| `id`, `challenge_id`, `organization_id` | |
| `version_number` | Integer, unique per challenge |
| `state` | `draft \| in_review \| published \| archived` |
| `type_key` | Registry key |
| `type_version` | Registry version recorded when the draft is created |
| `title`, `summary` | |
| `difficulty` | `beginner \| intermediate \| advanced \| expert` |
| `estimated_duration_seconds` | |
| `max_score` | `numeric(8,2)` |
| `instructions_markdown` | Public |
| `configuration` | `jsonb`, schema depends on `type_key`. Answer keys live here only if the column is treated as confidential. Preferred: answer keys live in `evaluation_criteria.configuration` and that column is never selected by candidate queries. |
| `content_digest` | SHA-256 of the canonical public document |
| `published_at` | |
| `version` | Optimistic lock while mutable |
| timestamps | |

A `BEFORE UPDATE` trigger rejects changes to content columns when `OLD.state` is `published` or `archived`. The allowed published transition is `published → archived`, and it may change only `state` and `updated_at`.

`challenge_version_skills(challenge_version_id, skill_id, organization_id)`.

`challenge_version_tags(challenge_version_id, tag_id, organization_id)`.

`challenge_prerequisites(challenge_version_id, prerequisite_version_id, organization_id)`. Authors replace the set on a draft or in-review version. Forced row-level security keeps the rows staff-visible inside the organization. A freeze trigger rejects changes when the parent version is `published` or `archived`. Duplicate and new-version drafts copy the source set.

Duplicate copies the latest published or archived version into a new challenge draft, including confidential assets. The source version stays published.

`challenge_assets`:

| Column | Notes |
| --- | --- |
| `id`, `challenge_version_id`, `organization_id` | |
| `visibility` | `public \| confidential` |
| `kind` | `starter \| resource \| setup \| test \| policy \| solution` |
| `bucket` | `skillforge-assets` or `skillforge-confidential`. Chosen by the API from `kind`. |
| `object_key`, `checksum_sha256`, `media_type`, `byte_size` | The application generates the key. Clients never submit a raw key. |
| timestamps | |

Confidential kinds `test`, `policy`, and `solution` cannot be inserted with `visibility = public`. A check constraint enforces that. Forced row-level security lets staff see every asset in the organization and lets a candidate session select only `public` rows. A freeze trigger rejects asset changes when the parent version is `published` or `archived`.

`evaluation_criteria`:

| Column | Notes |
| --- | --- |
| `id`, `challenge_version_id`, `organization_id` | |
| `key`, `name` | Unique `(challenge_version_id, key)` |
| `weight` | `numeric(8,2)` check `> 0` |
| `max_score` | `numeric(8,2)` |
| `strategy_key` | |
| `required` | `boolean` |
| `configuration` | `jsonb`. Confidential for objective answer keys. |

A `BEFORE INSERT OR UPDATE OR DELETE` trigger rejects criteria changes when the parent `challenge_versions.state` is `published` or `archived`.

### 3.9 Assessments

`assessments(id, organization_id, title, status draft|published|archived, duration_seconds, passing_threshold_percent nullable, randomize_order boolean, tools_policy text, documentation_policy text, version, timestamps)`.

`assessment_items(id, assessment_id, challenge_version_id, organization_id, position, weight, mandatory)`.

If `randomize_order` is true, attempt start shuffles the items once and writes that order into `attempts.snapshot` and `attempt_items.position`. Reload keeps the stored order.

The item's `challenge_version_id` must reference a `published` version. Enforced in the service and with a trigger, because a foreign key cannot express "target row's state". The same trigger rejects item inserts, updates, and deletes when the parent assessment is not `draft`. Prototype event creation inserts the assessment as `draft`, adds the item, then publishes the assessment.

`assessment_events(id, organization_id, assessment_id, mode asynchronous|live, window_start, window_end, status draft|scheduled|open|closed|cancelled, timestamps)`. Cancel sets `cancelled` and leaves submitted attempts in place. Close sets `closed` and writes `retention_delete_at` for candidates with no other open assignment. Reschedule updates the window only. Completion counts for a template read attempt states across that template's events. Submitted, expired and cancelled are counted separately. The response has no candidate ranking.

`assignments(id, organization_id, event_id, candidate_id, accommodation_seconds default 0, status pending|invited|accepted|in_progress|submitted|expired|cancelled, timestamps)`. The attempt snapshot copies `tools_policy` and `documentation_policy` at start. Later template edits do not change that frozen text. Staff with `assessments.invite` may raise `accommodation_seconds`. If the attempt is in progress and the new deadline is later, `attempts.server_deadline_at` moves to `server_started_at` plus snapshot duration plus the new accommodation. Candidate sessions cannot change the deadline.

Unique `(event_id, candidate_id)`. A second invitation for that pair returns 409 and does not change the stored assignment.

`invitations(id, organization_id, assignment_id unique, token_hash unique, expires_at, used_at, revoked_at, created_at)`. A batch invite commits each successful row on its own. A later failed address does not delete those assignment or invitation rows.

### 3.10 Attempts and scoring

`attempts`:

| Column | Notes |
| --- | --- |
| `id`, `organization_id`, `assignment_id` | |
| `state` | `created \| in_progress \| submitted \| evaluating \| evaluated \| cancelled \| expired` |
| `snapshot` | `jsonb` with `schema_version` |
| `snapshot_digest` | |
| `server_started_at`, `server_deadline_at`, `submitted_at` | |
| `score_total`, `score_max` | Nullable until every required criterion is scored. The total is the weighted rollup of official criterion scores. |
| timestamps | |

`attempt_items(id, attempt_id, organization_id, challenge_version_id, position, weight, mandatory, state not_started|in_progress|submitted|evaluated, draft jsonb, draft_version integer, score nullable)`.

`submissions(id, attempt_item_id, organization_id, submitted_at, payload jsonb, object_key nullable, content_digest, is_final boolean)`.

Small knowledge answers live in `payload`. Files live in the object store and `payload` holds the digest. A check requires one of payload or object key.

`evaluations(id, attempt_item_id, criterion_id, organization_id, strategy_key, strategy_version, attempt_number, state queued|running|succeeded|failed|timed_out|cancelled, official boolean, advisory boolean, score, max_score, evidence jsonb, evidence_object_key, lease_expires_at, started_at, finished_at)`. Unique `(attempt_item_id, criterion_id, attempt_number)`. A retry inserts `attempt_number + 1` and keeps the earlier row. Staff read `score`, `max_score`, `strategy_key` and `strategy_version` for an attempt item. Candidate drafts do not store a trusted score.

`official` and `advisory` cannot both be true. AI rows are `advisory = true`, `official = false`.

`manual_reviews(id, attempt_item_id, criterion_id, organization_id, reviewer_user_id, score, comments, rubric jsonb, created_at)`.

The latest manual review for a criterion is official. Earlier rows stay. Each insert stores `reviewer_user_id` and `created_at`. A second reviewer adds a row; the previous row is retained.

`attempt_follow_up_notes(id, organization_id, attempt_id, author_user_id, body, created_at)`. Notes are append-only, staff-visible under forced row-level security, and never stored on the official score or the published snapshot. Candidate sessions cannot select the table.

`reports(id, attempt_id unique, organization_id, candidate_id, state draft|published, snapshot jsonb, published_at, published_by)`.

When every required criterion is scored, the worker or the last manual review writes a `draft` report. The draft snapshot includes scores, skill groups and descriptive strength and weakness listings, and it leaves `comments` empty. Publishing copies the scores and the publisher's chosen official comments into `reports.snapshot` so a later rescore does not rewrite a report the candidate already received. Candidate sessions see only their own `published` row (`0017_report_drafts`). CSV export reads that published snapshot and does not store a second copy. A rescore creates a new publication only through an explicit new report action; Phase 1 allows one published report. Reopening is a later story.

### 3.11 Workspaces, outbox, idempotency, audit

`workspaces` is created in the Phase 1 schema so Phase 2 is not a foreign-key surprise, and Phase 1 code does not write it.

`workspaces(id, organization_id, attempt_id, provider_key, external_id, state requested|provisioning|ready|running|stopping|completed|failed|expired|destroying|destroyed, expires_at, usage jsonb, created_at, updated_at)`.

`workspace_events(id, workspace_id, organization_id, from_state, to_state, occurred_at, detail jsonb)` append-only.

`outbox_messages(id, organization_id, event_type, payload jsonb, created_at, published_at, attempts integer, dead_lettered_at)`.

Invitation mail uses `event_type = notification.invitation`. The payload holds an encrypted token until send succeeds, then the worker replaces it with recipient and template fields, including organization name, assessment title, retention days and the privacy notice URL when one is stored. The lawful basis note is not stored on the invitation payload. `skillforge_unpublished_invitation_mail()` returns unpublished invitation rows to the worker.

Every outbox consumer (invitation mail, report mail, evaluation, deletion) uses one retry policy, `skillforge.outbox` (issue #226). A failure increments `attempts`, sets `available_at` to now plus an exponential delay with equal jitter (half of `30 s × 2^(attempts−1)` fixed, half random, capped at one hour) and logs a structured warning with the exception class only. After 8 failures the row gets `dead_lettered_at`. A dead-lettered invitation keeps its notification id, assignment id and recipient but drops the encrypted token. The lookup functions (migration `0023_outbox_retry`) return only rows with `dead_lettered_at IS NULL` and `available_at <= now()`, so a failing message neither spins nor holds a place in the 50-row batch.

Report-published mail uses `event_type = notification.report_published`. The payload holds the recipient, organization name and assessment title. `skillforge_unpublished_report_mail()` returns unpublished report rows to the worker.

`idempotency_keys(key, organization_id, user_id, request_hash, status_code, response jsonb, created_at, expires_at)`, primary key `(organization_id, key)`. RLS limits each row to the current organization and the principal who created it, including a candidate session. Keys expire after 24 hours.

`audit_events`:

| Column | Notes |
| --- | --- |
| `id` | |
| `organization_id` | Nullable for platform events |
| `actor_user_id` | Nullable for system jobs |
| `action`, `resource_type`, `resource_id` | |
| `correlation_id` | |
| `occurred_at` | |
| `metadata` | `jsonb`, no tokens, no answer keys |
| `seq` | Gap-free sequence per organization chain, or the platform chain when `organization_id` is null |
| `hash_version` | `1` for rows written before the full-field hash; `2` afterwards |
| `prev_hash`, `event_hash` | SHA-256 chain per organization, platform chain for null org |

`audit_chain_heads(chain_key, seq, event_hash)` stores the locked head of each chain. `chain_key` is the organization id, or the all-zero UUID for the platform chain.

The application role's grants on `audit_events` are `SELECT` only. Appends go through `skillforge_append_audit`. Triggers refuse `UPDATE` and `DELETE`.

`erasure_events(id, organization_id, subject_id, erased_at)` records that a candidate was erased, without name or email. `(organization_id, subject_id)` is unique so a second deletion run is a no-op. Restore procedure replays this list so a backup cannot quietly undo a deletion. See the disaster-recovery design. The application role may `INSERT` and `SELECT` it and may not update or delete it.

`notifications(id, organization_id, candidate_id, recipient, channel, template_key, payload jsonb, state pending|sent|failed, created_at, sent_at)`. `candidate_id` names the candidate the mail was sent for; the composite foreign key `(organization_id, candidate_id)` to `candidates(organization_id, id)` keeps it inside the organization. Migration `0026_erasure_by_candidate_id` linked existing rows through the invitation's assignment id or the report id, never by address (issue #247). Outbox mail messages carry `candidateId` as well.

## 4. Indexing

Every tenant table:

- Primary key on `id`.
- Index on `(organization_id, created_at desc)` unless a more specific index covers the list query.

Additional indexes:

| Index | Purpose |
| --- | --- |
| `sessions(token_hash)` unique | Login |
| `invitations(token_hash)` unique | Redeem |
| `attempts(organization_id, state, server_deadline_at)` | Expiry sweep |
| `assignments(organization_id, status)` | Monitor board |
| `challenge_versions(organization_id, state)` | Library |
| `audit_events(organization_id, occurred_at desc)` | Auditor list by time |
| `audit_events(organization_id, seq desc)` | Auditor list and chain verification |
| `outbox_messages(published_at)` where `published_at is null` | Dispatcher |
| `evaluations(state, lease_expires_at)` where `state = 'running'` | Lease recovery |

`skillforge_due_attempts()` (migration `0015_attempt_expiry`) returns due `in_progress` attempt ids to the worker. It is `SECURITY DEFINER` with a fixed `search_path`, executable only by `skillforge_app`, because the sweep has no tenant session. The worker then sets the organization and updates only rows that are still `in_progress` and past `server_deadline_at`. A second sweep finds nothing.

`skillforge_unpublished_evaluations()` (migration `0016_evaluation_outbox`) returns unpublished `evaluation.requested` rows to the worker. It is `SECURITY DEFINER` with a fixed `search_path`, executable only by `skillforge_app`. The worker sets the organization from the outbox row, scores the attempt, and then sets `published_at`. After five failures it sets `dead_lettered_at`.

Foreign keys are indexed on the referencing column. PostgreSQL does not do that automatically.

## 5. Tenant isolation and row-level security

On each request or job, inside the transaction:

```sql
SELECT set_config('app.current_organization_id', :org_id, true);
SELECT set_config('app.current_user_id', :user_id, true);
SELECT set_config('app.platform_admin', 'off', true);
```

`true` means the setting is local to the transaction.

Policy shape for a tenant table `t`:

```sql
ALTER TABLE t ENABLE ROW LEVEL SECURITY;
ALTER TABLE t FORCE ROW LEVEL SECURITY;

CREATE POLICY t_tenant ON t
  USING (
    organization_id = current_setting('app.current_organization_id', true)::uuid
  )
  WITH CHECK (
    organization_id = current_setting('app.current_organization_id', true)::uuid
  );
```

`current_setting(..., true)` returns NULL when missing, the cast fails closed, and the policy matches nothing. That is the desired failure mode.

Platform break-glass keeps the organization predicate and additionally requires `app.break_glass = 'on'` when `app.platform_admin = 'on'` and the caller has no active membership in that organization. A platform administrator who is also staff in the organization still reads through membership. `break_glass_grants` checks a reason of 8–500 characters and `expires_at <= created_at + 60 minutes`; the application role may update only `revoked_at`. `sessions.mfa` records whether the sign-in's `amr` claim named a second factor; platform permissions require it. Ordinary platform administration of the `organizations` table uses a dedicated policy on that table only, not a global bypass.

`break_glass_grants(id, user_id, organization_id, reason, expires_at, revoked_at, created_at)` stores the reason and expiry. It does not store submission bodies. Policies: a platform administrator reads all grants and inserts only their own; any platform administrator may update, and only the `revoked_at` column is granted. Trigger `break_glass_grants_revoke_only` refuses any update unless `revoked_at` goes from null to a value.

Candidate sessions set `app.current_candidate_id`. Policies on `assignments`, `attempts`, `attempt_items`, `submissions`, and `reports` add:

```text
candidate_id = current_setting('app.current_candidate_id', true)::uuid
```

for sessions whose role set is only Candidate. Staff sessions do not set that restriction. Implementing "only Candidate" in RLS means the session sets `app.candidate_scope = 'on'`. If the flag is on, the candidate predicate applies. If a developer forgets the flag, staff queries still require the organization predicate. The dangerous direction is a candidate session with the flag off. The session factory sets the flag from the role set and a test asserts a candidate token cannot read another assignment in the same organization.

Workers set the organization id explicitly from the outbox payload. They do not trust a client header. Jobs that scan expiry across tenants use a maintenance role that is still not a superuser: it may select attempt ids and deadlines, and it switches into a tenant context before mutating.

## 6. Immutability and snapshots

Published `challenge_versions` content is frozen by trigger.

`attempts.snapshot` is written once in the start transaction. A trigger rejects updates to `snapshot` and `snapshot_digest` after insert. State and score columns remain mutable.

`reports.snapshot` is written at publish and then frozen the same way.

Objective answer keys are not copied into the attempt snapshot's candidate-visible projection. The snapshot stores criterion ids and strategy keys. The evaluator loads criterion configuration with a confidential query path. This avoids a snapshot download becoming an answer-key leak.

## 7. Migration strategy

1. Enable `pgcrypto` only if a migration needs it. UUID v7 is generated in Python, so the database does not need a UUID extension for primary keys.
2. Revision 0001 creates extensions-not-needed tables, constraints, RLS, triggers, and seeds permissions and system roles.
3. Later revisions are expand then contract. Adding a column is nullable or defaulted. Removing a column waits until no running version reads it.
4. Data migrations that rewrite candidate content are avoided. Prefer new columns.
5. A migration test upgrades an empty database from base to head and downgrades one step where the downgrade is safe. Destructive downgrades are documented as irreversible.

Seeded permission keys and role keys are the catalog in the requirements specification. A test compares the seed to that list so the documents cannot drift silently once code exists. Until code exists, reviewers check by hand.

## 8. Retention execution

A scheduled job selects candidates of organizations with `retention_auto_delete` true and a `retention_days` value, where `legal_hold = false` and `status` is not `deleted` or `deletion_pending`, and either `retention_delete_at < now()` or `retention_delete_at` is null, the candidate has an assignment, no event window is open, and the last event `window_end` plus `organizations.retention_days` is in the past. A candidate never assigned is not swept. `outbox_messages.available_at` delays a retried deletion job. Erasure markers are mirrored in the erasure ledger, a separate database outside the restore boundary ([ADR 0015](../adr/0015-erasure-ledger-outside-the-restore-boundary.md)); `skillforge_erasure_markers()` (`SECURITY DEFINER`, migration `0027_erasure_reconciliation`) returns every organization's `(organization_id, subject_id, erased_at)` so the application can compare the two. `skillforge_erase_candidate_residue(candidate)` is a `SECURITY DEFINER` function that removes insert-only follow-up notes and creator-scoped idempotency responses. It takes no email: it locks the candidate row, refuses unless the candidate is `deletion_pending`, not on hold, in the current organization, and reads the addresses from that candidate's own rows (its email and the recipients of notifications linked to its id). An address another live candidate of the organization still uses is not matched. Every other erasure step finds rows by candidate, assignment, report or notification id within the organization (issue #247). The job queues the same outbox deletion used by `POST /candidates/{id}:delete`.

For each candidate, in one transaction:

- Replace `email` and `display_name` with NULL.
- Delete or anonymize submissions' personal payload. Score rows may keep numeric scores with the candidate id replaced by NULL if the organization needs aggregate analytics, **or** delete them. Proposed default: delete submissions and keep aggregate template statistics that were already counted without candidate ids.
- Delete confidential objects after the database commit succeeds, via outbox, so a crash retries deletion.
- Set status `deleted`.
- Insert an audit event with no email and no name.

A candidate export reads that candidate's profile, assignments, final submissions and published report snapshots. It does not include another candidate, a draft report, or confidential challenge content. The export writes an audit row with the candidate id and no email.

Organization deletion is the same job for every candidate, then the organization status becomes `archived`. Audit events for the organization are retained for the operator's legal period and are not dumped into a candidate export.

## 9. Backup

Backup and restore targets live in `docs/operations/DISASTER_RECOVERY.md`. The schema supports point-in-time recovery: there is no out-of-band store of truth other than object storage. Object storage is backed up on the same schedule, or the restore procedure treats missing objects as a failed asset download rather than as a silent empty file.

## 10. What is intentionally not a table

| Idea | Why it is not a table yet |
| --- | --- |
| Per-tenant schema | Operational cost with no isolation benefit beyond RLS for this scale |
| Event-sourcing log as the primary model | The outbox is enough |
| A generic EAV properties table | `jsonb` on the few documents that vary by challenge type |
| Leaderboards | The product must not grow an opaque ranking store by accident |
