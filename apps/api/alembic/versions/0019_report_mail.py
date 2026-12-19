"""Lookup unpublished report-published mail without exposing other tenants to the app role."""

from alembic import op

revision = "0019_report_mail"
down_revision = "0018_challenge_prerequisites"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION skillforge_unpublished_report_mail()
        RETURNS TABLE (id uuid, organization_id uuid, payload jsonb)
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = public
        AS $$
          SELECT id, organization_id, payload
          FROM outbox_messages
          WHERE event_type = 'notification.report_published' AND published_at IS NULL
          ORDER BY created_at
          LIMIT 50
        $$;
        REVOKE ALL ON FUNCTION skillforge_unpublished_report_mail() FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION skillforge_unpublished_report_mail() TO skillforge_app;
        """
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS skillforge_unpublished_report_mail();")
