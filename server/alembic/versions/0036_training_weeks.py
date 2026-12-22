"""Member-local calendar periods with non-overlapping UTC intervals."""

from alembic import op

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A singleton UUID range gives GiST exact owner equality without requiring
    # installation privileges for btree_gist in a managed database.
    op.execute("CREATE TYPE studio.week_owner_range AS RANGE (subtype = uuid)")
    op.execute("REVOKE ALL ON TYPE studio.week_owner_range FROM PUBLIC, anon, authenticated")
    op.execute("""
CREATE FUNCTION studio.week_boundary(day_value date, zone_name text)
RETURNS timestamptz LANGUAGE sql STABLE STRICT SET search_path = pg_catalog, pg_temp AS $boundary$
    -- If midnight repeats, PostgreSQL normally picks the second occurrence.
    -- Also test yesterday's offset, but only accept an exact local midnight.
    WITH candidates AS (
        SELECT day_value::timestamp AT TIME ZONE zone_name AS normal,
            ((day_value-1)::timestamp AT TIME ZONE zone_name) + interval '24 hours' AS earlier
    )
    SELECT CASE WHEN earlier < normal AND (earlier AT TIME ZONE zone_name)=day_value::timestamp
        THEN earlier ELSE normal END FROM candidates
$boundary$
""")
    op.execute("""
REVOKE ALL ON FUNCTION studio.week_boundary(date,text)
FROM PUBLIC, anon, authenticated, studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("""
CREATE TABLE studio.training_weeks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES studio.users(id),
    training_plan_id uuid NOT NULL,
    starts_on date NOT NULL,
    ends_on date NOT NULL,
    starts_at timestamptz NOT NULL,
    ends_at timestamptz NOT NULL,
    timezone_snapshot text NOT NULL CHECK (timezone_snapshot <> ''),
    target_minutes integer NOT NULL CHECK (target_minutes >= 0),
    status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','closed')),
    plan_snapshot jsonb NOT NULL CHECK (jsonb_typeof(plan_snapshot)='object'),
    CONSTRAINT fk_week_owner FOREIGN KEY (training_plan_id,user_id)
        REFERENCES studio.training_plans(id,user_id),
    CONSTRAINT uq_week_owner UNIQUE (id,user_id),
    CONSTRAINT uq_week_sunday UNIQUE (user_id,starts_on),
    CONSTRAINT ck_local_week CHECK (
        isfinite(starts_on) AND extract(isodow FROM starts_on) = 7 AND ends_on=starts_on+7
        AND starts_at=studio.week_boundary(starts_on,timezone_snapshot)
        AND ends_at=studio.week_boundary(ends_on,timezone_snapshot)
        AND ends_at>starts_at
    ),
    CONSTRAINT ex_member_week EXCLUDE USING gist
        (studio.week_owner_range(user_id,user_id,'[]') WITH &&, tstzrange(starts_at,ends_at,'[)') WITH &&)
)
""")
    op.execute("CREATE INDEX ix_week_plan ON studio.training_weeks(training_plan_id,user_id)")
    op.execute("ALTER TABLE studio.training_weeks ENABLE ROW LEVEL SECURITY")
    op.execute("""
REVOKE ALL ON studio.training_weeks FROM PUBLIC, anon, authenticated,
    studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("GRANT SELECT ON studio.training_weeks TO studio_web")
    op.execute("""
CREATE POLICY own_weeks ON studio.training_weeks FOR SELECT TO studio_web
USING (user_id=NULLIF(current_setting('studio.user_id',true),'')::uuid
       AND EXISTS (SELECT FROM studio.users u WHERE u.id=user_id AND u.is_active))
""")
    op.execute("""
CREATE FUNCTION studio.ensure_training_week(plan uuid, moment timestamptz)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $week$
DECLARE
    member uuid := NULLIF(current_setting('studio.user_id',true),'')::uuid;
    zone_name text;
    first_day date;
    local_day date;
    week_id uuid;
    schedule record;
    paid record;
    observed_at timestamptz;
BEGIN
    IF moment IS NULL OR NOT isfinite(moment) THEN RETURN NULL; END IF;
    SELECT timezone INTO zone_name FROM studio.users
        WHERE id=member AND is_active AND role='member' FOR NO KEY UPDATE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT current_period_start,current_period_end INTO paid FROM studio.subscriptions
        WHERE user_id=member AND (status='active' OR
          (status='trialing' AND plan_code IN ('essential','plus'))) FOR SHARE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    PERFORM 1 FROM studio.training_plans
        WHERE id=plan AND user_id=member AND status='active' FOR UPDATE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT session_minutes,weekdays INTO schedule FROM studio.onboarding_profiles
        WHERE user_id=member FOR SHARE;
    observed_at := clock_timestamp();
    IF observed_at < paid.current_period_start OR observed_at >= paid.current_period_end
        THEN RETURN NULL; END IF;

    -- Look up actual instants first. A profile change must not move existing facts.
    SELECT id INTO week_id FROM studio.training_weeks
        WHERE user_id=member AND training_plan_id=plan AND starts_at<=moment AND moment<ends_at;
    IF FOUND THEN RETURN week_id; END IF;
    IF schedule.session_minutes IS NULL THEN RETURN NULL; END IF;
    local_day := (moment AT TIME ZONE zone_name)::date;
    first_day := local_day - extract(dow FROM local_day)::integer;
    INSERT INTO studio.training_weeks
        (user_id,training_plan_id,starts_on,ends_on,starts_at,ends_at,timezone_snapshot,
         target_minutes,plan_snapshot)
    VALUES (member,plan,first_day,first_day+7,
        studio.week_boundary(first_day,zone_name),studio.week_boundary(first_day+7,zone_name),
        zone_name,schedule.session_minutes*cardinality(schedule.weekdays),
        jsonb_build_object('session_minutes',schedule.session_minutes,'weekdays',schedule.weekdays))
    RETURNING id INTO week_id;
    RETURN week_id;
END
$week$
""")
    op.execute("""
REVOKE ALL ON FUNCTION studio.ensure_training_week(uuid,timestamptz)
FROM PUBLIC, anon, authenticated, studio_auth_runtime, studio_web, studio_worker
""")
    op.execute(
        "GRANT EXECUTE ON FUNCTION studio.ensure_training_week(uuid,timestamptz) TO studio_web"
    )


def downgrade() -> None:
    raise RuntimeError("Preserve historical weekly targets and use forward repair")
