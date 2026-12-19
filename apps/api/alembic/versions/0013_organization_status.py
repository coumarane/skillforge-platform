"""Let a session learn whether its organization is still active."""

from alembic import op

revision = "0013_organization_status"
down_revision = "0012_invitation_outbox"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION skillforge_organization_status(p_id uuid)
        RETURNS text
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public
        AS $$
          SELECT status FROM organizations WHERE id = p_id
        $$;
        REVOKE ALL ON FUNCTION skillforge_organization_status(uuid) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION skillforge_organization_status(uuid) TO skillforge_app;
        """
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS skillforge_organization_status(uuid);")
