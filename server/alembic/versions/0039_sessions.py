"""One guided session per occurrence. Immutable source snapshot, no copied media URLs."""

from alembic import op

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
CREATE TABLE studio.training_sessions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES studio.users(id),
    training_plan_id uuid NOT NULL,
    scheduled_workout_id uuid NOT NULL,
    program_version_id uuid NOT NULL,
    user_program_id uuid,
    source text NOT NULL CHECK (source='guided'),
    status text NOT NULL CHECK (status IN ('in_progress','paused','completed','abandoned')),
    started_at timestamptz NOT NULL,
    performed_on date NOT NULL,
    timezone_snapshot text NOT NULL,
    workout_snapshot jsonb NOT NULL CHECK (jsonb_typeof(workout_snapshot)='object'),
    data_revision integer NOT NULL DEFAULT 1 CHECK (data_revision>0),
    row_version integer NOT NULL DEFAULT 1 CHECK (row_version>0),
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_session_occurrence UNIQUE (scheduled_workout_id),
    CONSTRAINT uq_session_owner UNIQUE (id,user_id),
    CONSTRAINT uq_session_source UNIQUE (id,user_id,program_version_id),
    CONSTRAINT fk_session_occurrence
        FOREIGN KEY (scheduled_workout_id,user_id,training_plan_id,program_version_id)
        REFERENCES studio.scheduled_workouts (id,user_id,training_plan_id,program_version_id),
    CONSTRAINT fk_session_assignment
        FOREIGN KEY (user_program_id,user_id,training_plan_id,program_version_id)
        REFERENCES studio.user_programs (id,user_id,training_plan_id,program_version_id)
)
""")
    op.execute("""
CREATE UNIQUE INDEX uq_live_session ON studio.training_sessions(user_id)
    WHERE status IN ('in_progress','paused')
""")
    op.execute("""
