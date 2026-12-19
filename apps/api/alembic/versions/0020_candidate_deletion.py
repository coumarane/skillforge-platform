"""Let the worker list pending deletions and due retention rows without a tenant session."""

from alembic import op

revision = "0020_candidate_deletion"
down_revision = "0019_report_mail"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE UNIQUE INDEX erasure_events_subject_uidx
          ON erasure_events (organization_id, subject_id);
        CREATE FUNCTION skillforge_unpublished_deletions()
        RETURNS TABLE (id uuid, organization_id uuid, payload jsonb, attempts integer)
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = public
        AS $$
          SELECT id, organization_id, payload, attempts
          FROM outbox_messages
          WHERE event_type = 'candidate.deletion_requested'
            AND published_at IS NULL
            AND dead_lettered_at IS NULL
          ORDER BY created_at
          LIMIT 50
        $$;
        REVOKE ALL ON FUNCTION skillforge_unpublished_deletions() FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION skillforge_unpublished_deletions() TO skillforge_app;
        CREATE FUNCTION skillforge_due_retention_candidates()
        RETURNS TABLE (id uuid, organization_id uuid)
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = public
        AS $$
          SELECT c.id, c.organization_id
          FROM candidates c
          JOIN organizations o ON o.id = c.organization_id
          WHERE c.legal_hold = false
            AND c.status NOT IN ('deleted', 'deletion_pending')
            AND (
              (c.retention_delete_at IS NOT NULL AND c.retention_delete_at < now())
              OR (
                c.retention_delete_at IS NULL
                AND NOT EXISTS (
                  SELECT 1
                  FROM assignments a
                  JOIN assessment_events e ON e.id = a.event_id
                  WHERE a.candidate_id = c.id
                    AND e.window_end > now()
                )
                AND COALESCE(
                  (
                    SELECT max(e.window_end)
                    FROM assignments a
                    JOIN assessment_events e ON e.id = a.event_id
                    WHERE a.candidate_id = c.id
                  ),
                  c.created_at
                ) + make_interval(days => o.retention_days) < now()
              )
            )
          ORDER BY c.created_at
          LIMIT 50
        $$;
        REVOKE ALL ON FUNCTION skillforge_due_retention_candidates() FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION skillforge_due_retention_candidates() TO skillforge_app;
        """
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS skillforge_due_retention_candidates();")
    op.execute("DROP FUNCTION IF EXISTS skillforge_unpublished_deletions();")
    op.execute("DROP INDEX IF EXISTS erasure_events_subject_uidx;")
