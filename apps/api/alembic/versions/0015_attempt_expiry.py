"""Let the worker list due in-progress attempts without a tenant session."""

from alembic import op

revision = "0015_attempt_expiry"
down_revision = "0014_assessment_items"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION skillforge_due_attempts()
        RETURNS TABLE (id uuid, organization_id uuid, assignment_id uuid)
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = public
        AS $$
          SELECT id, organization_id, assignment_id
          FROM attempts
          WHERE state = 'in_progress' AND server_deadline_at < now()
          ORDER BY server_deadline_at
          LIMIT 100
        $$;
        REVOKE ALL ON FUNCTION skillforge_due_attempts() FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION skillforge_due_attempts() TO skillforge_app;
        """
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS skillforge_due_attempts();")
