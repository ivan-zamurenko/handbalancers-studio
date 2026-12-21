"""Pin operator-approved study media when publishing a new version."""

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(r"""
CREATE TABLE studio_private.exercise_demo_approvals (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    exercise_id uuid NOT NULL REFERENCES studio.exercises(id),
    source_revision integer NOT NULL CHECK (source_revision>0),
    url text NOT NULL CHECK (url COLLATE "C" ~
      '^https://(youtu[.]be/|(www[.])?youtube[.]com/(watch[?]v=|shorts/))[a-zA-Z0-9_-]{11}$'),
    source text NOT NULL CHECK (source='studio'),
    approved_at timestamptz NOT NULL DEFAULT now() CHECK (isfinite(approved_at)),
    revoked_at timestamptz CHECK (revoked_at IS NULL OR isfinite(revoked_at)),
    CONSTRAINT uq_exercise_demo_approval UNIQUE (exercise_id,source_revision)
)
""")
    op.execute("ALTER TABLE studio_private.exercise_demo_approvals ENABLE ROW LEVEL SECURITY")
    op.execute("""
REVOKE ALL ON studio_private.exercise_demo_approvals FROM PUBLIC, anon, authenticated,
    studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("""
ALTER TABLE studio.exercise_versions ADD COLUMN demo_approval_id uuid
    REFERENCES studio_private.exercise_demo_approvals(id)
""")
    op.execute("""
CREATE FUNCTION studio_private.guard_demo_approval() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $body$
BEGIN
    IF TG_OP='INSERT' THEN
        PERFORM 1 FROM studio.exercises AS e
        WHERE e.id=NEW.exercise_id AND e.row_version=NEW.source_revision
          AND e.draft_demo_url=NEW.url AND e.archived_at IS NULL
        FOR SHARE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'No matching draft' USING ERRCODE='23514';
        END IF;
        RETURN NEW;
    END IF;
    IF TG_OP='DELETE' OR OLD.revoked_at IS NOT NULL OR NEW.revoked_at IS NULL OR
       (to_jsonb(OLD) - 'revoked_at') IS DISTINCT FROM (to_jsonb(NEW) - 'revoked_at') THEN
        RAISE EXCEPTION 'Only revocation is allowed' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END
$body$
""")
    op.execute("""
CREATE TRIGGER guard_demo_approval BEFORE INSERT OR UPDATE OR DELETE ON studio_private.exercise_demo_approvals
FOR EACH ROW EXECUTE FUNCTION studio_private.guard_demo_approval()
""")
    # New rows get a private FK, never an externally supplied client URL.
    # An approved link appearing later cannot affect a previously published row.
    op.execute("""
CREATE FUNCTION studio_private.pin_demo() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $body$
BEGIN
    SELECT a.id INTO NEW.demo_approval_id
    FROM studio_private.exercise_demo_approvals AS a
    JOIN studio.exercises AS e ON e.id=a.exercise_id AND e.row_version=a.source_revision
    JOIN studio.users AS u ON u.id=e.created_by_user_id
    WHERE a.exercise_id=NEW.exercise_id AND a.source_revision=NEW.source_revision
      AND a.source='studio' AND a.url=e.draft_demo_url AND a.revoked_at IS NULL
      AND a.approved_at <= statement_timestamp()
      AND e.archived_at IS NULL AND u.role='coach' AND u.is_active
      AND u.id=NEW.published_by_user_id
      AND u.id=NULLIF(pg_catalog.current_setting('studio.user_id',true),'')::uuid
    FOR SHARE OF a;
    RETURN NEW;
END
$body$
""")
    op.execute("""
REVOKE ALL ON FUNCTION studio_private.guard_demo_approval(), studio_private.pin_demo()
FROM PUBLIC, anon, authenticated, studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("""
CREATE TRIGGER pin_exercise_demo BEFORE INSERT ON studio.exercise_versions
FOR EACH ROW EXECUTE FUNCTION studio_private.pin_demo()
""")
    op.execute("""
CREATE OR REPLACE VIEW studio.published_catalog WITH (security_barrier = true) AS
SELECT v.exercise_id, v.id AS version_id, v.version_number, v.tracking_kind,
       v.translations_snapshot, v.category_codes, a.url AS approved_demo
FROM studio.exercise_versions AS v
JOIN studio.exercises AS e ON e.id=v.exercise_id
LEFT JOIN studio_private.exercise_demo_approvals AS a
       ON a.id=v.demo_approval_id AND a.exercise_id=v.exercise_id
      AND a.source_revision=v.source_revision AND a.revoked_at IS NULL AND a.source='studio'
WHERE e.archived_at IS NULL AND EXISTS (
    SELECT 1 FROM studio.users AS u
    LEFT JOIN studio.subscriptions AS s ON s.user_id=u.id
    WHERE u.id=NULLIF(pg_catalog.current_setting('studio.user_id', true),'')::uuid
      AND u.is_active AND (
          u.role='coach' OR (
              s.plan_code IN ('essential','plus','pro','pro-plus')
              AND (s.status='active' OR (s.status='trialing' AND s.plan_code IN ('essential','plus')))
              AND s.current_period_start <= transaction_timestamp()
              AND transaction_timestamp() < s.current_period_end
          )
      )
)
""")


def downgrade() -> None:
    raise RuntimeError("Preserve approved and revoked examples, use forward repair")
