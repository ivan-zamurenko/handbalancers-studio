"""One reviewed calendar change per member and coach."""

from alembic import op

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None

PRIMARY = "studio.assign_primary(uuid,uuid,date,uuid,integer,uuid)"
ANCHOR = "studio.assign_primary_anchor(uuid,uuid,date,uuid,integer,uuid)"
CALENDAR = "studio.coach_calendar(uuid,uuid,date,smallint[],text)"
ROLES = "PUBLIC, anon, authenticated, studio_auth_runtime, studio_web, studio_worker"


def upgrade() -> None:
    # Preserve the old API, but require a reviewed diff to replace a calendar.
    op.execute(f"ALTER FUNCTION {PRIMARY} RENAME TO assign_primary_anchor")
    op.execute(f"REVOKE ALL ON FUNCTION {ANCHOR} FROM {ROLES}")
    op.execute("""
CREATE FUNCTION studio.assign_primary(member_id uuid, source_id uuid, first_day date,
    expected_plan uuid, expected_revision integer, predecessor uuid)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $legacy$
DECLARE
    result jsonb;
BEGIN
    result := studio.assign_primary_anchor(member_id,source_id,first_day,
        expected_plan,expected_revision,predecessor);
    IF result ? 'id' AND EXISTS (
        SELECT FROM studio.scheduled_workouts WHERE training_plan_id=expected_plan AND user_id=member_id
          AND origin_kind='primary' AND status='planned' AND scheduled_for>=first_day
    ) THEN
        RAISE EXCEPTION USING ERRCODE='P0810';
    END IF;
    RETURN result;
EXCEPTION WHEN SQLSTATE 'P0810' THEN
    RETURN jsonb_build_object('error','stale','current','{}'::jsonb);
END
$legacy$
""")
    op.execute("""
CREATE FUNCTION studio.coach_calendar(target uuid, source uuid, first_day date,
    selected smallint[], confirmation text)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $calendar$
DECLARE
    actor uuid := NULLIF(current_setting('studio.user_id',true),'')::uuid;
    member_zone text;
    grant_key uuid;
    paid record;
    plan record;
    previous uuid;
    template record;
    profile record;
    days smallint[];
    offsets integer[];
    additions jsonb;
    removals jsonb;
    proposal jsonb;
    deadline bigint;
    token text;
    moment timestamptz;
    assignment jsonb;
    plan_id uuid;
    assigned uuid;
    slot record;
    slot_number integer := 1;
    sunday date;
    period uuid;
    stale constant jsonb := jsonb_build_object('error','stale');
    invalid constant jsonb := jsonb_build_object('error','date');
    denied constant jsonb := jsonb_build_object('error','denied');
BEGIN
    -- Same lock order as primary assignment, week creation and slot commands.
    PERFORM 1 FROM studio.users WHERE id=actor AND is_active AND role='coach' FOR SHARE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT timezone INTO member_zone FROM studio.users
        WHERE id=target AND role='member' AND is_active FOR NO KEY UPDATE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT id INTO grant_key FROM studio.coach_member_access
        WHERE coach_user_id=actor AND user_id=target AND status='active'
          AND granted_at<=statement_timestamp() AND revoked_at IS NULL FOR SHARE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT current_period_start,current_period_end,row_version INTO paid FROM studio.subscriptions
        WHERE user_id=target AND status='active' AND plan_code IN ('pro','pro-plus') FOR SHARE;
    IF NOT FOUND OR clock_timestamp()<paid.current_period_start
        OR clock_timestamp()>=paid.current_period_end THEN RETURN denied; END IF;
    IF confirmation='authorize' THEN RETURN '{}'::jsonb; END IF;
    SELECT id,row_version,context_revision,status INTO plan FROM studio.training_plans
        WHERE user_id=target AND status IN ('active','paused') FOR UPDATE;
    IF plan.status='paused' THEN RETURN stale; END IF;
    SELECT id INTO previous FROM studio.user_programs
        WHERE training_plan_id=plan.id AND assignment_role='primary'
          AND status IN ('pending','active','paused') FOR UPDATE;
    SELECT v.translations_snapshot->>'title' AS title,v.version_number INTO template
        FROM studio.program_versions v JOIN studio.programs p ON p.id=v.program_id
        WHERE v.id=source AND v.publication_state='published'
          AND p.visibility='catalog' AND p.archived_at IS NULL AND p.kind='regular' FOR SHARE OF p,v;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT weekdays,session_minutes,row_version INTO profile FROM studio.onboarding_profiles
        WHERE user_id=target FOR SHARE;
    IF NOT FOUND THEN RETURN invalid; END IF;
    days := coalesce(selected,profile.weekdays);
    moment := clock_timestamp();
    IF moment<paid.current_period_start OR moment>=paid.current_period_end THEN RETURN denied; END IF;
    IF first_day IS NULL OR NOT isfinite(first_day)
       OR first_day < (moment AT TIME ZONE member_zone)::date OR first_day > DATE '9999-12-31'
       OR array_ndims(days) IS DISTINCT FROM 1 OR cardinality(days) NOT BETWEEN 1 AND 3
       OR NOT days <@ profile.weekdays OR NOT studio.has_distinct_elements(days)
        THEN RETURN invalid; END IF;

    -- Each programme week is a seven-day window anchored on the selected start.
    SELECT array_agg(n ORDER BY n) INTO offsets FROM (
        SELECT (d-extract(isodow FROM first_day)::int+7)%7 AS n FROM unnest(days) d
    ) AS ordered;
    WITH workouts AS (
        SELECT id,titles,planned_minutes,week_number,position,
               row_number() OVER (PARTITION BY week_number ORDER BY position)::int AS ordinal
        FROM studio.program_workouts WHERE program_version_id=source
    )
    SELECT jsonb_agg(jsonb_build_object('program_workout_id',id,'titles',titles,
            'scheduled_for',first_day+(week_number-1)*7+offsets[ordinal],
            'week_number',week_number,'planned_minutes',planned_minutes) ORDER BY week_number,position)
        INTO additions FROM workouts HAVING max(ordinal)<=cardinality(days)
          AND max(first_day+(week_number-1)*7+offsets[ordinal])<=DATE '9999-12-31';
    IF additions IS NULL THEN RETURN invalid; END IF;
    -- Moving a replacement earlier can also reach the still-planned tail
    -- of an older predecessor. Lock the whole affected portion of this plan.
    PERFORM 1 FROM studio.scheduled_workouts
        WHERE user_id=target AND training_plan_id=plan.id AND origin_kind='primary'
          AND status='planned' AND scheduled_for>=first_day ORDER BY id FOR UPDATE;
    moment := clock_timestamp();
    IF moment>=paid.current_period_end THEN RETURN denied; END IF;
    IF first_day < (moment AT TIME ZONE member_zone)::date THEN RETURN stale; END IF;
    SELECT coalesce(jsonb_agg(to_jsonb(old) ORDER BY old.scheduled_for,old.id),'[]'::jsonb)
        INTO removals FROM (
            SELECT id,scheduled_for,row_version FROM studio.scheduled_workouts
            WHERE user_id=target AND training_plan_id=plan.id
              AND origin_kind='primary' AND status='planned' AND scheduled_for>=first_day
              AND (scheduled_at IS NULL OR scheduled_at>=moment)
        ) old;
    IF EXISTS (
        SELECT FROM jsonb_to_recordset(additions) AS item(scheduled_for date)
        JOIN studio.scheduled_workouts s ON s.user_id=target AND s.scheduled_for=item.scheduled_for
        WHERE s.status<>'cancelled' AND NOT EXISTS (
            SELECT FROM jsonb_to_recordset(removals) r(id uuid) WHERE r.id=s.id)
    ) THEN RETURN stale; END IF;
    -- Do not reopen closed periods or reinterpret existing weeks in a new zone.
    IF EXISTS (
        WITH requested AS (
            SELECT DISTINCT scheduled_for-extract(dow FROM scheduled_for)::int AS first
            FROM jsonb_to_recordset(additions) AS item(scheduled_for date)
        )
        SELECT FROM requested JOIN studio.training_weeks w ON w.user_id=target
          AND (w.starts_on=requested.first OR tstzrange(w.starts_at,w.ends_at,'[)') &&
            tstzrange(studio.week_boundary(requested.first,member_zone),
                      studio.week_boundary(requested.first+7,member_zone),'[)'))
        WHERE w.status<>'open' OR w.timezone_snapshot<>member_zone
           OR w.training_plan_id IS DISTINCT FROM plan.id
    ) THEN RETURN stale; END IF;

    proposal := jsonb_build_object('title',template.title,'version_number',template.version_number,
        'timezone',member_zone,'available_weekdays',profile.weekdays,'weekdays',days,
        'starts_on',first_day,'create',additions,'cancel',removals);
    IF confirmation IS NULL THEN
        deadline := floor(extract(epoch FROM moment))::bigint+900;
    ELSE
        IF confirmation !~ '^[0-9]{10}:[0-9a-f]{64}$' THEN RETURN stale; END IF;
        deadline := left(confirmation,10)::bigint;
        IF deadline<=extract(epoch FROM moment) OR deadline>extract(epoch FROM moment)+900
            THEN RETURN stale; END IF;
    END IF;
    -- Freshness only. The caller cannot supply a list of changes or authority.
    token := deadline::text || ':' || encode(sha256(convert_to(jsonb_build_array(
        deadline,actor,target,grant_key,paid.row_version,plan.id,plan.row_version,
        plan.context_revision,previous,profile.row_version,source,proposal)::text,'UTF8')),'hex');
    IF confirmation IS NULL THEN
        RETURN proposal || jsonb_build_object('preview_token',token);
    END IF;
    IF confirmation<>token OR deadline<=extract(epoch FROM clock_timestamp()) THEN RETURN stale; END IF;

    assignment := studio.assign_primary_anchor(target,source,first_day,plan.id,
        coalesce(plan.row_version,0),previous);
    IF assignment IS NULL OR assignment ? 'error' THEN RETURN assignment; END IF;
    assigned := (assignment->>'id')::uuid;
    plan_id := (assignment->>'training_plan_id')::uuid;
    UPDATE studio.user_programs SET schedule_snapshot=jsonb_set(schedule_snapshot,'{weekdays}',to_jsonb(days))
        WHERE id=assigned;
    UPDATE studio.scheduled_workouts s SET status='cancelled',row_version=s.row_version+1
        FROM jsonb_to_recordset(removals) r(id uuid) WHERE s.id=r.id AND s.user_id=target;

    FOR slot IN SELECT * FROM jsonb_to_recordset(additions)
        AS item(program_workout_id uuid,scheduled_for date) ORDER BY scheduled_for
    LOOP
        sunday := slot.scheduled_for-extract(dow FROM slot.scheduled_for)::int;
        SELECT id INTO period FROM studio.training_weeks WHERE user_id=target AND starts_on=sunday
            AND training_plan_id=plan_id AND timezone_snapshot=member_zone AND status='open' FOR UPDATE;
        IF NOT FOUND THEN
            INSERT INTO studio.training_weeks(user_id,training_plan_id,starts_on,ends_on,
                starts_at,ends_at,timezone_snapshot,target_minutes,plan_snapshot)
            VALUES (target,plan_id,sunday,sunday+7,studio.week_boundary(sunday,member_zone),
                studio.week_boundary(sunday+7,member_zone),member_zone,
                profile.session_minutes*cardinality(profile.weekdays),
                jsonb_build_object('session_minutes',profile.session_minutes,'weekdays',profile.weekdays))
            RETURNING id INTO period;
        END IF;
        INSERT INTO studio.scheduled_workouts(user_id,training_plan_id,training_week_id,
            program_version_id,program_workout_id,user_program_id,origin_kind,sequence_number,scheduled_for)
        VALUES (target,plan_id,period,source,slot.program_workout_id,assigned,'primary',
            slot_number,slot.scheduled_for);
        slot_number := slot_number+1;
    END LOOP;
    RETURN jsonb_build_object('id',assigned);
EXCEPTION WHEN exclusion_violation OR unique_violation THEN
    -- The exception block rolls back the anchor and every dependent write.
    RETURN stale;
END
$calendar$
""")
    for signature in (PRIMARY, CALENDAR):
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM {ROLES}")
        op.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO studio_web")


def downgrade() -> None:
    raise RuntimeError("Preserve assignment and calendar history; use forward repair")
