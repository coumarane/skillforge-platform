"""Erasure follows immutable candidate ids, never an email supplied by the caller (issue #247).

Notifications carry the candidate id they were sent for, tied to the same organization. Existing rows are linked
through ids already stored with them (the invitation's assignment, the published report), never by email. The
residue function no longer takes an email: it reads the addresses from the candidate's own rows after checking
that the candidate is pending deletion in the current organization.
"""

from alembic import op

revision = "0026_erasure_by_candidate_id"
down_revision = "0025_platform_session_limits"
branch_labels = None
depends_on = None


# Links existing notifications to their candidate through ids stored with them, never through the address.
BACKFILL = """
-- Invitation mail: the outbox message names the notification and the assignment.
UPDATE notifications AS n
SET candidate_id = a.candidate_id
FROM outbox_messages AS o
JOIN assignments AS a ON o.payload ->> 'assignmentId' = a.id::text
WHERE n.template_key = 'invitation'
  AND n.candidate_id IS NULL
  AND o.event_type = 'notification.invitation'
  AND o.payload ->> 'notificationId' = n.id::text
  AND a.organization_id = n.organization_id;
-- Report mail: the notification names the report.
UPDATE notifications AS n
SET candidate_id = r.candidate_id
FROM reports AS r
WHERE n.template_key = 'report_published'
  AND n.candidate_id IS NULL
  AND n.payload ->> 'reportId' = r.id::text
  AND r.organization_id = n.organization_id;

"""

RESIDUE_FUNCTION = """
CREATE FUNCTION skillforge_erase_candidate_residue(p_candidate uuid)
RETURNS integer
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  org uuid := NULLIF(current_setting('app.current_organization_id', true), '')::uuid;
  addresses text[];
  removed integer := 0;
  n integer;
BEGIN
  -- Ownership: the candidate exists in the caller's organization, deletion was requested, and no hold applies.
  -- The row lock serializes this with any other deletion of the same candidate.
  PERFORM 1 FROM candidates
  WHERE id = p_candidate AND organization_id = org AND status = 'deletion_pending' AND NOT legal_hold
  FOR UPDATE;
  IF org IS NULL OR NOT FOUND THEN
    RAISE EXCEPTION 'candidate % is not pending deletion in the current organization', p_candidate;
  END IF;
  -- The addresses this candidate has held: the current one and every address mail was sent to for this candidate
  -- id. An address that another live candidate of the organization still uses is left out, so that candidate's
  -- cached responses stay.
  SELECT coalesce(array_agg(DISTINCT lower(address)), '{}') INTO addresses
  FROM (
    SELECT email AS address FROM candidates WHERE id = p_candidate AND organization_id = org
    UNION
    SELECT recipient FROM notifications WHERE candidate_id = p_candidate AND organization_id = org
  ) AS held
  WHERE address IS NOT NULL
    AND address <> 'erased'
    AND NOT EXISTS (
      SELECT 1 FROM candidates AS other
      WHERE other.organization_id = org
        AND other.id <> p_candidate
        AND other.status NOT IN ('deleted', 'deletion_pending')
        AND lower(other.email) = lower(held.address)
    );
  DELETE FROM attempt_follow_up_notes AS note
  USING attempts AS attempt
  WHERE note.attempt_id = attempt.id
    AND attempt.candidate_id = p_candidate
    AND attempt.organization_id = org;
  GET DIAGNOSTICS n = ROW_COUNT;
  removed := removed + n;
  DELETE FROM idempotency_keys AS cached
  WHERE cached.organization_id = org
    AND (
      position(p_candidate::text IN cached.response::text) > 0
      -- An invitation response names the assignment and carries the one-time token.
      OR EXISTS (
        SELECT 1 FROM assignments AS assignment
        WHERE assignment.candidate_id = p_candidate
          AND assignment.organization_id = org
          AND position(assignment.id::text IN cached.response::text) > 0
      )
      -- A failed batch row names only the address.
      OR EXISTS (SELECT 1 FROM unnest(addresses) AS address WHERE position(address IN lower(cached.response::text)) > 0)
    );
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN removed + n;
END $$;
REVOKE ALL ON FUNCTION skillforge_erase_candidate_residue(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION skillforge_erase_candidate_residue(uuid) TO skillforge_app;
"""


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE candidates ADD CONSTRAINT candidates_organization_id_key UNIQUE (organization_id, id);
        ALTER TABLE notifications ADD COLUMN candidate_id uuid;
        -- Composite key: a notification can only name a candidate of its own organization.
        ALTER TABLE notifications
          ADD CONSTRAINT notifications_candidate_fk
          FOREIGN KEY (organization_id, candidate_id) REFERENCES candidates (organization_id, id);
        CREATE INDEX notifications_candidate_idx ON notifications (candidate_id) WHERE candidate_id IS NOT NULL;

        DROP FUNCTION skillforge_erase_candidate_residue(uuid, text);
        """
    )
    op.execute(BACKFILL)
    op.execute(RESIDUE_FUNCTION)


def downgrade() -> None:
    raise RuntimeError("downgrade of 0026_erasure_by_candidate_id is irreversible: the email-trusting function is not restored")
