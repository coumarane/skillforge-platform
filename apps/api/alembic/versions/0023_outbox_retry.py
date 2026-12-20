"""Outbox lookups skip dead-lettered rows and rows whose retry time has not come (issue #226)."""

from alembic import op

revision = "0023_outbox_retry"
down_revision = "0022_break_glass"
branch_labels = None
depends_on = None


def _lookup(name: str, event_type: str, columns: str, returns: str, filters: str) -> str:
    return f"""
        CREATE OR REPLACE FUNCTION {name}()
        RETURNS TABLE ({returns})
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = public
        AS $$
          SELECT {columns}
          FROM outbox_messages
          WHERE event_type = '{event_type}'
            AND published_at IS NULL
            {filters}
          ORDER BY created_at
          LIMIT 50
        $$;
        REVOKE ALL ON FUNCTION {name}() FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION {name}() TO skillforge_app;
    """


RETRY = "AND dead_lettered_at IS NULL AND available_at <= now()"
LOOKUPS = (
    ("skillforge_unpublished_invitation_mail", "notification.invitation", "id, organization_id, payload", "id uuid, organization_id uuid, payload jsonb"),
    ("skillforge_unpublished_report_mail", "notification.report_published", "id, organization_id, payload", "id uuid, organization_id uuid, payload jsonb"),
    (
        "skillforge_unpublished_evaluations",
        "evaluation.requested",
        "id, organization_id, payload, attempts",
        "id uuid, organization_id uuid, payload jsonb, attempts integer",
    ),
)
PREVIOUS = {
    "skillforge_unpublished_invitation_mail": "",
    "skillforge_unpublished_report_mail": "",
    "skillforge_unpublished_evaluations": "AND dead_lettered_at IS NULL",
}


def upgrade() -> None:
    for name, event_type, columns, returns in LOOKUPS:
        op.execute(_lookup(name, event_type, columns, returns, RETRY))


def downgrade() -> None:
    for name, event_type, columns, returns in LOOKUPS:
        op.execute(_lookup(name, event_type, columns, returns, PREVIOUS[name]))
