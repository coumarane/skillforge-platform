"""Candidate deletion: worker queue with backoff, retention lookup, and erasure of protected residue."""

from alembic import op

revision = "0021_candidate_deletion"
down_revision = "0020_follow_up_notes"
branch_labels = None
depends_on = None


# The earlier synchronous delete recorded one erasure per call, so a repeated call left duplicates.
# Keep the first erasure of each subject; later rows carry no extra information.
COLLAPSE_DUPLICATE_ERASURES = """
DELETE FROM erasure_events AS later
USING erasure_events AS earlier
WHERE later.organization_id = earlier.organization_id
  AND later.subject_id = earlier.subject_id
  AND (later.erased_at, later.id) > (earlier.erased_at, earlier.id);
"""


def upgrade() -> None:
    op.execute(COLLAPSE_DUPLICATE_ERASURES)
    op.execute(
        """
        CREATE UNIQUE INDEX erasure_events_subject_uidx
          ON erasure_events (organization_id, subject_id);
        -- Retry backoff for the deletion queue. Other outbox consumers ignore it.
        ALTER TABLE outbox_messages ADD COLUMN available_at timestamptz NOT NULL DEFAULT now();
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
            AND available_at <= now()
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

        -- Follow-up notes are insert-only and idempotency rows are visible only to their creator, so the worker
        -- cannot reach them. This function removes both, only for a candidate already marked deleted in the
        -- current organization.
        CREATE FUNCTION skillforge_erase_candidate_residue(p_candidate uuid, p_email text)
        RETURNS integer
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = public
        AS $$
        DECLARE
          org uuid := NULLIF(current_setting('app.current_organization_id', true), '')::uuid;
          removed integer := 0;
          n integer;
        BEGIN
          IF org IS NULL OR NOT EXISTS (
            SELECT 1 FROM candidates WHERE id = p_candidate AND organization_id = org AND status = 'deleted'
          ) THEN
            RAISE EXCEPTION 'candidate % is not deleted in the current organization', p_candidate;
          END IF;
          DELETE FROM attempt_follow_up_notes AS note
          USING attempts AS attempt
          WHERE note.attempt_id = attempt.id
            AND attempt.candidate_id = p_candidate
            AND attempt.organization_id = org;
          GET DIAGNOSTICS n = ROW_COUNT;
          removed := removed + n;
          DELETE FROM idempotency_keys
          WHERE organization_id = org
            AND (
              response::text LIKE '%' || p_candidate::text || '%'
              OR (p_email IS NOT NULL AND position(lower(p_email) IN lower(response::text)) > 0)
              -- An invitation response names the assignment and carries the one-time token.
              OR EXISTS (
                SELECT 1 FROM assignments AS assignment
                WHERE assignment.candidate_id = p_candidate
                  AND assignment.organization_id = org
                  AND position(assignment.id::text IN response::text) > 0
              )
            );
          GET DIAGNOSTICS n = ROW_COUNT;
          RETURN removed + n;
        END $$;
        REVOKE ALL ON FUNCTION skillforge_erase_candidate_residue(uuid, text) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION skillforge_erase_candidate_residue(uuid, text) TO skillforge_app;
        """
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS skillforge_erase_candidate_residue(uuid, text);")
    op.execute("DROP FUNCTION IF EXISTS skillforge_due_retention_candidates();")
    op.execute("ALTER TABLE outbox_messages DROP COLUMN IF EXISTS available_at;")
    op.execute("DROP FUNCTION IF EXISTS skillforge_unpublished_deletions();")
    op.execute("DROP INDEX IF EXISTS erasure_events_subject_uidx;")
