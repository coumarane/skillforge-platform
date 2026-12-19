-- SkillForge application schema. Applied by Alembic revision 0001.
-- The login role is created outside this transaction. Rotate its password
-- before any real candidate data leaves a laptop.

CREATE OR REPLACE FUNCTION skillforge_visible(org uuid) RETURNS boolean
LANGUAGE plpgsql STABLE AS $$
BEGIN
  RETURN org = NULLIF(current_setting('app.current_organization_id', true), '')::uuid;
EXCEPTION WHEN others THEN
  RETURN false;
END $$;

CREATE OR REPLACE FUNCTION skillforge_candidate_ok(candidate uuid) RETURNS boolean
LANGUAGE plpgsql STABLE AS $$
BEGIN
  IF current_setting('app.candidate_scope', true) IS DISTINCT FROM 'on' THEN
    RETURN true;
  END IF;
  RETURN candidate = NULLIF(current_setting('app.current_candidate_id', true), '')::uuid;
EXCEPTION WHEN others THEN
  RETURN false;
END $$;

CREATE TABLE users (
  id uuid PRIMARY KEY,
  issuer text NOT NULL,
  subject text NOT NULL,
  email text,
  display_name text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (issuer, subject)
);

CREATE TABLE organizations (
  id uuid PRIMARY KEY,
  slug text NOT NULL UNIQUE,
  name text NOT NULL,
  status text NOT NULL CHECK (status IN ('active', 'suspended', 'archived')),
  region text NOT NULL DEFAULT 'local',
  retention_days integer NOT NULL DEFAULT 180,
  invitation_ttl_hours integer,
  branding jsonb NOT NULL DEFAULT '{}',
  quotas jsonb NOT NULL DEFAULT '{}',
  settings jsonb NOT NULL DEFAULT '{}',
  version integer NOT NULL DEFAULT 1,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE platform_administrators (
  user_id uuid PRIMARY KEY REFERENCES users (id),
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE organization_memberships (
  id uuid PRIMARY KEY,
  organization_id uuid NOT NULL REFERENCES organizations (id),
  user_id uuid NOT NULL REFERENCES users (id),
  status text NOT NULL CHECK (status IN ('invited', 'active', 'suspended', 'removed')),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (organization_id, user_id)
);

CREATE TABLE permissions (
  key text PRIMARY KEY,
  description text NOT NULL
);

CREATE TABLE roles (
  id uuid PRIMARY KEY,
  key text NOT NULL UNIQUE,
  scope text NOT NULL CHECK (scope IN ('platform', 'organization'))
);

CREATE TABLE role_permissions (
  role_id uuid NOT NULL REFERENCES roles (id),
  permission_key text NOT NULL REFERENCES permissions (key),
  PRIMARY KEY (role_id, permission_key)
);

CREATE TABLE membership_roles (
  membership_id uuid NOT NULL REFERENCES organization_memberships (id),
  role_id uuid NOT NULL REFERENCES roles (id),
  organization_id uuid NOT NULL REFERENCES organizations (id),
  PRIMARY KEY (membership_id, role_id)
);

CREATE TABLE sessions (
  id uuid PRIMARY KEY,
  user_id uuid NOT NULL REFERENCES users (id),
  organization_id uuid REFERENCES organizations (id),
  candidate_id uuid,
  token_hash text NOT NULL UNIQUE,
  csrf_token text NOT NULL,
  expires_at timestamptz NOT NULL,
  revoked_at timestamptz,
  user_agent text,
  ip_hash text,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE job_positions (
  id uuid PRIMARY KEY,
  organization_id uuid NOT NULL REFERENCES organizations (id),
  title text NOT NULL,
  description text NOT NULL DEFAULT '',
  status text NOT NULL DEFAULT 'open',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE candidates (
  id uuid PRIMARY KEY,
  organization_id uuid NOT NULL REFERENCES organizations (id),
  user_id uuid REFERENCES users (id),
  email text,
  display_name text,
  job_position_id uuid REFERENCES job_positions (id),
  status text NOT NULL CHECK (status IN ('invited', 'active', 'withdrawn', 'archived', 'deletion_pending', 'deleted')),
  legal_hold boolean NOT NULL DEFAULT false,
  retention_delete_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE sessions
  ADD CONSTRAINT sessions_candidate_fk FOREIGN KEY (candidate_id) REFERENCES candidates (id);

CREATE TABLE teams (
  id uuid PRIMARY KEY,
  organization_id uuid NOT NULL REFERENCES organizations (id),
  name text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (organization_id, name)
);

CREATE TABLE team_members (
  team_id uuid NOT NULL REFERENCES teams (id),
  membership_id uuid NOT NULL REFERENCES organization_memberships (id),
  organization_id uuid NOT NULL REFERENCES organizations (id),
  PRIMARY KEY (team_id, membership_id)
);

CREATE TABLE skills (
  id uuid PRIMARY KEY,
  organization_id uuid NOT NULL REFERENCES organizations (id),
  key text NOT NULL,
  name text NOT NULL,
  UNIQUE (organization_id, key)
);

CREATE TABLE tags (
  id uuid PRIMARY KEY,
  organization_id uuid NOT NULL REFERENCES organizations (id),
  name text NOT NULL,
  UNIQUE (organization_id, name)
);

CREATE TABLE challenges (
  id uuid PRIMARY KEY,
  organization_id uuid NOT NULL REFERENCES organizations (id),
  slug text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (organization_id, slug)
);

CREATE TABLE challenge_versions (
  id uuid PRIMARY KEY,
  challenge_id uuid NOT NULL REFERENCES challenges (id),
  organization_id uuid NOT NULL REFERENCES organizations (id),
  version_number integer NOT NULL,
  state text NOT NULL CHECK (state IN ('draft', 'in_review', 'published', 'archived')),
  type_key text NOT NULL,
  title text NOT NULL,
  summary text NOT NULL DEFAULT '',
  difficulty text NOT NULL CHECK (difficulty IN ('beginner', 'intermediate', 'advanced', 'expert')),
  estimated_duration_seconds integer NOT NULL,
  max_score numeric(8, 2) NOT NULL,
  instructions_markdown text NOT NULL,
  configuration jsonb NOT NULL DEFAULT '{}',
  content_digest text NOT NULL DEFAULT '',
  published_at timestamptz,
  version integer NOT NULL DEFAULT 1,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (challenge_id, version_number)
);

CREATE TABLE challenge_version_skills (
  challenge_version_id uuid NOT NULL REFERENCES challenge_versions (id),
  skill_id uuid NOT NULL REFERENCES skills (id),
  organization_id uuid NOT NULL REFERENCES organizations (id),
  PRIMARY KEY (challenge_version_id, skill_id)
);

CREATE TABLE challenge_version_tags (
  challenge_version_id uuid NOT NULL REFERENCES challenge_versions (id),
  tag_id uuid NOT NULL REFERENCES tags (id),
  organization_id uuid NOT NULL REFERENCES organizations (id),
  PRIMARY KEY (challenge_version_id, tag_id)
);

CREATE TABLE evaluation_criteria (
  id uuid PRIMARY KEY,
  challenge_version_id uuid NOT NULL REFERENCES challenge_versions (id),
  organization_id uuid NOT NULL REFERENCES organizations (id),
  key text NOT NULL,
  name text NOT NULL,
  weight numeric(8, 2) NOT NULL CHECK (weight > 0),
  max_score numeric(8, 2) NOT NULL,
  strategy_key text NOT NULL,
  required boolean NOT NULL DEFAULT true,
  configuration jsonb NOT NULL DEFAULT '{}',
  UNIQUE (challenge_version_id, key)
);

CREATE TABLE assessments (
  id uuid PRIMARY KEY,
  organization_id uuid NOT NULL REFERENCES organizations (id),
  title text NOT NULL,
  status text NOT NULL CHECK (status IN ('draft', 'published', 'archived')),
  duration_seconds integer NOT NULL,
  passing_threshold_percent numeric(5, 2),
  randomize_order boolean NOT NULL DEFAULT false,
  tools_policy text NOT NULL DEFAULT '',
  documentation_policy text NOT NULL DEFAULT '',
  version integer NOT NULL DEFAULT 1,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE assessment_items (
  id uuid PRIMARY KEY,
  assessment_id uuid NOT NULL REFERENCES assessments (id),
  challenge_version_id uuid NOT NULL REFERENCES challenge_versions (id),
  organization_id uuid NOT NULL REFERENCES organizations (id),
  position integer NOT NULL,
  weight numeric(8, 2) NOT NULL CHECK (weight > 0),
  mandatory boolean NOT NULL DEFAULT true
);

CREATE TABLE assessment_events (
  id uuid PRIMARY KEY,
  organization_id uuid NOT NULL REFERENCES organizations (id),
  assessment_id uuid NOT NULL REFERENCES assessments (id),
  mode text NOT NULL CHECK (mode IN ('asynchronous', 'live')),
  window_start timestamptz NOT NULL,
  window_end timestamptz NOT NULL,
  status text NOT NULL CHECK (status IN ('draft', 'scheduled', 'open', 'closed', 'cancelled')),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE assignments (
  id uuid PRIMARY KEY,
  organization_id uuid NOT NULL REFERENCES organizations (id),
  event_id uuid NOT NULL REFERENCES assessment_events (id),
  candidate_id uuid NOT NULL REFERENCES candidates (id),
  accommodation_seconds integer NOT NULL DEFAULT 0,
  status text NOT NULL CHECK (status IN ('pending', 'invited', 'accepted', 'in_progress', 'submitted', 'expired', 'cancelled')),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (event_id, candidate_id)
);

CREATE TABLE invitations (
  id uuid PRIMARY KEY,
  organization_id uuid NOT NULL REFERENCES organizations (id),
  assignment_id uuid NOT NULL UNIQUE REFERENCES assignments (id),
  token_hash text NOT NULL UNIQUE,
  expires_at timestamptz NOT NULL,
  used_at timestamptz,
  revoked_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE attempts (
  id uuid PRIMARY KEY,
  organization_id uuid NOT NULL REFERENCES organizations (id),
  assignment_id uuid NOT NULL UNIQUE REFERENCES assignments (id),
  candidate_id uuid NOT NULL REFERENCES candidates (id),
  state text NOT NULL CHECK (state IN ('created', 'in_progress', 'submitted', 'evaluating', 'evaluated', 'cancelled', 'expired')),
  snapshot jsonb NOT NULL,
  snapshot_digest text NOT NULL,
  server_started_at timestamptz NOT NULL,
  server_deadline_at timestamptz NOT NULL,
  submitted_at timestamptz,
  score_total numeric(8, 2),
  score_max numeric(8, 2),
  observation_enabled boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE attempt_items (
  id uuid PRIMARY KEY,
  attempt_id uuid NOT NULL REFERENCES attempts (id),
  organization_id uuid NOT NULL REFERENCES organizations (id),
  candidate_id uuid NOT NULL REFERENCES candidates (id),
  challenge_version_id uuid NOT NULL REFERENCES challenge_versions (id),
  position integer NOT NULL,
  weight numeric(8, 2) NOT NULL,
  mandatory boolean NOT NULL,
  state text NOT NULL CHECK (state IN ('not_started', 'in_progress', 'submitted', 'evaluated')),
  draft jsonb NOT NULL DEFAULT '{}',
  draft_version integer NOT NULL DEFAULT 1,
  score numeric(8, 2)
);

CREATE TABLE submissions (
  id uuid PRIMARY KEY,
  attempt_item_id uuid NOT NULL REFERENCES attempt_items (id),
  organization_id uuid NOT NULL REFERENCES organizations (id),
  candidate_id uuid NOT NULL REFERENCES candidates (id),
  submitted_at timestamptz NOT NULL,
  payload jsonb NOT NULL,
  content_digest text NOT NULL,
  is_final boolean NOT NULL DEFAULT true
);

CREATE TABLE evaluations (
  id uuid PRIMARY KEY,
  attempt_item_id uuid NOT NULL REFERENCES attempt_items (id),
  criterion_id uuid NOT NULL REFERENCES evaluation_criteria (id),
  organization_id uuid NOT NULL REFERENCES organizations (id),
  strategy_key text NOT NULL,
  strategy_version text NOT NULL,
  state text NOT NULL CHECK (state IN ('queued', 'running', 'succeeded', 'failed', 'timed_out', 'cancelled')),
  official boolean NOT NULL,
  advisory boolean NOT NULL,
  score numeric(8, 2),
  max_score numeric(8, 2),
  evidence jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz,
  CHECK (NOT (official AND advisory))
);

CREATE TABLE manual_reviews (
  id uuid PRIMARY KEY,
  attempt_item_id uuid NOT NULL REFERENCES attempt_items (id),
  criterion_id uuid NOT NULL REFERENCES evaluation_criteria (id),
  organization_id uuid NOT NULL REFERENCES organizations (id),
  reviewer_user_id uuid NOT NULL REFERENCES users (id),
  score numeric(8, 2) NOT NULL,
  comments text NOT NULL DEFAULT '',
  rubric jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE reports (
  id uuid PRIMARY KEY,
  attempt_id uuid NOT NULL UNIQUE REFERENCES attempts (id),
  organization_id uuid NOT NULL REFERENCES organizations (id),
  candidate_id uuid NOT NULL REFERENCES candidates (id),
  state text NOT NULL CHECK (state IN ('draft', 'published')),
  snapshot jsonb NOT NULL DEFAULT '{}',
  published_at timestamptz,
  published_by uuid REFERENCES users (id)
);

CREATE TABLE audit_events (
  id uuid PRIMARY KEY,
  organization_id uuid,
  actor_user_id uuid,
  action text NOT NULL,
  resource_type text NOT NULL,
  resource_id text NOT NULL,
  correlation_id text NOT NULL,
  occurred_at timestamptz NOT NULL DEFAULT now(),
  metadata jsonb NOT NULL DEFAULT '{}',
  prev_hash text NOT NULL,
  event_hash text NOT NULL
);

CREATE TABLE erasure_events (
  id uuid PRIMARY KEY,
  organization_id uuid NOT NULL,
  subject_id uuid NOT NULL,
  erased_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE outbox_messages (
  id uuid PRIMARY KEY,
  organization_id uuid NOT NULL,
  event_type text NOT NULL,
  payload jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  published_at timestamptz,
  attempts integer NOT NULL DEFAULT 0
);

CREATE TABLE idempotency_keys (
  organization_id uuid NOT NULL,
  key text NOT NULL,
  user_id uuid NOT NULL,
  request_hash text NOT NULL,
  status_code integer NOT NULL,
  response jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,
  PRIMARY KEY (organization_id, key)
);

CREATE TABLE workspaces (
  id uuid PRIMARY KEY,
  organization_id uuid NOT NULL REFERENCES organizations (id),
  attempt_id uuid NOT NULL REFERENCES attempts (id),
  provider_key text NOT NULL,
  external_id text,
  state text NOT NULL CHECK (state IN (
    'requested', 'provisioning', 'ready', 'running', 'stopping',
    'completed', 'failed', 'expired', 'destroying', 'destroyed'
  )),
  expires_at timestamptz,
  usage jsonb NOT NULL DEFAULT '{}',
  last_error text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE notifications (
  id uuid PRIMARY KEY,
  organization_id uuid NOT NULL,
  recipient text NOT NULL,
  channel text NOT NULL,
  template_key text NOT NULL,
  payload jsonb NOT NULL,
  state text NOT NULL CHECK (state IN ('pending', 'sent', 'failed')),
  created_at timestamptz NOT NULL DEFAULT now(),
  sent_at timestamptz
);

CREATE INDEX organization_memberships_org_idx ON organization_memberships (organization_id, created_at DESC);
CREATE INDEX candidates_org_email_idx ON candidates (organization_id, email) WHERE status <> 'deleted';
CREATE INDEX attempts_deadline_idx ON attempts (organization_id, state, server_deadline_at);
CREATE INDEX audit_events_org_time_idx ON audit_events (organization_id, occurred_at DESC);
CREATE INDEX outbox_unpublished_idx ON outbox_messages (created_at) WHERE published_at IS NULL;

CREATE OR REPLACE FUNCTION skillforge_freeze_published_challenge() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.state IN ('published', 'archived') THEN
    IF NEW.instructions_markdown IS DISTINCT FROM OLD.instructions_markdown
       OR NEW.configuration IS DISTINCT FROM OLD.configuration
       OR NEW.title IS DISTINCT FROM OLD.title
       OR NEW.type_key IS DISTINCT FROM OLD.type_key
       OR NEW.max_score IS DISTINCT FROM OLD.max_score
       OR NEW.difficulty IS DISTINCT FROM OLD.difficulty THEN
      RAISE EXCEPTION 'immutable challenge version content';
    END IF;
    IF NOT (NEW.state = OLD.state OR (OLD.state = 'published' AND NEW.state = 'archived')) THEN
      RAISE EXCEPTION 'immutable challenge version state';
    END IF;
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER challenge_versions_freeze
  BEFORE UPDATE ON challenge_versions
  FOR EACH ROW EXECUTE FUNCTION skillforge_freeze_published_challenge();

CREATE OR REPLACE FUNCTION skillforge_freeze_attempt_snapshot() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.snapshot IS DISTINCT FROM OLD.snapshot OR NEW.snapshot_digest IS DISTINCT FROM OLD.snapshot_digest THEN
    RAISE EXCEPTION 'attempt snapshot is immutable';
  END IF;
  IF NEW.server_deadline_at IS DISTINCT FROM OLD.server_deadline_at
     AND current_setting('app.candidate_scope', true) = 'on' THEN
    RAISE EXCEPTION 'deadline is server owned';
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER attempts_freeze_snapshot
  BEFORE UPDATE ON attempts
  FOR EACH ROW EXECUTE FUNCTION skillforge_freeze_attempt_snapshot();

CREATE OR REPLACE FUNCTION skillforge_staff_visible(org uuid) RETURNS boolean
LANGUAGE plpgsql STABLE AS $$
BEGIN
  RETURN skillforge_visible(org)
    AND current_setting('app.candidate_scope', true) IS DISTINCT FROM 'on';
EXCEPTION WHEN others THEN
  RETURN false;
END $$;

CREATE OR REPLACE FUNCTION skillforge_lookup_invitation(p_hash text)
RETURNS TABLE (
  id uuid,
  organization_id uuid,
  assignment_id uuid,
  expires_at timestamptz,
  used_at timestamptz,
  revoked_at timestamptz
)
LANGUAGE sql
SECURITY DEFINER
SET search_path = public
AS $$
  SELECT id, organization_id, assignment_id, expires_at, used_at, revoked_at
  FROM invitations
  WHERE token_hash = p_hash
$$;

REVOKE ALL ON FUNCTION skillforge_lookup_invitation(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION skillforge_lookup_invitation(text) TO skillforge_app;

-- Row level security. Users, sessions, permissions, and roles stay global
-- because authentication must resolve them before a tenant is selected.
DO $$
DECLARE
  tbl text;
BEGIN
  FOREACH tbl IN ARRAY ARRAY[
    'organization_memberships', 'membership_roles', 'teams', 'team_members',
    'job_positions', 'candidates', 'skills', 'tags', 'challenges', 'challenge_versions',
    'challenge_version_skills', 'challenge_version_tags', 'evaluation_criteria',
    'assessments', 'assessment_items', 'assessment_events', 'assignments', 'invitations',
    'attempts', 'attempt_items', 'submissions', 'evaluations', 'manual_reviews', 'reports',
    'workspaces', 'notifications', 'idempotency_keys', 'outbox_messages', 'erasure_events'
  ]
  LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', tbl);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', tbl);
    EXECUTE format(
      'CREATE POLICY %I ON %I USING (skillforge_visible(organization_id)) WITH CHECK (skillforge_visible(organization_id))',
      tbl || '_tenant', tbl
    );
  END LOOP;
END $$;

CREATE POLICY candidates_scope ON candidates
  USING (skillforge_visible(organization_id) AND skillforge_candidate_ok(id))
  WITH CHECK (skillforge_visible(organization_id) AND skillforge_candidate_ok(id));
DROP POLICY candidates_tenant ON candidates;

CREATE POLICY assignments_scope ON assignments
  USING (skillforge_visible(organization_id) AND skillforge_candidate_ok(candidate_id))
  WITH CHECK (skillforge_visible(organization_id) AND skillforge_candidate_ok(candidate_id));
DROP POLICY assignments_tenant ON assignments;

CREATE POLICY attempts_scope ON attempts
  USING (skillforge_visible(organization_id) AND skillforge_candidate_ok(candidate_id))
  WITH CHECK (skillforge_visible(organization_id) AND skillforge_candidate_ok(candidate_id));
DROP POLICY attempts_tenant ON attempts;

CREATE POLICY attempt_items_scope ON attempt_items
  USING (skillforge_visible(organization_id) AND skillforge_candidate_ok(candidate_id))
  WITH CHECK (skillforge_visible(organization_id) AND skillforge_candidate_ok(candidate_id));
DROP POLICY attempt_items_tenant ON attempt_items;

CREATE POLICY submissions_scope ON submissions
  USING (skillforge_visible(organization_id) AND skillforge_candidate_ok(candidate_id))
  WITH CHECK (skillforge_visible(organization_id) AND skillforge_candidate_ok(candidate_id));
DROP POLICY submissions_tenant ON submissions;

CREATE POLICY reports_scope ON reports
  USING (skillforge_visible(organization_id) AND skillforge_candidate_ok(candidate_id))
  WITH CHECK (skillforge_visible(organization_id) AND skillforge_candidate_ok(candidate_id));
DROP POLICY reports_tenant ON reports;

DO $$
DECLARE
  tbl text;
BEGIN
  FOREACH tbl IN ARRAY ARRAY[
    'membership_roles', 'teams', 'team_members', 'job_positions', 'skills', 'tags',
    'challenges', 'challenge_versions', 'challenge_version_skills', 'challenge_version_tags',
    'evaluation_criteria', 'assessments', 'assessment_items', 'assessment_events',
    'invitations', 'evaluations', 'manual_reviews', 'workspaces', 'notifications',
    'idempotency_keys', 'outbox_messages', 'erasure_events'
  ]
  LOOP
    EXECUTE format('DROP POLICY %I ON %I', tbl || '_tenant', tbl);
    EXECUTE format(
      'CREATE POLICY %I ON %I USING (skillforge_staff_visible(organization_id)) WITH CHECK (skillforge_staff_visible(organization_id))',
      tbl || '_staff', tbl
    );
  END LOOP;
END $$;

DROP POLICY idempotency_keys_staff ON idempotency_keys;
CREATE POLICY idempotency_keys_scope ON idempotency_keys
  USING (
    skillforge_visible(organization_id)
    AND user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
  )
  WITH CHECK (
    skillforge_visible(organization_id)
    AND user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
  );

DROP POLICY organization_memberships_tenant ON organization_memberships;
CREATE POLICY organization_memberships_scope ON organization_memberships
  USING (
    skillforge_staff_visible(organization_id)
    OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
  )
  WITH CHECK (skillforge_staff_visible(organization_id));

ALTER TABLE organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE organizations FORCE ROW LEVEL SECURITY;
CREATE POLICY organizations_scope ON organizations
  USING (
    current_setting('app.platform_admin', true) = 'on'
    OR (
      id = NULLIF(current_setting('app.current_organization_id', true), '')::uuid
      AND current_setting('app.candidate_scope', true) IS DISTINCT FROM 'on'
    )
  )
  WITH CHECK (
    current_setting('app.platform_admin', true) = 'on'
    OR (
      id = NULLIF(current_setting('app.current_organization_id', true), '')::uuid
      AND current_setting('app.candidate_scope', true) IS DISTINCT FROM 'on'
    )
  );

ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_events FORCE ROW LEVEL SECURITY;
CREATE POLICY audit_events_scope ON audit_events
  USING (
    (organization_id IS NULL AND current_setting('app.platform_admin', true) = 'on')
    OR skillforge_staff_visible(organization_id)
  )
  WITH CHECK (
    (organization_id IS NULL AND current_setting('app.platform_admin', true) = 'on')
    OR skillforge_staff_visible(organization_id)
  );


GRANT USAGE ON SCHEMA public TO skillforge_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO skillforge_app;
REVOKE UPDATE, DELETE ON audit_events FROM skillforge_app;
REVOKE UPDATE, DELETE ON erasure_events FROM skillforge_app;

