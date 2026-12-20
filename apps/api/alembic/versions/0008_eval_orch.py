"""Evaluation attempt numbers, start times, and challenge type versions."""

from alembic import op

revision = "0008_eval_orch"
down_revision = "0007_audit_chain"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE challenge_versions
          ADD COLUMN type_version text NOT NULL DEFAULT '1';

        ALTER TABLE evaluations
          ADD COLUMN attempt_number integer,
          ADD COLUMN started_at timestamptz;

        WITH numbered AS (
          SELECT id,
                 row_number() OVER (
                   PARTITION BY attempt_item_id, criterion_id
                   ORDER BY created_at, id
                 ) AS attempt_number
          FROM evaluations
        )
        UPDATE evaluations AS evaluation
        SET attempt_number = numbered.attempt_number
        FROM numbered
        WHERE evaluation.id = numbered.id;

        UPDATE evaluations
        SET attempt_number = 1
        WHERE attempt_number IS NULL;

        ALTER TABLE evaluations
          ALTER COLUMN attempt_number SET NOT NULL,
          ALTER COLUMN attempt_number SET DEFAULT 1;

        CREATE UNIQUE INDEX evaluations_item_criterion_attempt_idx
          ON evaluations (attempt_item_id, criterion_id, attempt_number);

        CREATE OR REPLACE FUNCTION skillforge_freeze_published_challenge() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
          IF OLD.state IN ('published', 'archived') THEN
            IF NEW.instructions_markdown IS DISTINCT FROM OLD.instructions_markdown
               OR NEW.configuration IS DISTINCT FROM OLD.configuration
               OR NEW.title IS DISTINCT FROM OLD.title
               OR NEW.type_key IS DISTINCT FROM OLD.type_key
               OR NEW.type_version IS DISTINCT FROM OLD.type_version
               OR NEW.max_score IS DISTINCT FROM OLD.max_score
               OR NEW.difficulty IS DISTINCT FROM OLD.difficulty THEN
              RAISE EXCEPTION 'immutable challenge version content';
            END IF;
            IF NOT (NEW.state = OLD.state OR (OLD.state = 'published' AND NEW.state = 'archived')) THEN
              RAISE EXCEPTION 'immutable challenge version state';
            END IF;
          END IF;
          RETURN NEW;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP INDEX IF EXISTS evaluations_item_criterion_attempt_idx;
        ALTER TABLE evaluations DROP COLUMN IF EXISTS attempt_number, DROP COLUMN IF EXISTS started_at;
        ALTER TABLE challenge_versions DROP COLUMN IF EXISTS type_version;
        """
    )
