"""Erasure markers readable for reconciliation with the external erasure ledger (issue #248)."""

from alembic import op

revision = "0027_erasure_reconciliation"
down_revision = "0026_erasure_by_candidate_id"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        -- Every organization's erasure markers, for comparison with the erasure ledger kept outside this database's
        -- backup and restore boundary. Ids and times only: erasure_events holds no personal data.
        CREATE FUNCTION skillforge_erasure_markers()
        RETURNS TABLE (organization_id uuid, subject_id uuid, erased_at timestamptz)
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public
        AS $$
          SELECT organization_id, subject_id, erased_at FROM erasure_events
        $$;
        REVOKE ALL ON FUNCTION skillforge_erasure_markers() FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION skillforge_erasure_markers() TO skillforge_app;
        """
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS skillforge_erasure_markers();")
