"""Let the worker list unpublished evaluation outbox rows without a tenant session."""

from alembic import op

revision = "0016_evaluation_outbox"
down_revision = "0015_attempt_expiry"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE outbox_messages
          ADD COLUMN dead_lettered_at timestamptz;
        CREATE FUNCTION skillforge_unpublished_evaluations()
        RETURNS TABLE (id uuid, organization_id uuid, payload jsonb, attempts integer)
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = public
        AS $$
          SELECT id, organization_id, payload, attempts
          FROM outbox_messages
          WHERE event_type = 'evaluation.requested'
            AND published_at IS NULL
            AND dead_lettered_at IS NULL
          ORDER BY created_at
          LIMIT 50
        $$;
        REVOKE ALL ON FUNCTION skillforge_unpublished_evaluations() FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION skillforge_unpublished_evaluations() TO skillforge_app;
        """
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS skillforge_unpublished_evaluations();")
    op.execute("ALTER TABLE outbox_messages DROP COLUMN IF EXISTS dead_lettered_at;")