CREATE TABLE studio.session_exercises (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    training_session_id uuid NOT NULL,
    user_id uuid NOT NULL,
    program_version_id uuid NOT NULL,
    program_exercise_id uuid NOT NULL,
    exercise_version_id uuid NOT NULL REFERENCES studio.exercise_versions(id),
    position smallint NOT NULL CHECK (position>0),
    tracking_kind text NOT NULL CHECK (tracking_kind IN ('reps','duration','reps_load')),
    prescription_snapshot jsonb NOT NULL CHECK (jsonb_typeof(prescription_snapshot)='object'),
    snapshot_schema_version integer NOT NULL DEFAULT 1 CHECK (snapshot_schema_version>0),
    row_version integer NOT NULL DEFAULT 1 CHECK (row_version>0),
    CONSTRAINT fk_performance_session FOREIGN KEY (training_session_id,user_id,program_version_id)
        REFERENCES studio.training_sessions (id,user_id,program_version_id),
    CONSTRAINT fk_performance_source FOREIGN KEY (program_exercise_id,program_version_id)
        REFERENCES studio.program_exercises (id,program_version_id),
    CONSTRAINT uq_performance_owner UNIQUE (id,user_id),
    CONSTRAINT uq_performance_order UNIQUE (training_session_id,position),
    CONSTRAINT uq_performance_source UNIQUE (training_session_id,program_exercise_id)
)
""")
    for table in ("training_sessions", "session_exercises"):
        op.execute(f"ALTER TABLE studio.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""
REVOKE ALL ON studio.{table} FROM PUBLIC, anon, authenticated,
    studio_auth_runtime, studio_web, studio_worker
""")
        op.execute(f"GRANT SELECT ON studio.{table} TO studio_web")
        op.execute(f"""
CREATE POLICY own_training ON studio.{table} FOR SELECT TO studio_web USING (
    user_id=NULLIF(current_setting('studio.user_id',true),'')::uuid AND
    EXISTS (SELECT FROM studio.users u WHERE u.id=user_id AND u.is_active)
)
""")
    op.execute("""
CREATE FUNCTION studio.guard_execution() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $guard$
BEGIN
    IF TG_OP='DELETE' THEN
        RAISE EXCEPTION 'Training history cannot be deleted' USING ERRCODE='23514';
    END IF;
    IF TG_TABLE_NAME='training_sessions' THEN
        IF TG_OP='UPDATE' THEN
            IF OLD.status IN ('completed','abandoned') OR
               (to_jsonb(NEW)-'row_version'-'data_revision'-'status') IS DISTINCT FROM
               (to_jsonb(OLD)-'row_version'-'data_revision'-'status') THEN
                RAISE EXCEPTION 'Locked session source' USING ERRCODE='23514';
            END IF;
        ELSIF NOT EXISTS (
            SELECT FROM studio.scheduled_workouts s WHERE s.id=NEW.scheduled_workout_id
                AND s.user_program_id IS NOT DISTINCT FROM NEW.user_program_id
                AND s.program_workout_id::text=NEW.workout_snapshot->>'program_workout_id'
        ) THEN
            RAISE EXCEPTION 'Invalid execution source' USING ERRCODE='23514';
        END IF;
    ELSE
        IF TG_OP='UPDATE' OR NOT EXISTS (
            SELECT FROM studio.training_sessions h
            JOIN studio.scheduled_workouts s ON s.id=h.scheduled_workout_id
            JOIN studio.workout_blocks b ON b.program_workout_id=s.program_workout_id
            JOIN studio.program_exercises x ON x.workout_block_id=b.id
            JOIN studio.exercise_versions v ON v.id=x.exercise_version_id
            WHERE h.id=NEW.training_session_id AND x.id=NEW.program_exercise_id
                AND v.id=NEW.exercise_version_id AND v.tracking_kind=NEW.tracking_kind
        ) THEN
            RAISE EXCEPTION 'Locked or mismatched prescription' USING ERRCODE='23514';
        END IF;
    END IF;
    RETURN NEW;
END
$guard$
""")
    op.execute("REVOKE ALL ON FUNCTION studio.guard_execution() FROM PUBLIC")
    for table in ("training_sessions", "session_exercises"):
        op.execute(f"""
CREATE TRIGGER freeze_execution BEFORE INSERT OR UPDATE OR DELETE ON studio.{table}
FOR EACH ROW EXECUTE FUNCTION studio.guard_execution()
""")
    op.execute("""
CREATE FUNCTION studio.start_guided(slot_id uuid, expected integer)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $start$
DECLARE
    member uuid := NULLIF(current_setting('studio.user_id',true),'')::uuid;
    paid record;
    plan_id uuid;
    s studio.scheduled_workouts%ROWTYPE;
    saved uuid;
    zone text;
    moment timestamptz;
    meta jsonb;
BEGIN
    PERFORM 1 FROM studio.users WHERE id=member AND is_active AND role='member' FOR NO KEY UPDATE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT current_period_start,current_period_end INTO paid FROM studio.subscriptions
        WHERE user_id=member AND plan_code IN ('essential','plus','pro','pro-plus')
            AND (status='active' OR (status='trialing' AND plan_code IN ('essential','plus')))
        FOR SHARE;
    IF NOT FOUND THEN RETURN jsonb_build_object('error','unpaid'); END IF;
    SELECT training_plan_id INTO plan_id FROM studio.scheduled_workouts
        WHERE id=slot_id AND user_id=member;
    IF NOT FOUND THEN RETURN NULL; END IF;
    PERFORM 1 FROM studio.training_plans WHERE id=plan_id AND user_id=member FOR UPDATE;
    SELECT * INTO s FROM studio.scheduled_workouts
        WHERE id=slot_id AND user_id=member AND training_plan_id=plan_id FOR UPDATE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    moment := clock_timestamp();
    IF moment<paid.current_period_start OR moment>=paid.current_period_end THEN
        RETURN jsonb_build_object('error','unpaid');
    END IF;
    SELECT id INTO saved FROM studio.training_sessions
        WHERE scheduled_workout_id=s.id AND user_id=member;
    IF FOUND THEN RETURN jsonb_build_object('id',saved); END IF;
    IF EXISTS (SELECT FROM studio.training_sessions
        WHERE user_id=member AND status IN ('in_progress','paused')) THEN
        RETURN jsonb_build_object('error','active_session_exists');
    END IF;
    IF s.status<>'planned' OR s.row_version IS DISTINCT FROM expected OR NOT EXISTS (
        SELECT FROM studio.training_plans WHERE id=plan_id AND user_id=member AND status='active'
    ) THEN RETURN jsonb_build_object('error','conflict'); END IF;
    SELECT timezone_snapshot INTO zone FROM studio.training_weeks
        WHERE id=s.training_week_id AND user_id=member AND status='open' FOR SHARE;
    IF NOT FOUND THEN RETURN jsonb_build_object('error','conflict'); END IF;
    SELECT jsonb_build_object(
        'schema_version',1,'program_workout_id',w.id,'titles',w.titles,
        'program_title',v.translations_snapshot->>'title','version_number',v.version_number,
        'origin_kind',s.origin_kind,'planned_minutes',w.planned_minutes
    ) INTO meta FROM studio.program_workouts w
        JOIN studio.program_versions v ON v.id=w.program_version_id
        JOIN studio.programs p ON p.id=v.program_id
        WHERE w.id=s.program_workout_id AND v.id=s.program_version_id
            AND v.publication_state='published' AND p.archived_at IS NULL
            AND (p.visibility='catalog' OR p.owner_user_id=member)
        FOR SHARE OF p,v,w;
    IF NOT FOUND THEN RETURN jsonb_build_object('error','conflict'); END IF;
    PERFORM e.id FROM studio.workout_blocks b
        JOIN studio.program_exercises x ON x.workout_block_id=b.id
        JOIN studio.exercises e ON e.id=x.exercise_id
        WHERE b.program_workout_id=s.program_workout_id ORDER BY e.id FOR SHARE OF e;
    moment:=clock_timestamp();
    IF moment<paid.current_period_start OR moment>=paid.current_period_end THEN
        RETURN jsonb_build_object('error','unpaid');
    END IF;
    -- The catalogue uses the transaction start as its entitlement boundary.
    -- A newly activated period must be read in a fresh transaction.
    IF NOT EXISTS (
        SELECT FROM studio.available_program_rows r
        WHERE r.version_id=s.program_version_id AND r.workout_id=s.program_workout_id
    ) OR EXISTS (
        SELECT FROM studio.available_program_rows r
        WHERE r.version_id=s.program_version_id AND r.workout_id=s.program_workout_id
            AND (r.prescription_id IS NULL OR jsonb_array_length(r.targets)=0 OR NOT EXISTS (
                SELECT FROM studio.published_catalog c WHERE c.version_id=r.exercise_version_id
            ))
    ) THEN RETURN jsonb_build_object('error','conflict'); END IF;
    INSERT INTO studio.training_sessions
        (user_id,training_plan_id,scheduled_workout_id,program_version_id,user_program_id,
         source,status,started_at,performed_on,timezone_snapshot,workout_snapshot)
    VALUES (member,plan_id,s.id,s.program_version_id,s.user_program_id,
         'guided','in_progress',moment,(moment AT TIME ZONE zone)::date,zone,meta)
    RETURNING id INTO saved;
    INSERT INTO studio.session_exercises
        (training_session_id,user_id,program_version_id,program_exercise_id,exercise_version_id,
         position,tracking_kind,prescription_snapshot)
    SELECT saved,member,r.version_id,r.prescription_id,r.exercise_version_id,
        row_number() OVER (ORDER BY r.block_position,r.exercise_position),r.tracking_kind,
        jsonb_build_object(
            'block_id',r.block_id,'block_title',r.block_title,'block_kind',r.block_kind,
            'exercise_id',r.exercise_id,'side_mode',r.side_mode,'notes',r.notes_snapshot,
            'units',jsonb_build_object('rest','ms','duration','ms','load','kg','reps','count'),
            'translations',(SELECT jsonb_object_agg(t->>'locale',t)
                FROM jsonb_array_elements(r.translations_snapshot) AS t),
            'targets',r.targets)
    FROM studio.available_program_rows r
    WHERE r.version_id=s.program_version_id AND r.workout_id=s.program_workout_id;
    IF NOT FOUND THEN RAISE EXCEPTION 'No visible prescriptions' USING ERRCODE='23514'; END IF;
    UPDATE studio.scheduled_workouts SET status='in_progress',row_version=row_version+1
        WHERE id=s.id;
    UPDATE studio.training_plans SET row_version=row_version+1,context_revision=context_revision+1
        WHERE id=plan_id;
    RETURN jsonb_build_object('id',saved);
END
$start$
""")
    op.execute("""
REVOKE ALL ON FUNCTION studio.start_guided(uuid,integer) FROM PUBLIC, anon, authenticated,
    studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("GRANT EXECUTE ON FUNCTION studio.start_guided(uuid,integer) TO studio_web")


def downgrade() -> None:
    raise RuntimeError("Preserve guided training history and use forward repair")
