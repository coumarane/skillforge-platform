"""Reject assessment items that do not point at a published challenge version."""

from alembic import op

revision = "0014_assessment_items"
down_revision = "0013_organization_status"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION skillforge_assessment_item_published() RETURNS trigger
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = public
        AS $$
        DECLARE
          version_state text;
          version_org uuid;
          assessment_state text;
          assessment_org uuid;
          item_assessment uuid;
          item_org uuid;
        BEGIN
          IF TG_OP = 'DELETE' THEN
            item_assessment := OLD.assessment_id;
            item_org := OLD.organization_id;
          ELSE
            item_assessment := NEW.assessment_id;
            item_org := NEW.organization_id;
            SELECT state, organization_id INTO version_state, version_org
              FROM challenge_versions WHERE id = NEW.challenge_version_id;
            IF version_state IS DISTINCT FROM 'published' OR version_org IS DISTINCT FROM item_org THEN
              RAISE EXCEPTION 'assessment item requires a published challenge version';
            END IF;
          END IF;
          SELECT status, organization_id INTO assessment_state, assessment_org
            FROM assessments WHERE id = item_assessment;
          IF assessment_state IS DISTINCT FROM 'draft' OR assessment_org IS DISTINCT FROM item_org THEN
            RAISE EXCEPTION 'published assessment items are immutable';
          END IF;
          IF TG_OP = 'DELETE' THEN
            RETURN OLD;
          END IF;
          RETURN NEW;
        END $$;

        CREATE TRIGGER assessment_items_published
          BEFORE INSERT OR UPDATE OR DELETE ON assessment_items
          FOR EACH ROW EXECUTE FUNCTION skillforge_assessment_item_published();
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TRIGGER IF EXISTS assessment_items_published ON assessment_items;
        DROP FUNCTION IF EXISTS skillforge_assessment_item_published();
        """
    )
