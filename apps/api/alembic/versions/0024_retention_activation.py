"""Automatic retention deletion is activated per organization (issue #232).

Owner decision 2026-12-20: no organization is swept until an administrator turns automatic deletion on and gives a
period in the same request. The unapproved 180-day default is removed; stored periods are kept but inert.
"""

from alembic import op

revision = "0024_retention_activation"
down_revision = "0023_outbox_retry"
branch_labels = None
depends_on = None

DUE_RETENTION_CANDIDATES = """
        CREATE OR REPLACE FUNCTION skillforge_due_retention_candidates()
        RETURNS TABLE (id uuid, organization_id uuid)
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = public
        AS $$
          SELECT c.id, c.organization_id
          FROM candidates c
          JOIN organizations o ON o.id = c.organization_id
          WHERE c.legal_hold = false
            AND o.retention_auto_delete
            AND o.retention_days IS NOT NULL
            AND c.status NOT IN ('deleted', 'deletion_pending')
            AND (
              (c.retention_delete_at IS NOT NULL AND c.retention_delete_at < now())
              OR (
                -- Privacy design section 5: retention runs from the end of the candidate's assessment events.
                -- A candidate never assigned to an event has no retention start and is not swept.
                c.retention_delete_at IS NULL
                AND EXISTS (SELECT 1 FROM assignments a WHERE a.candidate_id = c.id)
                AND NOT EXISTS (
                  SELECT 1
                  FROM assignments a
                  JOIN assessment_events e ON e.id = a.event_id
                  WHERE a.candidate_id = c.id
                    AND e.window_end > now()
                )
                AND (
                  SELECT max(e.window_end)
                  FROM assignments a
                  JOIN assessment_events e ON e.id = a.event_id
                  WHERE a.candidate_id = c.id
                ) + make_interval(days => o.retention_days) < now()
              )
            )
          ORDER BY c.created_at
          LIMIT 50
        $$;
        REVOKE ALL ON FUNCTION skillforge_due_retention_candidates() FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION skillforge_due_retention_candidates() TO skillforge_app;
"""

PREVIOUS_DUE_RETENTION_CANDIDATES = """
        CREATE OR REPLACE FUNCTION skillforge_due_retention_candidates()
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
                -- Privacy design section 5: retention runs from the end of the candidate's assessment events.
                -- A candidate never assigned to an event has no retention start and is not swept.
                c.retention_delete_at IS NULL
                AND EXISTS (SELECT 1 FROM assignments a WHERE a.candidate_id = c.id)
                AND NOT EXISTS (
                  SELECT 1
                  FROM assignments a
                  JOIN assessment_events e ON e.id = a.event_id
                  WHERE a.candidate_id = c.id
                    AND e.window_end > now()
                )
                AND (
                  SELECT max(e.window_end)
                  FROM assignments a
                  JOIN assessment_events e ON e.id = a.event_id
                  WHERE a.candidate_id = c.id
                ) + make_interval(days => o.retention_days) < now()
              )
            )
          ORDER BY c.created_at
          LIMIT 50
        $$;
        REVOKE ALL ON FUNCTION skillforge_due_retention_candidates() FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION skillforge_due_retention_candidates() TO skillforge_app;
"""


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE organizations
          ADD COLUMN retention_auto_delete boolean NOT NULL DEFAULT false,
          ALTER COLUMN retention_days DROP DEFAULT,
          ALTER COLUMN retention_days DROP NOT NULL,
          ADD CONSTRAINT organizations_retention_period_when_active
            CHECK (NOT retention_auto_delete OR retention_days IS NOT NULL),
          ADD CONSTRAINT organizations_retention_days_range
            CHECK (retention_days IS NULL OR retention_days BETWEEN 1 AND 3650);
        """
    )
    op.execute(DUE_RETENTION_CANDIDATES)


def downgrade() -> None:
    op.execute(PREVIOUS_DUE_RETENTION_CANDIDATES)
    op.execute(
        """
        ALTER TABLE organizations
          DROP CONSTRAINT organizations_retention_days_range,
          DROP CONSTRAINT organizations_retention_period_when_active,
          DROP COLUMN retention_auto_delete;
        UPDATE organizations SET retention_days = 180 WHERE retention_days IS NULL;
        ALTER TABLE organizations
          ALTER COLUMN retention_days SET NOT NULL,
          ALTER COLUMN retention_days SET DEFAULT 180;
        """
    )
