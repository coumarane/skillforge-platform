"""Pending OIDC logins: single use, short lived, state stored as a hash.

The table holds pre-authentication data with no tenant, so it has no RLS policy.
It never stores provider tokens.
"""

from alembic import op

revision = "0002_oidc_login_requests"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE oidc_login_requests (
          id uuid PRIMARY KEY,
          state_hash text NOT NULL UNIQUE,
          nonce text NOT NULL,
          code_verifier text NOT NULL,
          return_to text NOT NULL CHECK (return_to LIKE '/%' AND return_to NOT LIKE '//%'),
          expires_at timestamptz NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX oidc_login_requests_expiry_idx ON oidc_login_requests (expires_at);
        GRANT SELECT, INSERT, DELETE ON oidc_login_requests TO skillforge_app;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE oidc_login_requests")
