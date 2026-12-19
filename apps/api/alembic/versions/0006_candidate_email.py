"""Unique live candidate email per organization."""

from alembic import op

revision = "0006_candidate_email"
down_revision = "0005_member_invites"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP INDEX IF EXISTS candidates_org_email_idx")
    op.execute(
        """
        CREATE UNIQUE INDEX candidates_org_email_idx
          ON candidates (organization_id, email)
          WHERE status <> 'deleted' AND email IS NOT NULL
        """
    )


def downgrade() -> None:
    raise RuntimeError("downgrade of 0006_candidate_email is irreversible")
