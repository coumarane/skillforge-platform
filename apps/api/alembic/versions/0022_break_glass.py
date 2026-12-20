"""Break-glass grants, organization-scoped elevated reads, and MFA-bound platform sessions."""

from alembic import op

revision = "0022_break_glass"
down_revision = "0021_candidate_deletion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE break_glass_grants (
          id uuid PRIMARY KEY,
          user_id uuid NOT NULL REFERENCES users (id),
          organization_id uuid NOT NULL REFERENCES organizations (id),
          reason text NOT NULL,
          expires_at timestamptz NOT NULL,
          revoked_at timestamptz,
          created_at timestamptz NOT NULL DEFAULT now(),
          CONSTRAINT break_glass_grants_reason_length CHECK (char_length(reason) BETWEEN 8 AND 500),
          CONSTRAINT break_glass_grants_window CHECK (
            expires_at > created_at AND expires_at <= created_at + interval '60 minutes'
          )
        );
        CREATE INDEX break_glass_grants_user_org_idx
          ON break_glass_grants (user_id, organization_id, expires_at DESC);

        ALTER TABLE break_glass_grants ENABLE ROW LEVEL SECURITY;
        ALTER TABLE break_glass_grants FORCE ROW LEVEL SECURITY;
        CREATE POLICY break_glass_grants_read ON break_glass_grants FOR SELECT
          USING (
            user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
            OR current_setting('app.platform_admin', true) = 'on'
          );
        -- A platform administrator opens a grant only for themselves.
        CREATE POLICY break_glass_grants_open ON break_glass_grants FOR INSERT
          WITH CHECK (
            user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
            AND current_setting('app.platform_admin', true) = 'on'
          );
        -- Any platform administrator can end a grant early, including another administrator's.
        CREATE POLICY break_glass_grants_revoke ON break_glass_grants FOR UPDATE
          USING (current_setting('app.platform_admin', true) = 'on')
          WITH CHECK (current_setting('app.platform_admin', true) = 'on');
        -- A grant can be revoked, never extended, re-pointed or un-revoked.
        GRANT SELECT, INSERT ON break_glass_grants TO skillforge_app;
        GRANT UPDATE (revoked_at) ON break_glass_grants TO skillforge_app;
        REVOKE DELETE ON break_glass_grants FROM skillforge_app;
        CREATE FUNCTION skillforge_break_glass_revoke_only() RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = public
        AS $$
        BEGIN
          IF OLD.revoked_at IS NOT NULL OR NEW.revoked_at IS NULL THEN
            RAISE EXCEPTION 'a break-glass grant can only be revoked once';
          END IF;
          RETURN NEW;
        END $$;
        CREATE TRIGGER break_glass_grants_revoke_only
          BEFORE UPDATE ON break_glass_grants
          FOR EACH ROW EXECUTE FUNCTION skillforge_break_glass_revoke_only();

        -- Set at sign-in from the ID token's amr claim. Platform permissions require it.
        ALTER TABLE sessions ADD COLUMN mfa boolean NOT NULL DEFAULT false;

        CREATE FUNCTION skillforge_lookup_attempt_organization(p_attempt_id uuid)
        RETURNS uuid
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = public
        AS $$
          SELECT organization_id
          FROM attempts
          WHERE id = p_attempt_id
            AND current_setting('app.platform_admin', true) = 'on'
        $$;
        REVOKE ALL ON FUNCTION skillforge_lookup_attempt_organization(uuid) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION skillforge_lookup_attempt_organization(uuid) TO skillforge_app;

        DROP POLICY submissions_scope ON submissions;
        CREATE POLICY submissions_scope ON submissions
          USING (
            skillforge_visible(organization_id)
            AND skillforge_candidate_ok(candidate_id)
            AND (
              current_setting('app.platform_admin', true) IS DISTINCT FROM 'on'
              OR current_setting('app.break_glass', true) = 'on'
              OR EXISTS (
                SELECT 1 FROM organization_memberships AS membership
                WHERE membership.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                  AND membership.organization_id = submissions.organization_id
                  AND membership.status = 'active'
              )
            )
          )
          WITH CHECK (skillforge_visible(organization_id) AND skillforge_candidate_ok(candidate_id));

        DROP POLICY attempts_scope ON attempts;
        CREATE POLICY attempts_scope ON attempts
          USING (
            skillforge_visible(organization_id)
            AND skillforge_candidate_ok(candidate_id)
            AND (
              current_setting('app.platform_admin', true) IS DISTINCT FROM 'on'
              OR current_setting('app.break_glass', true) = 'on'
              OR EXISTS (
                SELECT 1 FROM organization_memberships AS membership
                WHERE membership.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                  AND membership.organization_id = attempts.organization_id
                  AND membership.status = 'active'
              )
            )
          )
          WITH CHECK (skillforge_visible(organization_id) AND skillforge_candidate_ok(candidate_id));
        """
    )


def downgrade() -> None:
    raise RuntimeError("downgrade of 0022_break_glass is irreversible")
