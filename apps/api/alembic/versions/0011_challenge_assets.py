"""Challenge asset metadata, tenant policies, and published-version freeze."""

from alembic import op

revision = "0011_challenge_assets"
down_revision = "0010_criteria_freeze"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE challenge_assets (
          id uuid PRIMARY KEY,
          challenge_version_id uuid NOT NULL REFERENCES challenge_versions (id),
          organization_id uuid NOT NULL REFERENCES organizations (id),
          visibility text NOT NULL CHECK (visibility IN ('public', 'confidential')),
          kind text NOT NULL CHECK (kind IN ('starter', 'resource', 'setup', 'test', 'policy', 'solution')),
          bucket text NOT NULL,
          object_key text NOT NULL,
          checksum_sha256 text NOT NULL,
          media_type text NOT NULL,
          byte_size integer NOT NULL CHECK (byte_size > 0),
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (bucket, object_key),
          CHECK (
            kind NOT IN ('test', 'policy', 'solution')
            OR visibility = 'confidential'
          )
        );
        CREATE INDEX challenge_assets_version_idx ON challenge_assets (challenge_version_id);
        CREATE INDEX challenge_assets_org_idx ON challenge_assets (organization_id);
        ALTER TABLE challenge_assets ENABLE ROW LEVEL SECURITY;
        ALTER TABLE challenge_assets FORCE ROW LEVEL SECURITY;
        CREATE POLICY challenge_assets_staff ON challenge_assets
          USING (skillforge_staff_visible(organization_id))
          WITH CHECK (skillforge_staff_visible(organization_id));
        CREATE POLICY challenge_assets_candidate_public ON challenge_assets
          FOR SELECT
          USING (
            skillforge_visible(organization_id)
            AND current_setting('app.candidate_scope', true) = 'on'
            AND visibility = 'public'
          );
        GRANT SELECT, INSERT, UPDATE, DELETE ON challenge_assets TO skillforge_app;

        CREATE FUNCTION skillforge_freeze_published_assets() RETURNS trigger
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
            RAISE EXCEPTION 'immutable challenge version assets';
          END IF;
          IF TG_OP = 'DELETE' THEN
            RETURN OLD;
          END IF;
          RETURN NEW;
        END $$;

        CREATE TRIGGER challenge_assets_freeze
          BEFORE INSERT OR UPDATE OR DELETE ON challenge_assets
          FOR EACH ROW EXECUTE FUNCTION skillforge_freeze_published_assets();
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TRIGGER IF EXISTS challenge_assets_freeze ON challenge_assets;
        DROP FUNCTION IF EXISTS skillforge_freeze_published_assets();
        DROP TABLE IF EXISTS challenge_assets;
        """
    )
