"""Platform administrator session limits: sign-in time, idle tracking and a platform deadline (issue #246)."""

from alembic import op

revision = "0025_platform_session_limits"
down_revision = "0024_retention_activation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        -- auth_time is the identity provider's time of the user's last interactive authentication (OIDC auth_time).
        -- last_seen_at drives the platform idle timeout. platform_expires_at is when platform permissions end for
        -- this session; NULL means the session never carries them, which is what every existing session gets.
        ALTER TABLE sessions
          ADD COLUMN auth_time timestamptz,
          ADD COLUMN last_seen_at timestamptz NOT NULL DEFAULT now(),
          ADD COLUMN platform_expires_at timestamptz;
        -- A re-authentication request asks the provider for a fresh sign-in (prompt=login, max_age=0), and the
        -- callback checks that auth_time is not older than the request.
        ALTER TABLE oidc_login_requests
          ADD COLUMN reauthenticate boolean NOT NULL DEFAULT false;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE oidc_login_requests DROP COLUMN reauthenticate;
        ALTER TABLE sessions DROP COLUMN platform_expires_at, DROP COLUMN last_seen_at, DROP COLUMN auth_time;
        """
    )
