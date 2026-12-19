"""Break-glass grants and organization-scoped elevated reads."""

from alembic import op

revision = "0008_break_glass"
down_revision = "0007_audit_chain"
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
          created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX break_glass_grants_user_org_idx
          ON break_glass_grants (user_id, organization_id, expires_at DESC);

        ALTER TABLE break_glass_grants ENABLE ROW LEVEL SECURITY;
        ALTER TABLE break_glass_grants FORCE ROW LEVEL SECURITY;
        CREATE POLICY break_glass_grants_scope ON break_glass_grants
          USING (
            user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
            OR current_setting('app.platform_admin', true) = 'on'
          )
          WITH CHECK (
            user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
            AND current_setting('app.platform_admin', true) = 'on'
          );
        GRANT SELECT, INSERT, UPDATE ON break_glass_grants TO skillforge_app;
        REVOKE DELETE ON break_glass_grants FROM skillforge_app;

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
    raise RuntimeError("downgrade of 0008_break_glass is irreversible")
