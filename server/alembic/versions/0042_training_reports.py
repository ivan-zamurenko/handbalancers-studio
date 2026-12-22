"""Close a guided workout and record its facts exactly once."""

from alembic import op

revision = "0042"
down_revision = "0041"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
CREATE TABLE studio.training_reports (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    training_session_id uuid NOT NULL,
    user_id uuid NOT NULL,
    version_number integer NOT NULL CHECK(version_number>0),
    source_data_revision integer NOT NULL CHECK(source_data_revision>0),
    algorithm_version integer NOT NULL CHECK(algorithm_version>0),
    completed_at timestamptz NOT NULL,
    completion_kind text NOT NULL CHECK(completion_kind IN ('full','partial')),
    reason text CHECK(length(reason) BETWEEN 1 AND 500 AND reason ~ '[^[:space:]]'),
    active_ms bigint NOT NULL CHECK(active_ms>=0),
    payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object'),
    CONSTRAINT fk_report_owner FOREIGN KEY(training_session_id,user_id)
        REFERENCES studio.training_sessions(id,user_id),
    CONSTRAINT uq_report_version UNIQUE(training_session_id,version_number),
    CONSTRAINT uq_report_origin UNIQUE(training_session_id,source_data_revision,algorithm_version)
)
""")
    op.execute("ALTER TABLE studio.training_reports ENABLE ROW LEVEL SECURITY")
    op.execute("""
