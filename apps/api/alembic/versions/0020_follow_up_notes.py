"""Store interviewer follow-up notes separately from official scores."""

from alembic import op

revision = "0020_follow_up_notes"
down_revision = "0019_report_mail"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE attempt_follow_up_notes (
          id uuid PRIMARY KEY,
          organization_id uuid NOT NULL REFERENCES organizations (id),
          attempt_id uuid NOT NULL REFERENCES attempts (id),
          author_user_id uuid NOT NULL REFERENCES users (id),
          body text NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          CHECK (char_length(body) BETWEEN 1 AND 4000)
        );
        CREATE INDEX attempt_follow_up_notes_attempt_idx
          ON attempt_follow_up_notes (attempt_id, created_at, id);
        CREATE INDEX attempt_follow_up_notes_org_idx ON attempt_follow_up_notes (organization_id);
        ALTER TABLE attempt_follow_up_notes ENABLE ROW LEVEL SECURITY;
        ALTER TABLE attempt_follow_up_notes FORCE ROW LEVEL SECURITY;
        CREATE POLICY attempt_follow_up_notes_staff ON attempt_follow_up_notes
          USING (skillforge_staff_visible(organization_id))
          WITH CHECK (skillforge_staff_visible(organization_id));
        GRANT SELECT, INSERT ON attempt_follow_up_notes TO skillforge_app;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS attempt_follow_up_notes;")
