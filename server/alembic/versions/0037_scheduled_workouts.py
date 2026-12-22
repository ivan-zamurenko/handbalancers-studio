"""Pin a real calendar occurrence to its owner, week and published workout."""

from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None

SIGNATURE = "studio.materialize_slot(uuid,uuid,uuid,uuid,text,date,timestamptz,uuid,integer,uuid)"


def upgrade() -> None:
    op.execute("""
ALTER TABLE studio.training_weeks ADD CONSTRAINT uq_week_plan UNIQUE(id,user_id,training_plan_id)
""")
    op.execute("""
CREATE TABLE studio.scheduled_workouts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES studio.users(id),
    training_plan_id uuid NOT NULL,
    training_week_id uuid NOT NULL,
    program_version_id uuid NOT NULL,
    program_workout_id uuid NOT NULL,
    user_program_id uuid,
    origin_kind text NOT NULL CHECK (origin_kind IN ('primary','assessment','additional')),
    sequence_number integer CHECK (sequence_number>0),
    request_id uuid,
    scheduled_for date NOT NULL CHECK (isfinite(scheduled_for)),
    scheduled_at timestamptz CHECK (isfinite(scheduled_at)),
    status text NOT NULL DEFAULT 'planned'
        CHECK (status IN ('planned','in_progress','completed','skipped','missed','cancelled')),
    skip_reason text,
    replaced_occurrence_id uuid CHECK (replaced_occurrence_id<>id),
    row_version integer NOT NULL DEFAULT 1 CHECK (row_version>0),
    CONSTRAINT ck_slot_origin CHECK (
        (origin_kind='additional' AND request_id IS NOT NULL AND sequence_number IS NULL)
        OR (origin_kind IN ('primary','assessment') AND user_program_id IS NOT NULL
            AND sequence_number IS NOT NULL AND request_id IS NULL)
    ),
    CONSTRAINT uq_slot_source UNIQUE(id,user_id,training_plan_id,program_version_id),
    CONSTRAINT uq_slot_plan UNIQUE(id,user_id,training_plan_id),
    CONSTRAINT fk_slot_plan FOREIGN KEY(training_plan_id,user_id)
        REFERENCES studio.training_plans(id,user_id),
    CONSTRAINT fk_slot_week FOREIGN KEY(training_week_id,user_id,training_plan_id)
        REFERENCES studio.training_weeks(id,user_id,training_plan_id),
    CONSTRAINT fk_slot_workout FOREIGN KEY(program_workout_id,program_version_id)
        REFERENCES studio.program_workouts(id,program_version_id),
    CONSTRAINT fk_slot_assignment FOREIGN KEY(user_program_id,user_id,training_plan_id,program_version_id)
        REFERENCES studio.user_programs(id,user_id,training_plan_id,program_version_id),
    CONSTRAINT fk_slot_predecessor FOREIGN KEY(replaced_occurrence_id,user_id,training_plan_id)
        REFERENCES studio.scheduled_workouts(id,user_id,training_plan_id),
    CONSTRAINT uq_slot_sequence UNIQUE(user_program_id,sequence_number),
    CONSTRAINT uq_extra_request UNIQUE(user_id,request_id)
)
""")
    op.execute(
        "CREATE INDEX ix_slot_calendar ON studio.scheduled_workouts(user_id,scheduled_for,id)"
    )
    op.execute("CREATE INDEX ix_slot_week ON studio.scheduled_workouts(training_week_id)")
    op.execute("ALTER TABLE studio.scheduled_workouts ENABLE ROW LEVEL SECURITY")
    op.execute("""
REVOKE ALL ON studio.scheduled_workouts FROM PUBLIC, anon, authenticated,
    studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("GRANT SELECT ON studio.scheduled_workouts TO studio_web")
    op.execute("""
CREATE POLICY own_slots ON studio.scheduled_workouts FOR SELECT TO studio_web
USING (user_id=NULLIF(current_setting('studio.user_id',true),'')::uuid
       AND EXISTS (SELECT FROM studio.users u WHERE u.id=user_id AND u.is_active))
""")
    op.execute("""
CREATE FUNCTION studio.materialize_slot(
    target_plan uuid, target_week uuid, source_version uuid, source_workout uuid, slot_kind text,
    slot_day date, chosen_at timestamptz, assignment uuid, seq integer, request_key uuid)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $slot$
DECLARE
    member uuid := NULLIF(current_setting('studio.user_id',true),'')::uuid;
    previous studio.scheduled_workouts%ROWTYPE;
    saved uuid;
    paid record;
    period record;
    observed_at timestamptz;
BEGIN
    PERFORM 1 FROM studio.users WHERE id=member AND is_active AND role='member' FOR NO KEY UPDATE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT current_period_start,current_period_end INTO paid FROM studio.subscriptions
        WHERE user_id=member AND (status='active' OR
          (status='trialing' AND plan_code IN ('essential','plus'))) FOR SHARE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    PERFORM 1 FROM studio.training_plans
        WHERE id=target_plan AND user_id=member AND status='active' FOR UPDATE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT starts_at,ends_at,timezone_snapshot INTO period FROM studio.training_weeks
        WHERE id=target_week AND user_id=member AND training_plan_id=target_plan AND status='open'
          AND starts_on<=slot_day AND slot_day<ends_on FOR SHARE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    IF chosen_at IS NOT NULL AND (chosen_at<period.starts_at OR chosen_at>=period.ends_at
       OR (chosen_at AT TIME ZONE period.timezone_snapshot)::date<>slot_day)
       THEN RETURN NULL; END IF;

    IF slot_kind IS NULL OR slot_kind NOT IN ('primary','assessment','additional')
        OR (slot_kind='additional' AND (request_key IS NULL OR seq IS NOT NULL))
        OR (slot_kind<>'additional' AND (assignment IS NULL OR seq IS NULL OR seq<=0 OR request_key IS NOT NULL))
        THEN RETURN NULL; END IF;
    IF assignment IS NOT NULL THEN
        PERFORM 1 FROM studio.user_programs a
            WHERE a.id=assignment AND a.user_id=member AND a.training_plan_id=target_plan
              AND a.program_version_id=source_version AND a.status IN ('pending','active')
              AND a.assignment_role=CASE WHEN slot_kind='assessment' THEN 'assessment' ELSE 'primary' END
              AND a.starts_on<=slot_day AND (a.ends_on IS NULL OR slot_day<=a.ends_on) FOR SHARE;
        IF NOT FOUND THEN RETURN NULL; END IF;
    END IF;
    PERFORM 1 FROM studio.program_workouts w
        JOIN studio.program_versions v ON v.id=w.program_version_id
        JOIN studio.programs p ON p.id=v.program_id
        WHERE w.id=source_workout AND v.id=source_version AND v.publication_state='published'
          AND p.archived_at IS NULL AND (p.visibility='catalog' OR p.owner_user_id=member)
          AND p.kind=CASE WHEN slot_kind='assessment' THEN 'assessment' ELSE 'regular' END
          AND (slot_kind<>'additional' OR w.standalone_allowed) FOR SHARE OF p,v,w;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT * INTO previous FROM studio.scheduled_workouts
        WHERE user_id=member AND ((request_key IS NOT NULL AND request_id=request_key)
          OR (seq IS NOT NULL AND user_program_id=assignment AND sequence_number=seq)) FOR UPDATE;
    observed_at := clock_timestamp();
    IF observed_at < paid.current_period_start OR observed_at >= paid.current_period_end
        THEN RETURN NULL; END IF;
    IF previous.id IS NOT NULL THEN
        IF (previous.training_plan_id,previous.training_week_id,previous.program_version_id,
            previous.program_workout_id,previous.origin_kind,previous.scheduled_for,previous.scheduled_at,
            previous.user_program_id) IS DISTINCT FROM
           (target_plan,target_week,source_version,source_workout,slot_kind,slot_day,chosen_at,assignment)
            THEN RETURN jsonb_build_object('error','conflict'); END IF;
        RETURN jsonb_build_object('id',previous.id);
    END IF;
    INSERT INTO studio.scheduled_workouts
        (user_id,training_plan_id,training_week_id,program_version_id,program_workout_id,origin_kind,
         scheduled_for,scheduled_at,user_program_id,sequence_number,request_id)
    VALUES (member,target_plan,target_week,source_version,source_workout,slot_kind,slot_day,chosen_at,
        assignment,seq,request_key) RETURNING id INTO saved;
    UPDATE studio.training_plans SET row_version=row_version+1,context_revision=context_revision+1
        WHERE id=target_plan;
    RETURN jsonb_build_object('id',saved);
END
$slot$
""")
    op.execute(
        f"REVOKE ALL ON FUNCTION {SIGNATURE} FROM PUBLIC, anon, authenticated, studio_auth_runtime, studio_web, studio_worker"
    )
    op.execute(f"GRANT EXECUTE ON FUNCTION {SIGNATURE} TO studio_web")


def downgrade() -> None:
    raise RuntimeError("Preserve calendar history and use forward repair")
