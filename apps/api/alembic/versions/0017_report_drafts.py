"""Hide draft reports from candidate sessions."""

from alembic import op

revision = "0017_report_drafts"
down_revision = "0016_evaluation_outbox"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DROP POLICY IF EXISTS reports_scope ON reports;
        CREATE POLICY reports_scope ON reports
          USING (
            skillforge_visible(organization_id)
            AND (
              current_setting('app.candidate_scope', true) IS DISTINCT FROM 'on'
              OR (skillforge_candidate_ok(candidate_id) AND state = 'published')
            )
          )
          WITH CHECK (skillforge_staff_visible(organization_id));
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP POLICY IF EXISTS reports_scope ON reports;
        CREATE POLICY reports_scope ON reports
          USING (skillforge_visible(organization_id) AND skillforge_candidate_ok(candidate_id))
          WITH CHECK (skillforge_visible(organization_id) AND skillforge_candidate_ok(candidate_id));
        """
    )
