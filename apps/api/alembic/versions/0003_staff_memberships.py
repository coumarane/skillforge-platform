"""List the signed-in user's own staff memberships across organizations.

RLS limits organizations and membership_roles to the active organization, which is
right for every tenant query but makes the organization picker impossible. This
SECURITY DEFINER function returns only the rows of app.current_user_id, only active
memberships in active organizations, and only staff roles (candidate is excluded),
so it widens nothing beyond what the user may choose from.
"""

from alembic import op

revision = "0003_staff_memberships"
down_revision = "0002_oidc_login_requests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION skillforge_staff_memberships()
        RETURNS TABLE (organization_id uuid, slug text, name text, roles text[])
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public
        AS $$
          SELECT o.id, o.slug, o.name, array_agg(r.key ORDER BY r.key)
          FROM organization_memberships m
          JOIN organizations o ON o.id = m.organization_id AND o.status = 'active'
          JOIN membership_roles mr ON mr.membership_id = m.id AND mr.organization_id = m.organization_id
          JOIN roles r ON r.id = mr.role_id AND r.key <> 'candidate'
          WHERE m.user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
            AND m.status = 'active'
          GROUP BY o.id, o.slug, o.name
          ORDER BY o.name, o.id
        $$;
        REVOKE ALL ON FUNCTION skillforge_staff_memberships() FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION skillforge_staff_memberships() TO skillforge_app;
        """
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION skillforge_staff_memberships()")
