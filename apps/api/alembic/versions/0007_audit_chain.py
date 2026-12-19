"""Audit sequence, chain heads, append function, and append-only triggers."""

from alembic import op

revision = "0007_audit_chain"
down_revision = "0006_candidate_email"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE audit_events
          ADD COLUMN seq bigint,
          ADD COLUMN hash_version smallint NOT NULL DEFAULT 1;

        WITH ordered AS (
          SELECT id,
                 row_number() OVER (
                   PARTITION BY organization_id
                   ORDER BY occurred_at, id
                 ) AS seq
          FROM audit_events
        )
        UPDATE audit_events AS event
        SET seq = ordered.seq
        FROM ordered
        WHERE event.id = ordered.id;

        ALTER TABLE audit_events
          ALTER COLUMN seq SET NOT NULL;

        CREATE UNIQUE INDEX audit_events_chain_seq_idx
          ON audit_events (organization_id, seq) NULLS NOT DISTINCT;
        CREATE INDEX audit_events_org_seq_idx
          ON audit_events (organization_id, seq DESC);

        CREATE TABLE audit_chain_heads (
          chain_key uuid PRIMARY KEY,
          seq bigint NOT NULL,
          event_hash text NOT NULL
        );

        INSERT INTO audit_chain_heads (chain_key, seq, event_hash)
        SELECT COALESCE(organization_id, '00000000-0000-0000-0000-000000000000'::uuid),
               seq,
               event_hash
        FROM audit_events AS event
        WHERE seq = (
          SELECT max(inner_event.seq)
          FROM audit_events AS inner_event
          WHERE inner_event.organization_id IS NOT DISTINCT FROM event.organization_id
        );

        ALTER TABLE audit_chain_heads ENABLE ROW LEVEL SECURITY;
        ALTER TABLE audit_chain_heads FORCE ROW LEVEL SECURITY;
        CREATE POLICY audit_chain_heads_scope ON audit_chain_heads
          USING (
            (chain_key = '00000000-0000-0000-0000-000000000000'::uuid AND current_setting('app.platform_admin', true) = 'on')
            OR skillforge_staff_visible(chain_key)
          )
          WITH CHECK (
            (chain_key = '00000000-0000-0000-0000-000000000000'::uuid AND current_setting('app.platform_admin', true) = 'on')
            OR skillforge_staff_visible(chain_key)
          );

        CREATE FUNCTION skillforge_audit_immutable() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
          RAISE EXCEPTION 'audit rows are append-only';
        END;
        $$;

        CREATE TRIGGER audit_events_immutable
          BEFORE UPDATE OR DELETE ON audit_events
          FOR EACH ROW EXECUTE FUNCTION skillforge_audit_immutable();
        CREATE TRIGGER audit_chain_heads_no_delete
          BEFORE DELETE ON audit_chain_heads
          FOR EACH ROW EXECUTE FUNCTION skillforge_audit_immutable();

        CREATE FUNCTION skillforge_lock_audit_head(p_organization_id uuid)
        RETURNS TABLE(seq bigint, event_hash text)
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = public
        AS $$
        DECLARE
          v_key uuid := COALESCE(p_organization_id, '00000000-0000-0000-0000-000000000000'::uuid);
        BEGIN
          INSERT INTO audit_chain_heads (chain_key, seq, event_hash)
          VALUES (v_key, 0, repeat('0', 64))
          ON CONFLICT (chain_key) DO NOTHING;
          RETURN QUERY
            SELECT head.seq, head.event_hash
            FROM audit_chain_heads AS head
            WHERE head.chain_key = v_key
            FOR UPDATE;
        END;
        $$;

        CREATE FUNCTION skillforge_append_audit(
          p_id uuid,
          p_organization_id uuid,
          p_actor_user_id uuid,
          p_action text,
          p_resource_type text,
          p_resource_id text,
          p_correlation_id text,
          p_occurred_at timestamptz,
          p_metadata jsonb,
          p_seq bigint,
          p_prev_hash text,
          p_event_hash text,
          p_hash_version smallint
        ) RETURNS void
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = public
        AS $$
        DECLARE
          v_key uuid := COALESCE(p_organization_id, '00000000-0000-0000-0000-000000000000'::uuid);
          v_seq bigint;
          v_hash text;
        BEGIN
          SELECT head.seq, head.event_hash INTO v_seq, v_hash
          FROM audit_chain_heads AS head
          WHERE head.chain_key = v_key
          FOR UPDATE;
          IF v_seq IS NULL OR p_seq <> v_seq + 1 OR p_prev_hash <> v_hash THEN
            RAISE EXCEPTION 'audit chain head moved';
          END IF;
          INSERT INTO audit_events (
            id, organization_id, actor_user_id, action, resource_type, resource_id,
            correlation_id, occurred_at, metadata, prev_hash, event_hash, seq, hash_version
          ) VALUES (
            p_id, p_organization_id, p_actor_user_id, p_action, p_resource_type, p_resource_id,
            p_correlation_id, p_occurred_at, p_metadata, p_prev_hash, p_event_hash, p_seq, p_hash_version
          );
          UPDATE audit_chain_heads
          SET seq = p_seq, event_hash = p_event_hash
          WHERE chain_key = v_key;
        END;
        $$;

        REVOKE ALL ON FUNCTION skillforge_lock_audit_head(uuid) FROM PUBLIC;
        REVOKE ALL ON FUNCTION skillforge_append_audit(uuid, uuid, uuid, text, text, text, text, timestamptz, jsonb, bigint, text, text, smallint) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION skillforge_lock_audit_head(uuid) TO skillforge_app;
        GRANT EXECUTE ON FUNCTION skillforge_append_audit(uuid, uuid, uuid, text, text, text, text, timestamptz, jsonb, bigint, text, text, smallint) TO skillforge_app;
        GRANT SELECT ON audit_chain_heads TO skillforge_app;
        REVOKE INSERT, UPDATE, DELETE ON audit_chain_heads FROM skillforge_app;
        REVOKE INSERT ON audit_events FROM skillforge_app;
        """
    )


def downgrade() -> None:
    raise RuntimeError("downgrade of 0007_audit_chain is irreversible")
