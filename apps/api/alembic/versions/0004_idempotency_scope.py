"""Allow a candidate session to store its own idempotency keys."""

from alembic import op

revision = "0004_idempotency_scope"
down_revision = "0003_staff_memberships"
branch_labels = None
depends_on = None

POLICY = """
CREATE POLICY idempotency_keys_scope ON idempotency_keys
  USING (
    skillforge_visible(organization_id)
    AND user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
  )
  WITH CHECK (
    skillforge_visible(organization_id)
    AND user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
  )
"""


def upgrade() -> None:
    op.execute("DROP POLICY IF EXISTS idempotency_keys_staff ON idempotency_keys")
    op.execute("DROP POLICY IF EXISTS idempotency_keys_scope ON idempotency_keys")
    op.execute(POLICY)


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS idempotency_keys_scope ON idempotency_keys")
    op.execute(
        """
        CREATE POLICY idempotency_keys_staff ON idempotency_keys
          USING (skillforge_staff_visible(organization_id))
          WITH CHECK (skillforge_staff_visible(organization_id))
        """
    )
