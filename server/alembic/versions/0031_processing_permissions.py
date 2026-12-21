"""One current explicit decision per purpose. Revoked decisions stay revoked."""

from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None

OWNER = """user_id=NULLIF(pg_catalog.current_setting('studio.user_id', true),'')::uuid
 AND EXISTS (SELECT FROM studio.users u WHERE u.id=user_id AND u.is_active)"""


def upgrade() -> None:
    op.execute("""
CREATE TABLE studio.processing_permissions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES studio.users(id),
    decision_id uuid NOT NULL,
    CONSTRAINT uq_permission_decision UNIQUE(user_id,decision_id),
    purpose text NOT NULL CHECK (purpose IN ('personalization','model_training')),
    policy_version text NOT NULL CHECK (policy_version COLLATE "C" ~ '^[!-~]{1,128}$'),
    private_notes boolean NOT NULL DEFAULT false CHECK (NOT private_notes OR purpose='personalization'),
    status text NOT NULL DEFAULT 'granted',
    granted_at timestamptz NOT NULL DEFAULT statement_timestamp(),
    revoked_at timestamptz,
    CHECK ((status='granted' AND revoked_at IS NULL) OR
           (status='revoked' AND revoked_at IS NOT NULL AND revoked_at>=granted_at))
)
""")
    op.execute("""
CREATE UNIQUE INDEX uq_current_processing_permission ON studio.processing_permissions
    (user_id,purpose) WHERE status='granted'
""")
    op.execute("ALTER TABLE studio.processing_permissions ENABLE ROW LEVEL SECURITY")
    op.execute("""
REVOKE ALL ON studio.processing_permissions FROM PUBLIC, anon, authenticated,
    studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("""
GRANT SELECT, INSERT (user_id,decision_id,purpose,policy_version,private_notes), UPDATE (status)
    ON studio.processing_permissions TO studio_web
""")
    op.execute(f"""
CREATE POLICY own_permissions ON studio.processing_permissions FOR SELECT TO studio_web
    USING ({OWNER})
""")
    op.execute(f"""
CREATE POLICY grant_permission ON studio.processing_permissions FOR INSERT TO studio_web
    WITH CHECK ({OWNER} AND status='granted')
""")
    op.execute(f"""
CREATE POLICY revoke_permission ON studio.processing_permissions FOR UPDATE TO studio_web
    USING ({OWNER} AND status='granted') WITH CHECK ({OWNER} AND status='revoked')
""")
    op.execute("""
CREATE FUNCTION studio_private.guard_processing_history() RETURNS trigger
LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog, pg_temp AS $guard$
BEGIN
    IF TG_OP='DELETE' OR OLD.status<>'granted' OR NEW.status<>'revoked'
       OR (to_jsonb(OLD) - 'status') IS DISTINCT FROM (to_jsonb(NEW) - 'status') THEN
        RAISE EXCEPTION 'Invalid permission transition' USING ERRCODE='42501';
    END IF;
    NEW.revoked_at := clock_timestamp();
    RETURN NEW;
END
$guard$
""")
    op.execute("""
REVOKE ALL ON FUNCTION studio_private.guard_processing_history() FROM PUBLIC, anon,
    authenticated, studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("""
CREATE TRIGGER processing_history BEFORE UPDATE OR DELETE ON studio.processing_permissions
FOR EACH ROW EXECUTE FUNCTION studio_private.guard_processing_history()
""")


def downgrade() -> None:
    raise RuntimeError("Preserve permission history and use forward repair")
