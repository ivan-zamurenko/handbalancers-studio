"""Preserve assignment lineage and guard the single primary slot."""

from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
CREATE TABLE studio.user_programs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES studio.users(id),
    training_plan_id uuid NOT NULL,
    program_version_id uuid NOT NULL REFERENCES studio.program_versions(id),
    assignment_role text NOT NULL CHECK (assignment_role IN ('primary','assessment')),
    assignment_source text NOT NULL CHECK (assignment_source IN ('coach','self','ai')),
    status text NOT NULL CHECK (status IN ('pending','active','paused','completed','cancelled','superseded')),
    starts_on date NOT NULL CHECK (isfinite(starts_on)),
    ends_on date CHECK (isfinite(ends_on) AND ends_on >= starts_on),
    timezone_snapshot text NOT NULL CHECK (timezone_snapshot <> ''),
    schedule_snapshot jsonb NOT NULL CHECK (jsonb_typeof(schedule_snapshot)='object'),
    replaces_assignment_id uuid CHECK (replaces_assignment_id<>id),
    assigned_by_user_id uuid REFERENCES studio.users(id),
    analysis_run_id uuid,
    created_at timestamptz NOT NULL DEFAULT now(),
    row_version integer NOT NULL DEFAULT 1 CHECK (row_version>0),
    CHECK (assignment_source<>'coach' OR (assigned_by_user_id IS NOT NULL AND assigned_by_user_id<>user_id)),
    CHECK ((assignment_source='ai')=(analysis_run_id IS NOT NULL)),
    CONSTRAINT fk_assignment_owner FOREIGN KEY(training_plan_id,user_id)
        REFERENCES studio.training_plans(id,user_id),
    CONSTRAINT uq_assignment_source UNIQUE(id,user_id,training_plan_id,program_version_id),
    CONSTRAINT uq_assignment_plan UNIQUE(id,user_id,training_plan_id),
    CONSTRAINT fk_assignment_predecessor FOREIGN KEY(replaces_assignment_id,user_id,training_plan_id)
        REFERENCES studio.user_programs(id,user_id,training_plan_id),
    CONSTRAINT uq_assignment_successor UNIQUE(replaces_assignment_id)
)
""")
    op.execute("""
CREATE UNIQUE INDEX uq_current_primary ON studio.user_programs(training_plan_id)
WHERE assignment_role='primary' AND status IN ('pending','active','paused')
""")
    op.execute(
        "CREATE INDEX ix_member_assignments ON studio.user_programs(user_id,training_plan_id)"
    )
    op.execute("ALTER TABLE studio.user_programs ENABLE ROW LEVEL SECURITY")
    op.execute("""
