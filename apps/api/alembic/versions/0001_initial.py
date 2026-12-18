"""Initial SkillForge schema, RLS, and application role."""

from pathlib import Path

from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

SCHEMA = Path(__file__).resolve().parents[1].joinpath("schema.sql").read_text()


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute(
            """
            DO $$
            BEGIN
              IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'skillforge_app') THEN
                CREATE ROLE skillforge_app LOGIN PASSWORD 'skillforge_app'
                  NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
              END IF;
            END $$;
            """
        )
    op.execute(SCHEMA)


def downgrade() -> None:
    raise RuntimeError("downgrade of 0001 is irreversible")
