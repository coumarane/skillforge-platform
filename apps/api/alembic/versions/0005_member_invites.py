"""Staff member invitations, immutable OIDC identity, and invitation-bound login requests."""

from alembic import op

revision = "0005_member_invites"
down_revision = "0004_idempotency_scope"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE member_invitations (
          id uuid PRIMARY KEY,
          organization_id uuid NOT NULL REFERENCES organizations (id),
          email text NOT NULL,
          display_name text,
          roles text[] NOT NULL,
          token_hash text NOT NULL UNIQUE,
          invited_by uuid NOT NULL REFERENCES users (id),
          expires_at timestamptz NOT NULL,
          used_at timestamptz,
          accepted_user_id uuid REFERENCES users (id),
          revoked_at timestamptz,
          created_at timestamptz NOT NULL DEFAULT now(),
          CHECK (cardinality(roles) BETWEEN 1 AND 5)
        );
        CREATE INDEX member_invitations_org_email_idx ON member_invitations (organization_id, email);
        ALTER TABLE member_invitations ENABLE ROW LEVEL SECURITY;
        ALTER TABLE member_invitations FORCE ROW LEVEL SECURITY;
        CREATE POLICY member_invitations_tenant ON member_invitations
          USING (skillforge_visible(organization_id))
          WITH CHECK (skillforge_visible(organization_id));
        GRANT SELECT, INSERT, UPDATE, DELETE ON member_invitations TO skillforge_app;

        ALTER TABLE oidc_login_requests
          ADD COLUMN member_invitation_id uuid REFERENCES member_invitations (id);

        CREATE FUNCTION skillforge_lookup_member_invitation(p_hash text)
        RETURNS TABLE (
          id uuid,
          organization_id uuid,
          email text,
          display_name text,
          roles text[],
          expires_at timestamptz,
          used_at timestamptz,
          revoked_at timestamptz
        )
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = public
        AS $$
          SELECT id, organization_id, email, display_name, roles, expires_at, used_at, revoked_at
          FROM member_invitations
          WHERE token_hash = p_hash
        $$;
        REVOKE ALL ON FUNCTION skillforge_lookup_member_invitation(text) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION skillforge_lookup_member_invitation(text) TO skillforge_app;

        CREATE FUNCTION skillforge_lookup_member_invitation_id(p_id uuid)
        RETURNS TABLE (
          id uuid,
          organization_id uuid,
          email text,
          display_name text,
          roles text[],
          expires_at timestamptz,
          used_at timestamptz,
          revoked_at timestamptz
        )
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = public
        AS $$
          SELECT id, organization_id, email, display_name, roles, expires_at, used_at, revoked_at
          FROM member_invitations
          WHERE id = p_id
        $$;
        REVOKE ALL ON FUNCTION skillforge_lookup_member_invitation_id(uuid) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION skillforge_lookup_member_invitation_id(uuid) TO skillforge_app;

        CREATE FUNCTION skillforge_users_identity_immutable() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
          IF NEW.issuer IS DISTINCT FROM OLD.issuer OR NEW.subject IS DISTINCT FROM OLD.subject THEN
            RAISE EXCEPTION 'users.issuer and users.subject are immutable';
          END IF;
          RETURN NEW;
        END $$;
        CREATE TRIGGER users_identity_immutable
          BEFORE UPDATE OF issuer, subject ON users
          FOR EACH ROW
          EXECUTE FUNCTION skillforge_users_identity_immutable();
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TRIGGER IF EXISTS users_identity_immutable ON users;
        DROP FUNCTION IF EXISTS skillforge_users_identity_immutable();
        DROP FUNCTION IF EXISTS skillforge_lookup_member_invitation_id(uuid);
        DROP FUNCTION IF EXISTS skillforge_lookup_member_invitation(text);
        ALTER TABLE oidc_login_requests DROP COLUMN IF EXISTS member_invitation_id;
        DROP TABLE IF EXISTS member_invitations;
        """
    )