REVOKE ALL ON studio.user_programs FROM PUBLIC, anon, authenticated,
    studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("GRANT SELECT ON studio.user_programs TO studio_web")
    op.execute("""
CREATE POLICY own_assignments ON studio.user_programs FOR SELECT TO studio_web
USING (user_id=NULLIF(current_setting('studio.user_id',true),'')::uuid
       AND EXISTS (SELECT FROM studio.users u WHERE u.id=user_id AND u.is_active))
""")
    op.execute("""
CREATE FUNCTION studio.assign_primary(member_id uuid, source_id uuid, first_day date,
    expected_plan uuid, expected_revision integer, predecessor uuid)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $assign$
DECLARE
    actor uuid := NULLIF(current_setting('studio.user_id',true),'')::uuid;
    member_zone text;
    plan_id uuid;
    plan_revision integer;
    plan_status text;
    previous uuid;
    assignment uuid;
    schedule jsonb;
    paid record;
    observed_at timestamptz;
BEGIN
    PERFORM 1 FROM studio.users WHERE id=actor AND is_active AND role='coach' FOR SHARE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT timezone INTO member_zone FROM studio.users
        WHERE id=member_id AND is_active AND role='member' FOR NO KEY UPDATE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    PERFORM 1 FROM studio.coach_member_access
        WHERE coach_user_id=actor AND user_id=member_id AND status='active'
          AND granted_at<=statement_timestamp() AND revoked_at IS NULL FOR SHARE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    -- The coach role cannot read other users' subscriptions. Check only the
    -- authorised subject and lock the projection through the assignment.
    SELECT current_period_start,current_period_end INTO paid
    FROM studio.subscriptions WHERE user_id=member_id
        AND plan_code IN ('pro','pro-plus') AND status='active' FOR SHARE;
    IF NOT FOUND THEN RETURN jsonb_build_object('error','denied'); END IF;
    SELECT id,row_version,status INTO plan_id,plan_revision,plan_status
    FROM studio.training_plans WHERE user_id=member_id AND status IN ('active','paused') FOR UPDATE;
    SELECT id INTO previous FROM studio.user_programs
        WHERE training_plan_id=plan_id AND assignment_role='primary'
          AND status IN ('pending','active','paused') FOR UPDATE;
    observed_at := clock_timestamp();
    IF observed_at < paid.current_period_start OR observed_at >= paid.current_period_end
        THEN RETURN jsonb_build_object('error','denied'); END IF;
    IF expected_plan IS DISTINCT FROM plan_id OR expected_revision IS DISTINCT FROM coalesce(plan_revision,0)
       OR plan_status='paused' OR predecessor IS DISTINCT FROM previous THEN
        RETURN jsonb_build_object('error','stale','current',jsonb_build_object(
            'training_plan_id',plan_id,'plan_revision',coalesce(plan_revision,0),
            'plan_status',plan_status,'replaces_assignment_id',previous));
    END IF;

    PERFORM 1 FROM studio.program_versions v JOIN studio.programs p ON p.id=v.program_id
        WHERE v.id=source_id AND v.publication_state='published'
          AND p.visibility='catalog' AND p.archived_at IS NULL AND p.kind='regular' FOR SHARE OF p,v;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT jsonb_strip_nulls(jsonb_build_object('weekdays',weekdays,'session_minutes',session_minutes,
           'time_of_day',time_of_day)) INTO schedule
    FROM studio.onboarding_profiles WHERE user_id=member_id FOR SHARE;
    observed_at := clock_timestamp();
    IF observed_at < paid.current_period_start OR observed_at >= paid.current_period_end
        THEN RETURN jsonb_build_object('error','denied'); END IF;
    IF first_day IS NULL OR NOT isfinite(first_day)
       OR first_day < (observed_at AT TIME ZONE member_zone)::date
        THEN RETURN jsonb_build_object('error','date'); END IF;

    IF plan_id IS NULL THEN
        INSERT INTO studio.training_plans(user_id,management_mode,coach_user_id)
        VALUES (member_id,'coach',actor) RETURNING id INTO plan_id;
    END IF;
    IF previous IS NOT NULL THEN
        UPDATE studio.user_programs SET status='superseded',row_version=row_version+1
        WHERE id=previous;
    END IF;
    INSERT INTO studio.user_programs(user_id,training_plan_id,program_version_id,assignment_role,
        assignment_source,status,starts_on,timezone_snapshot,schedule_snapshot,
        replaces_assignment_id,assigned_by_user_id)
    VALUES (member_id,plan_id,source_id,'primary','coach','pending',first_day,member_zone,
        coalesce(schedule,'{}'::jsonb),previous,actor)
    RETURNING id INTO assignment;
    UPDATE studio.training_plans SET management_mode='coach',coach_user_id=actor,
        row_version=row_version+1,context_revision=context_revision+1
    WHERE id=plan_id RETURNING row_version INTO plan_revision;
    RETURN jsonb_build_object('id',assignment,'training_plan_id',plan_id,'program_version_id',source_id,
        'status','pending','starts_on',first_day,'revision',1,'plan_revision',plan_revision);
END
$assign$
""")
    op.execute("""
REVOKE ALL ON FUNCTION studio.assign_primary(uuid,uuid,date,uuid,integer,uuid)
FROM PUBLIC, anon, authenticated, studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("""
GRANT EXECUTE ON FUNCTION studio.assign_primary(uuid,uuid,date,uuid,integer,uuid) TO studio_web
""")


def downgrade() -> None:
    raise RuntimeError("Preserve assignment history and use forward repair")
