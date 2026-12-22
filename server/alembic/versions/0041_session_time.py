"""One open server clock per session. Unconfirmed background gaps are never summed."""

from alembic import op

revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
CREATE TABLE studio.session_time_segments (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    training_session_id uuid NOT NULL,
    user_id uuid NOT NULL,
    started_at timestamptz NOT NULL,
    confirmed_at timestamptz NOT NULL,
    prompt_at timestamptz,
    ended_at timestamptz,
    action text NOT NULL CHECK(action IN ('start','pause','resume','check','include','exclude')),
    revision integer NOT NULL CHECK(revision>0),
    CONSTRAINT fk_segment_owner FOREIGN KEY(training_session_id,user_id)
        REFERENCES studio.training_sessions(id,user_id),
    CONSTRAINT uq_segment_revision UNIQUE(training_session_id,revision),
    CONSTRAINT ck_segment_prompt CHECK(prompt_at IS NULL OR
        (ended_at IS NULL AND isfinite(prompt_at) AND prompt_at>=confirmed_at)),
    CONSTRAINT ck_segment_order CHECK(
        isfinite(started_at) AND isfinite(confirmed_at) AND confirmed_at>=started_at
        AND (ended_at IS NULL OR ended_at=confirmed_at))
)
""")
    op.execute("""
CREATE UNIQUE INDEX uq_open_segment ON studio.session_time_segments(training_session_id)
WHERE ended_at IS NULL
""")
    op.execute("ALTER TABLE studio.session_time_segments ENABLE ROW LEVEL SECURITY")
    op.execute("""
