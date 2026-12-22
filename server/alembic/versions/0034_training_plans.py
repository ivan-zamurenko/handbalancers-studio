"""One plan root including paused plans. Only a locked billing projection selects the mode."""

from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
CREATE TABLE studio.training_plans (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES studio.users(id),
    management_mode text NOT NULL CHECK (management_mode IN ('self','ai','coach')),
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','paused','archived')),
    planning_rule_set_id uuid,
    coach_user_id uuid REFERENCES studio.users(id),
    row_version integer NOT NULL DEFAULT 1 CHECK (row_version>0),
    context_revision bigint NOT NULL DEFAULT 1 CHECK (context_revision>0),
    created_at timestamptz NOT NULL DEFAULT now(),
    archived_at timestamptz,
    CHECK ((status='archived') = (archived_at IS NOT NULL)),
    CHECK (coach_user_id IS NULL OR (management_mode='coach' AND coach_user_id<>user_id)),
    CONSTRAINT uq_training_plan_owner UNIQUE(id,user_id)
)
""")
    op.execute("""
CREATE UNIQUE INDEX uq_current_training_plan ON studio.training_plans(user_id)
WHERE status IN ('active','paused')
""")
    op.execute("ALTER TABLE studio.training_plans ENABLE ROW LEVEL SECURITY")
    op.execute("""
REVOKE ALL ON studio.training_plans FROM PUBLIC, anon, authenticated,
    studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("GRANT SELECT ON studio.training_plans TO studio_web")
    op.execute("""
CREATE POLICY own_plan ON studio.training_plans FOR SELECT TO studio_web
USING (user_id=NULLIF(current_setting('studio.user_id',true),'')::uuid
       AND EXISTS (SELECT FROM studio.users u WHERE u.id=user_id AND u.is_active))
""")
    op.execute("""
CREATE FUNCTION studio.ensure_current_plan(expected_subscription integer) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $plan$
DECLARE
    actor uuid := NULLIF(current_setting('studio.user_id',true),'')::uuid;
    subscription record;
    current_id uuid;
    effective_mode text;
    observed_at timestamptz;
BEGIN
    -- Lock the member even when there is no plan row to lock yet.
    PERFORM 1 FROM studio.users WHERE id=actor AND is_active AND role='member' FOR NO KEY UPDATE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT plan_code,current_period_start,current_period_end INTO subscription
    FROM studio.subscriptions
    WHERE user_id=actor AND row_version=expected_subscription
      AND (status='active' OR (status='trialing' AND plan_code IN ('essential','plus')))
    FOR SHARE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT id INTO current_id FROM studio.training_plans
    WHERE user_id=actor AND status IN ('active','paused') FOR UPDATE;
    observed_at := clock_timestamp();
    IF observed_at < subscription.current_period_start OR observed_at >= subscription.current_period_end
    THEN RETURN NULL; END IF;
    effective_mode := CASE subscription.plan_code
        WHEN 'essential' THEN 'self' WHEN 'plus' THEN 'ai'
        WHEN 'pro' THEN 'coach' WHEN 'pro-plus' THEN 'coach' END;
    IF effective_mode IS NULL THEN RETURN NULL; END IF;
    IF current_id IS NULL THEN
        INSERT INTO studio.training_plans(user_id,management_mode) VALUES (actor,effective_mode)
        RETURNING id INTO current_id;
    ELSE
        UPDATE studio.training_plans
        SET management_mode=effective_mode, coach_user_id=NULL,
            row_version=row_version+1, context_revision=context_revision+1
        WHERE id=current_id AND management_mode<>effective_mode;
    END IF;
    RETURN current_id;
END
$plan$
""")
    op.execute("""
REVOKE ALL ON FUNCTION studio.ensure_current_plan(integer)
FROM PUBLIC, anon, authenticated, studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("GRANT EXECUTE ON FUNCTION studio.ensure_current_plan(integer) TO studio_web")


def downgrade() -> None:
    raise RuntimeError("Preserve plan history and use forward repair")
