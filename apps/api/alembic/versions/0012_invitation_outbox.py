"""Lookup unpublished invitation mail without exposing other tenants to the app role."""

from alembic import op

revision = "0012_invitation_outbox"
down_revision = "0011_challenge_assets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION skillforge_unpublished_invitation_mail()
        RETURNS TABLE (id uuid, organization_id uuid, payload jsonb)
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = public
        AS $$
          SELECT id, organization_id, payload
          FROM outbox_messages
          WHERE event_type = 'notification.invitation' AND published_at IS NULL
          ORDER BY created_at
          LIMIT 50
        $$;
        REVOKE ALL ON FUNCTION skillforge_unpublished_invitation_mail() FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION skillforge_unpublished_invitation_mail() TO skillforge_app;
        """
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS skillforge_unpublished_invitation_mail();")