REVOKE ALL ON studio.session_time_segments FROM PUBLIC, anon, authenticated,
    studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("GRANT SELECT ON studio.session_time_segments TO studio_web")
    op.execute("""
CREATE POLICY own_segments ON studio.session_time_segments FOR SELECT TO studio_web USING (
    user_id=NULLIF(current_setting('studio.user_id',true),'')::uuid
    AND EXISTS (SELECT FROM studio.users u WHERE u.id=user_id AND u.is_active))
""")
    op.execute("""
CREATE FUNCTION studio.guard_segment() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $guard$
DECLARE
    parent studio.training_sessions%ROWTYPE;
BEGIN
    IF TG_OP='DELETE' THEN
        RAISE EXCEPTION 'Cannot remove training time' USING ERRCODE='23514';
    END IF;
    SELECT * INTO parent FROM studio.training_sessions
        WHERE id=NEW.training_session_id AND user_id=NEW.user_id FOR UPDATE;
    IF NOT FOUND OR parent.status NOT IN ('in_progress','paused')
        OR NEW.started_at<parent.started_at OR NEW.confirmed_at>clock_timestamp()
        OR NEW.prompt_at>clock_timestamp() THEN
        RAISE EXCEPTION 'Invalid training interval' USING ERRCODE='23514';
    END IF;
    IF TG_OP='UPDATE' AND (
        OLD.ended_at IS NOT NULL OR NEW.confirmed_at<OLD.confirmed_at
        OR NEW.revision<OLD.revision OR
        (OLD.id,OLD.user_id,OLD.training_session_id,OLD.started_at)
        IS DISTINCT FROM (NEW.id,NEW.user_id,NEW.training_session_id,NEW.started_at)
    ) THEN RAISE EXCEPTION 'Immutable training time' USING ERRCODE='23514'; END IF;
    -- The parent lock serializes appends. Only the last, open interval can change.
    IF TG_OP='INSERT' AND EXISTS (
        SELECT FROM studio.session_time_segments t WHERE t.training_session_id=parent.id
          AND (t.ended_at IS NULL OR t.ended_at>NEW.started_at OR t.revision>=NEW.revision)
    ) THEN RAISE EXCEPTION 'Overlapping training intervals' USING ERRCODE='23514'; END IF;
    RETURN NEW;
END
$guard$
""")
    op.execute("REVOKE ALL ON FUNCTION studio.guard_segment() FROM PUBLIC")
    op.execute("""
CREATE TRIGGER enforce_segment BEFORE INSERT OR UPDATE OR DELETE ON studio.session_time_segments
FOR EACH ROW EXECUTE FUNCTION studio.guard_segment()
""")
    op.execute("""
CREATE FUNCTION studio.start_clock() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $clock$
BEGIN
    INSERT INTO studio.session_time_segments
        (training_session_id,user_id,started_at,confirmed_at,action,revision)
    VALUES (NEW.id,NEW.user_id,NEW.started_at,NEW.started_at,'start',NEW.row_version);
    RETURN NEW;
END
$clock$
""")
    op.execute("REVOKE ALL ON FUNCTION studio.start_clock() FROM PUBLIC")
    op.execute("""
CREATE TRIGGER initial_clock AFTER INSERT ON studio.training_sessions
FOR EACH ROW WHEN (NEW.status='in_progress') EXECUTE FUNCTION studio.start_clock()
""")
    op.execute("""
CREATE FUNCTION studio.stop_clock() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $clock$
BEGIN
    -- If another command closes the session, preserve only confirmed activity.
    UPDATE studio.session_time_segments SET ended_at=confirmed_at,prompt_at=NULL
        WHERE training_session_id=OLD.id AND user_id=OLD.user_id AND ended_at IS NULL;
    RETURN NEW;
END
$clock$
""")
    op.execute("REVOKE ALL ON FUNCTION studio.stop_clock() FROM PUBLIC")
    op.execute("""
CREATE TRIGGER final_clock BEFORE UPDATE OF status ON studio.training_sessions
FOR EACH ROW WHEN (OLD.status='in_progress' AND NEW.status<>'in_progress')
EXECUTE FUNCTION studio.stop_clock()
""")
    op.execute("""
INSERT INTO studio.session_time_segments
    (training_session_id,user_id,started_at,confirmed_at,action,revision)
SELECT id,user_id,started_at,started_at,'start',row_version
FROM studio.training_sessions WHERE status='in_progress'
""")
    op.execute("""
CREATE FUNCTION studio.time_session(session_key uuid, op_name text, expected integer)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $clock$
DECLARE
    member uuid:=NULLIF(current_setting('studio.user_id',true),'')::uuid;
    paid record;
    plan_key uuid;
    h studio.training_sessions%ROWTYPE;
    seg studio.session_time_segments%ROWTYPE;
    moment timestamptz;
    long_gap boolean;
    conflict jsonb:=jsonb_build_object('error','conflict');
BEGIN
    PERFORM 1 FROM studio.users WHERE id=member AND is_active AND role='member' FOR NO KEY UPDATE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT training_plan_id INTO plan_key FROM studio.training_sessions
        WHERE id=session_key AND user_id=member;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT current_period_start,current_period_end INTO paid FROM studio.subscriptions
        WHERE user_id=member AND plan_code IN ('essential','plus','pro','pro-plus')
            AND (status='active' OR (status='trialing' AND plan_code IN ('essential','plus')))
        FOR SHARE;
    IF NOT FOUND THEN RETURN jsonb_build_object('error','unpaid'); END IF;
    PERFORM 1 FROM studio.training_plans WHERE id=plan_key AND user_id=member AND status='active'
        FOR UPDATE;
    IF NOT FOUND THEN RETURN conflict; END IF;
    SELECT * INTO h FROM studio.training_sessions
        WHERE id=session_key AND user_id=member AND training_plan_id=plan_key FOR UPDATE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT * INTO seg FROM studio.session_time_segments
        WHERE training_session_id=h.id AND user_id=member ORDER BY revision DESC LIMIT 1 FOR UPDATE;
    moment:=clock_timestamp();
    IF moment<paid.current_period_start OR moment>=paid.current_period_end THEN
        RETURN jsonb_build_object('error','unpaid');
    END IF;
    IF h.status NOT IN ('in_progress','paused') OR expected IS NULL OR expected<1
        OR op_name IS NULL OR op_name NOT IN ('pause','resume','check','include','exclude')
        OR moment<h.started_at OR moment<seg.confirmed_at
    THEN RETURN conflict; END IF;
    IF expected=h.row_version THEN
        IF op_name='resume' THEN
            IF h.status<>'paused' OR (seg.id IS NOT NULL AND seg.ended_at IS NULL)
            THEN RETURN conflict; END IF;
        ELSE
            IF h.status<>'in_progress' OR seg.id IS NULL OR seg.ended_at IS NOT NULL
            THEN RETURN conflict; END IF;
            long_gap:=seg.prompt_at IS NOT NULL OR moment-seg.confirmed_at>=interval '5 minutes';
            IF long_gap AND (op_name IN ('check','pause') OR seg.prompt_at IS NULL) THEN
                -- Freeze a single offer across tabs. Waiting in the dialog is not active time.
                IF seg.prompt_at IS NULL THEN
                    UPDATE studio.session_time_segments SET prompt_at=moment
                        WHERE id=seg.id RETURNING prompt_at INTO seg.prompt_at;
                END IF;
                RETURN jsonb_build_object('error','time_confirmation_required',
                    'gap_ms',floor(extract(epoch FROM seg.prompt_at-seg.confirmed_at)*1000));
            END IF;
            IF NOT long_gap AND op_name IN ('include','exclude') THEN RETURN conflict; END IF;
            IF op_name IN ('include','exclude') THEN
                UPDATE studio.session_time_segments SET prompt_at=NULL,
                    confirmed_at=CASE WHEN op_name='include' THEN seg.prompt_at ELSE confirmed_at END,
                    ended_at=CASE WHEN op_name='include' THEN seg.prompt_at ELSE confirmed_at END
                    WHERE id=seg.id;
            ELSE
                UPDATE studio.session_time_segments SET confirmed_at=moment,
                    ended_at=CASE WHEN op_name='pause' THEN moment END,
                    action=op_name,revision=h.row_version+1 WHERE id=seg.id;
            END IF;
        END IF;
        IF op_name IN ('resume','include','exclude') THEN
            INSERT INTO studio.session_time_segments
                (training_session_id,user_id,started_at,confirmed_at,action,revision)
            VALUES (h.id,member,moment,moment,op_name,h.row_version+1);
        END IF;
        UPDATE studio.training_sessions SET row_version=row_version+1,
            data_revision=data_revision+1,
            status=CASE WHEN op_name='pause' THEN 'paused' ELSE 'in_progress' END
            WHERE id=session_key RETURNING * INTO h;
        UPDATE studio.training_plans SET context_revision=context_revision+1 WHERE id=plan_key;
    ELSIF expected<>h.row_version-1 OR seg.revision IS DISTINCT FROM h.row_version
        OR seg.action IS DISTINCT FROM op_name THEN RETURN conflict;
    END IF;
    RETURN (SELECT jsonb_build_object('status',h.status,'revision',h.row_version,
        'data_revision',h.data_revision,'confirmed_at',max(confirmed_at),
        'active_ms',floor(extract(epoch FROM sum(confirmed_at-started_at))*1000))
        FROM studio.session_time_segments WHERE training_session_id=h.id AND user_id=member);
END
$clock$
""")
    op.execute("""
REVOKE ALL ON FUNCTION studio.time_session(uuid,text,integer)
    FROM PUBLIC, anon, authenticated, studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("GRANT EXECUTE ON FUNCTION studio.time_session(uuid,text,integer) TO studio_web")


def downgrade() -> None:
    raise RuntimeError("Preserve recorded training time and use forward repair")
