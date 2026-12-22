"""Member set results. Each write is guarded by session status and a slot revision."""

from alembic import op

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None

SIGNATURE = (
    "studio.record_set(uuid,uuid,uuid,uuid,integer,text,text,integer,bigint,numeric,text,integer)"
)


def upgrade() -> None:
    op.execute("""
CREATE TABLE studio.set_logs (
    id uuid PRIMARY KEY,
    session_exercise_id uuid NOT NULL,
    user_id uuid NOT NULL,
    target_set_id uuid REFERENCES studio.program_set_targets(id),
    set_number smallint NOT NULL CHECK (set_number>0),
    side text NOT NULL CHECK (side IN ('none','both','left','right')),
    status text NOT NULL CHECK (status IN ('completed','skipped')),
    tracking_kind text NOT NULL CHECK (tracking_kind IN ('reps','duration','reps_load')),
    reps integer CHECK (reps>=0),
    duration_ms bigint CHECK (duration_ms>=0),
    load_kg numeric CHECK (load_kg>=0 AND load_kg<'Infinity'::numeric),
    skip_reason text CHECK (length(skip_reason) BETWEEN 1 AND 500 AND skip_reason ~ '[^[:space:]]'),
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    row_version integer NOT NULL DEFAULT 1 CHECK (row_version>0),
    CONSTRAINT fk_log_exercise FOREIGN KEY(session_exercise_id,user_id)
        REFERENCES studio.session_exercises(id,user_id),
    CONSTRAINT uq_recorded_set UNIQUE(session_exercise_id,set_number,side),
    CONSTRAINT ck_log_values CHECK (
        (status='skipped' AND reps IS NULL AND duration_ms IS NULL AND load_kg IS NULL)
        OR (status='completed' AND skip_reason IS NULL
          AND (reps IS NOT NULL)=(tracking_kind IN ('reps','reps_load'))
          AND (load_kg IS NOT NULL)=(tracking_kind='reps_load')
          AND (duration_ms IS NOT NULL)=(tracking_kind='duration')))
)
""")
    op.execute("ALTER TABLE studio.set_logs ENABLE ROW LEVEL SECURITY")
    op.execute("""
REVOKE ALL ON studio.set_logs FROM PUBLIC, anon, authenticated,
    studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("GRANT SELECT ON studio.set_logs TO studio_web")
    op.execute("""
CREATE POLICY own_log ON studio.set_logs FOR SELECT TO studio_web
USING (user_id=NULLIF(current_setting('studio.user_id',true),'')::uuid
   AND EXISTS (SELECT FROM studio.users u WHERE u.id=user_id AND u.is_active))
""")
    op.execute("""
CREATE FUNCTION studio.check_set_source() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $guard$
DECLARE
    item studio.session_exercises%ROWTYPE;
    target uuid;
BEGIN
    IF TG_OP='DELETE' THEN
        RAISE EXCEPTION 'No destructive edits to recorded attempts' USING ERRCODE='23514';
    END IF;
    IF TG_OP='UPDATE' AND (
        (OLD.id,OLD.session_exercise_id,OLD.user_id,OLD.target_set_id,OLD.set_number,OLD.side,OLD.recorded_at)
        IS DISTINCT FROM
        (NEW.id,NEW.session_exercise_id,NEW.user_id,NEW.target_set_id,NEW.set_number,NEW.side,NEW.recorded_at)
        OR NEW.row_version<>OLD.row_version+1
    ) THEN RAISE EXCEPTION 'Locked result identity' USING ERRCODE='23514'; END IF;
    SELECT x.* INTO item FROM studio.session_exercises x
        JOIN studio.training_sessions h ON h.id=x.training_session_id AND h.user_id=x.user_id
        WHERE x.id=NEW.session_exercise_id AND x.user_id=NEW.user_id AND h.status='in_progress'
        FOR UPDATE OF h;
    IF NOT FOUND OR item.tracking_kind<>NEW.tracking_kind OR NOT COALESCE(
        CASE item.prescription_snapshot->>'side_mode'
            WHEN 'none' THEN NEW.side='none'
            WHEN 'bilateral' THEN NEW.side='both'
            WHEN 'per_side' THEN NEW.side IN ('left','right')
        END,false)
    THEN RAISE EXCEPTION 'Invalid execution' USING ERRCODE='23514'; END IF;
    SELECT (t->>'id')::uuid INTO target
        FROM jsonb_array_elements(item.prescription_snapshot->'targets') t
        WHERE (t->>'set_number')::integer=NEW.set_number AND t->>'side'=NEW.side;
    IF target IS DISTINCT FROM NEW.target_set_id THEN
        RAISE EXCEPTION 'Incorrect target' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END
$guard$
""")
    op.execute("REVOKE ALL ON FUNCTION studio.check_set_source() FROM PUBLIC")
    op.execute("""
CREATE TRIGGER validate_log_source BEFORE INSERT OR UPDATE OR DELETE ON studio.set_logs
FOR EACH ROW EXECUTE FUNCTION studio.check_set_source()
""")
    op.execute("""
CREATE FUNCTION studio.record_set(
    session_key uuid, log_key uuid, exercise_key uuid, target_key uuid, ordinal integer,
    chosen_side text, outcome text, actual_reps integer, elapsed_ms bigint, weight numeric,
    reason text, expected integer)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $log$
DECLARE
    member uuid:=NULLIF(current_setting('studio.user_id',true),'')::uuid;
    paid record;
    plan_key uuid;
    h studio.training_sessions%ROWTYPE;
    kind text;
    previous studio.set_logs%ROWTYPE;
    moment timestamptz;
BEGIN
    PERFORM 1 FROM studio.users WHERE id=member AND is_active AND role='member' FOR NO KEY UPDATE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT current_period_start,current_period_end INTO paid FROM studio.subscriptions
        WHERE user_id=member AND plan_code IN ('essential','plus','pro','pro-plus')
            AND (status='active' OR (status='trialing' AND plan_code IN ('essential','plus')))
        FOR SHARE;
    IF NOT FOUND THEN RETURN jsonb_build_object('error','unpaid'); END IF;
    SELECT training_plan_id INTO plan_key FROM studio.training_sessions
        WHERE id=session_key AND user_id=member;
    IF NOT FOUND THEN RETURN NULL; END IF;
    PERFORM 1 FROM studio.training_plans WHERE id=plan_key AND user_id=member AND status='active'
        FOR UPDATE;
    IF NOT FOUND THEN RETURN jsonb_build_object('error','conflict'); END IF;
    SELECT * INTO h FROM studio.training_sessions
        WHERE id=session_key AND user_id=member AND training_plan_id=plan_key FOR UPDATE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    IF h.status<>'in_progress' OR expected IS NULL OR expected<0 THEN
        RETURN jsonb_build_object('error','conflict');
    END IF;
    SELECT tracking_kind INTO kind FROM studio.session_exercises
        WHERE id=exercise_key AND training_session_id=h.id AND user_id=member;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT * INTO previous FROM studio.set_logs WHERE id=log_key AND user_id=member FOR UPDATE;
    moment:=clock_timestamp();
    IF moment<paid.current_period_start OR moment>=paid.current_period_end THEN
        RETURN jsonb_build_object('error','unpaid');
    END IF;
    IF previous.id IS NOT NULL THEN
        IF (previous.session_exercise_id,previous.target_set_id,previous.set_number,previous.side)
           IS DISTINCT FROM (exercise_key,target_key,ordinal,chosen_side)
        THEN RETURN jsonb_build_object('error','conflict'); END IF;
        IF expected IN (previous.row_version-1,previous.row_version)
            AND (previous.status,previous.reps,previous.duration_ms,previous.load_kg,previous.skip_reason)
            IS NOT DISTINCT FROM (outcome,actual_reps,elapsed_ms,weight,reason)
        THEN RETURN jsonb_build_object('id',log_key); END IF;
        IF previous.row_version<>expected THEN RETURN jsonb_build_object('error','conflict'); END IF;
        UPDATE studio.set_logs SET status=outcome,reps=actual_reps,duration_ms=elapsed_ms,
            load_kg=weight,skip_reason=reason,updated_at=moment,row_version=row_version+1
            WHERE id=log_key AND user_id=member;
    ELSE
        IF EXISTS (SELECT FROM studio.set_logs WHERE id=log_key AND user_id<>member)
        THEN RETURN NULL; END IF;
        IF expected<>0 THEN RETURN jsonb_build_object('error','conflict'); END IF;
        INSERT INTO studio.set_logs (id,session_exercise_id,user_id,target_set_id,set_number,side,
            status,tracking_kind,reps,duration_ms,load_kg,skip_reason,recorded_at,updated_at)
        VALUES (log_key,exercise_key,member,target_key,ordinal,chosen_side,outcome,kind,
            actual_reps,elapsed_ms,weight,reason,moment,moment)
        ON CONFLICT DO NOTHING;
        IF NOT FOUND THEN
            IF EXISTS (SELECT FROM studio.set_logs WHERE id=log_key AND user_id<>member)
            THEN RETURN NULL; END IF;
            RETURN jsonb_build_object('error','conflict');
        END IF;
    END IF;
    UPDATE studio.training_sessions SET data_revision=data_revision+1 WHERE id=h.id;
    UPDATE studio.training_plans SET context_revision=context_revision+1 WHERE id=plan_key;
    RETURN jsonb_build_object('id',log_key);
END
$log$
""")
    op.execute(
        f"REVOKE ALL ON FUNCTION {SIGNATURE} FROM PUBLIC, anon, authenticated, studio_auth_runtime, studio_web, studio_worker"
    )
    op.execute(f"GRANT EXECUTE ON FUNCTION {SIGNATURE} TO studio_web")


def downgrade() -> None:
    raise RuntimeError("Preserve recorded results and use forward repair")