REVOKE ALL ON studio.training_reports FROM PUBLIC, anon, authenticated,
    studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("GRANT SELECT ON studio.training_reports TO studio_web")
    op.execute("""
CREATE POLICY own_reports ON studio.training_reports FOR SELECT TO studio_web USING (
    user_id=NULLIF(current_setting('studio.user_id',true),'')::uuid
    AND EXISTS (SELECT FROM studio.users u WHERE u.id=user_id AND u.is_active))
""")
    op.execute("""
CREATE FUNCTION studio.freeze_report() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $guard$
BEGIN
    RAISE EXCEPTION 'Training reports are immutable' USING ERRCODE='23514';
END
$guard$
""")
    op.execute("REVOKE ALL ON FUNCTION studio.freeze_report() FROM PUBLIC")
    op.execute("""
CREATE TRIGGER immutable_report BEFORE UPDATE OR DELETE ON studio.training_reports
FOR EACH ROW EXECUTE FUNCTION studio.freeze_report()
""")
    op.execute("""
CREATE FUNCTION studio.completion_facts(session_key uuid, member uuid) RETURNS jsonb
LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $facts$
WITH exercises AS (
    SELECT id,position,tracking_kind,prescription_snapshot
    FROM studio.session_exercises WHERE training_session_id=session_key AND user_id=member
), slots AS (
    SELECT x.id,x.position,x.tracking_kind,t AS target,
        (t->>'set_number')::integer AS ordinal,t->>'side' AS side
    FROM exercises x CROSS JOIN LATERAL jsonb_array_elements(x.prescription_snapshot->'targets') t
    UNION ALL
    SELECT x.id,x.position,x.tracking_kind,NULL::jsonb,l.set_number,l.side
    FROM exercises x JOIN studio.set_logs l ON l.session_exercise_id=x.id AND l.user_id=member
    WHERE l.target_set_id IS NULL
), facts AS (
    SELECT s.*,l.id AS log_id,coalesce(l.status,'not_recorded') AS status,
        l.reps,l.duration_ms,l.load_kg::text AS load_kg,
        CASE WHEN s.target IS NOT NULL AND l.status='completed' THEN
            CASE s.tracking_kind
                WHEN 'duration' THEN l.duration_ms>=(s.target->>'duration_ms_min')::bigint
                WHEN 'reps' THEN l.reps>=(s.target->>'reps_min')::integer
                WHEN 'reps_load' THEN l.reps>=(s.target->>'reps_min')::integer
                    AND l.load_kg>=(s.target->>'load_kg')::numeric
            END
        END AS target_met
    FROM slots s LEFT JOIN studio.set_logs l ON l.session_exercise_id=s.id AND l.user_id=member
        AND l.set_number=s.ordinal AND l.side=s.side
        AND l.target_set_id IS NOT DISTINCT FROM (s.target->>'id')::uuid
)
SELECT jsonb_build_object('technique_status','unreviewed',
    'counts',jsonb_build_object(
        'planned',count(target),
        'completed',count(target) FILTER(WHERE status='completed'),
        'skipped',count(target) FILTER(WHERE status='skipped'),
        'not_recorded',count(target) FILTER(WHERE status='not_recorded'),
        'extra',count(*) FILTER(WHERE target IS NULL),
        'met',count(*) FILTER(WHERE target_met)),
    'sets',jsonb_agg(jsonb_build_object(
        'session_exercise_id',id,'log_id',log_id,'position',position,'tracking_kind',tracking_kind,
        'set_number',ordinal,'side',side,'target',target,'target_met',target_met,
        'status',status,'reps',reps,'duration_ms',duration_ms,'load_kg',load_kg
    ) ORDER BY position,ordinal,side))
FROM facts
$facts$
""")
    op.execute("REVOKE ALL ON FUNCTION studio.completion_facts(uuid,uuid) FROM PUBLIC")
    op.execute("""
CREATE FUNCTION studio.complete_session(session_key uuid, expected integer, kind text, why text)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $finish$
DECLARE
    member uuid:=NULLIF(current_setting('studio.user_id',true),'')::uuid;
    paid record;
    plan_key uuid;
    slot uuid;
    occurrence_status text;
    h studio.training_sessions%ROWTYPE;
    seg studio.session_time_segments%ROWTYPE;
    moment timestamptz;
    report_key uuid;
    facts jsonb;
    planned integer;
    recorded integer;
    elapsed bigint;
    conflict jsonb:=jsonb_build_object('error','conflict');
BEGIN
    PERFORM 1 FROM studio.users WHERE id=member AND is_active AND role='member' FOR NO KEY UPDATE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT training_plan_id,scheduled_workout_id INTO plan_key,slot FROM studio.training_sessions
        WHERE id=session_key AND user_id=member AND source='guided';
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT current_period_start,current_period_end INTO paid FROM studio.subscriptions
        WHERE user_id=member AND plan_code IN ('essential','plus','pro','pro-plus')
            AND (status='active' OR (status='trialing' AND plan_code IN ('essential','plus')))
        FOR SHARE;
    IF NOT FOUND THEN RETURN jsonb_build_object('error','unpaid'); END IF;
    PERFORM 1 FROM studio.training_plans WHERE id=plan_key AND user_id=member AND status='active'
        FOR UPDATE;
    IF NOT FOUND THEN RETURN conflict; END IF;
    SELECT status INTO occurrence_status FROM studio.scheduled_workouts
        WHERE id=slot AND training_plan_id=plan_key AND user_id=member FOR UPDATE;
    IF NOT FOUND THEN RETURN conflict; END IF;
    SELECT * INTO h FROM studio.training_sessions WHERE id=session_key AND user_id=member
        AND training_plan_id=plan_key AND scheduled_workout_id=slot FOR UPDATE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT * INTO seg FROM studio.session_time_segments
        WHERE training_session_id=h.id AND user_id=member ORDER BY revision DESC LIMIT 1 FOR UPDATE;
    moment:=clock_timestamp();
    IF moment<paid.current_period_start OR moment>=paid.current_period_end THEN
        RETURN jsonb_build_object('error','unpaid');
    END IF;
    IF expected IS DISTINCT FROM h.data_revision OR kind IS NULL OR kind NOT IN ('full','partial')
    THEN RETURN conflict; END IF;
    IF h.status='completed' AND occurrence_status='completed' THEN
        SELECT id INTO report_key FROM studio.training_reports
            WHERE training_session_id=h.id AND user_id=member AND version_number=1
                AND completion_kind=kind AND reason IS NOT DISTINCT FROM why
                AND source_data_revision=expected;
        IF NOT FOUND THEN RETURN conflict; END IF;
        RETURN jsonb_build_object('id',report_key);
    END IF;
    IF h.status NOT IN ('in_progress','paused') OR occurrence_status<>'in_progress'
        OR seg.id IS NULL OR moment<seg.confirmed_at
        OR (h.status='in_progress')<>(seg.ended_at IS NULL)
    THEN RETURN conflict; END IF;
    IF seg.ended_at IS NULL AND (seg.prompt_at IS NOT NULL OR
        moment-seg.confirmed_at>=interval '5 minutes') THEN
        RETURN jsonb_build_object('error','time_confirmation_required');
    END IF;
    facts:=studio.completion_facts(session_key,member);
    planned:=(facts#>>'{counts,planned}')::integer;
    recorded:=(facts#>>'{counts,completed}')::integer;
    IF planned=0 OR (kind='full')<>(planned=recorded) THEN RETURN conflict; END IF;
    IF seg.ended_at IS NULL THEN
        UPDATE studio.session_time_segments SET confirmed_at=moment,ended_at=moment WHERE id=seg.id;
    END IF;
    SELECT floor(extract(epoch FROM sum(ended_at-started_at))*1000) INTO elapsed
        FROM studio.session_time_segments WHERE training_session_id=h.id AND user_id=member;
    UPDATE studio.training_sessions SET status='completed',row_version=row_version+1 WHERE id=h.id;
    UPDATE studio.scheduled_workouts SET status='completed',row_version=row_version+1 WHERE id=slot;
    UPDATE studio.training_plans SET row_version=row_version+1,context_revision=context_revision+1
        WHERE id=plan_key;
    INSERT INTO studio.training_reports
        (training_session_id,user_id,version_number,source_data_revision,algorithm_version,
         completed_at,completion_kind,reason,active_ms,payload)
        VALUES (h.id,member,1,expected,1,moment,kind,why,elapsed,facts) RETURNING id INTO report_key;
    RETURN jsonb_build_object('id',report_key);
END
$finish$
""")
    op.execute("""
REVOKE ALL ON FUNCTION studio.complete_session(uuid,integer,text,text)
    FROM PUBLIC, anon, authenticated, studio_auth_runtime, studio_web, studio_worker
""")
    op.execute(
        "GRANT EXECUTE ON FUNCTION studio.complete_session(uuid,integer,text,text) TO studio_web"
    )


def downgrade() -> None:
    raise RuntimeError("Preserve immutable training reports and use forward repair")
