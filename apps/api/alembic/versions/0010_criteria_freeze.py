"""Freeze evaluation criteria once the parent challenge version is published or archived."""

from alembic import op

revision = "0010_criteria_freeze"
down_revision = "0009_categories"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION skillforge_freeze_published_criteria() RETURNS trigger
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
            RAISE EXCEPTION 'immutable challenge version criteria';
          END IF;
          IF TG_OP = 'DELETE' THEN
            RETURN OLD;
          END IF;
          RETURN NEW;
        END $$;

        CREATE TRIGGER evaluation_criteria_freeze
          BEFORE INSERT OR UPDATE OR DELETE ON evaluation_criteria
          FOR EACH ROW EXECUTE FUNCTION skillforge_freeze_published_criteria();
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TRIGGER IF EXISTS evaluation_criteria_freeze ON evaluation_criteria;
        DROP FUNCTION IF EXISTS skillforge_freeze_published_criteria();
        """
    )
