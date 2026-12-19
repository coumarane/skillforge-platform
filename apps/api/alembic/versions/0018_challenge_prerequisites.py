"""Record challenge-version prerequisites with tenant isolation and a published freeze."""

from alembic import op

revision = "0018_challenge_prerequisites"
down_revision = "0017_report_drafts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE challenge_prerequisites (
          challenge_version_id uuid NOT NULL REFERENCES challenge_versions (id),
          prerequisite_version_id uuid NOT NULL REFERENCES challenge_versions (id),
          organization_id uuid NOT NULL REFERENCES organizations (id),
          created_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY (challenge_version_id, prerequisite_version_id),
          CHECK (challenge_version_id <> prerequisite_version_id)
        );
        CREATE INDEX challenge_prerequisites_version_idx ON challenge_prerequisites (challenge_version_id);
        CREATE INDEX challenge_prerequisites_prereq_idx ON challenge_prerequisites (prerequisite_version_id);
        CREATE INDEX challenge_prerequisites_org_idx ON challenge_prerequisites (organization_id);
        ALTER TABLE challenge_prerequisites ENABLE ROW LEVEL SECURITY;
        ALTER TABLE challenge_prerequisites FORCE ROW LEVEL SECURITY;
        CREATE POLICY challenge_prerequisites_staff ON challenge_prerequisites
          USING (skillforge_staff_visible(organization_id))
          WITH CHECK (skillforge_staff_visible(organization_id));
        GRANT SELECT, INSERT, UPDATE, DELETE ON challenge_prerequisites TO skillforge_app;

        CREATE FUNCTION skillforge_freeze_published_prerequisites() RETURNS trigger
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = public
        AS $$
        DECLARE
          version_state text;
          version_id uuid;
        BEGIN
          version_id := COALESCE(NEW.challenge_version_id, OLD.challenge_version_id);
          SELECT state INTO version_state FROM challenge_versions WHERE id = version_id;
          IF version_state IN ('published', 'archived') THEN
            RAISE EXCEPTION 'immutable challenge version prerequisites';
          END IF;
          IF TG_OP = 'DELETE' THEN
            RETURN OLD;
          END IF;
          RETURN NEW;
        END $$;

        CREATE TRIGGER challenge_prerequisites_freeze
          BEFORE INSERT OR UPDATE OR DELETE ON challenge_prerequisites
          FOR EACH ROW EXECUTE FUNCTION skillforge_freeze_published_prerequisites();
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TRIGGER IF EXISTS challenge_prerequisites_freeze ON challenge_prerequisites;
        DROP FUNCTION IF EXISTS skillforge_freeze_published_prerequisites();
        DROP TABLE IF EXISTS challenge_prerequisites;
        """
    )
