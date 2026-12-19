"""Organization-scoped challenge categories."""

from alembic import op

revision = "0009_categories"
down_revision = "0008_eval_orch"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE challenge_categories (
          id uuid PRIMARY KEY,
          organization_id uuid NOT NULL REFERENCES organizations (id),
          name text NOT NULL,
          parent_id uuid REFERENCES challenge_categories (id),
          created_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (organization_id, name)
        );
        CREATE INDEX challenge_categories_org_idx ON challenge_categories (organization_id, name);
        ALTER TABLE challenge_categories ENABLE ROW LEVEL SECURITY;
        ALTER TABLE challenge_categories FORCE ROW LEVEL SECURITY;
        CREATE POLICY challenge_categories_staff ON challenge_categories
          USING (skillforge_staff_visible(organization_id))
          WITH CHECK (skillforge_staff_visible(organization_id));
        GRANT SELECT, INSERT, UPDATE, DELETE ON challenge_categories TO skillforge_app;

        ALTER TABLE challenges
          ADD COLUMN category_id uuid REFERENCES challenge_categories (id);
        CREATE INDEX challenges_category_idx ON challenges (category_id);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE challenges DROP COLUMN IF EXISTS category_id;
        DROP TABLE IF EXISTS challenge_categories;
        """
    )
