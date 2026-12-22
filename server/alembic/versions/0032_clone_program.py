"""Copy published sources without granting direct access to other authors' tables."""

from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
CREATE FUNCTION studio.clone_program(source_id uuid, mode text) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $clone$
DECLARE
    actor uuid := NULLIF(current_setting('studio.user_id', true),'')::uuid;
    author_role text;
    src record;
    dest_program uuid;
    dest_version uuid;
    next_number integer;
    next_revision integer := 1;
BEGIN
    IF mode IS NULL OR mode NOT IN ('new_revision','private_derivative') THEN RETURN NULL; END IF;
    SELECT role INTO author_role FROM studio.users
        WHERE id=actor AND is_active AND role IN ('member','coach') FOR SHARE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    IF author_role='member' THEN
        PERFORM 1 FROM studio.subscriptions s WHERE s.user_id=actor
          AND s.plan_code IN ('essential','plus','pro','pro-plus')
          AND (s.status='active' OR (s.status='trialing' AND s.plan_code IN ('essential','plus')))
          AND s.current_period_start <= transaction_timestamp()
          AND transaction_timestamp() < s.current_period_end FOR SHARE;
        IF NOT FOUND THEN RETURN NULL; END IF;
    END IF;

    -- Serialize revisions on the identity only. Derivatives share a read lock.
    IF mode='new_revision' THEN
        PERFORM 1 FROM studio.programs p JOIN studio.program_versions v ON v.program_id=p.id
        WHERE v.id=source_id AND v.publication_state='published'
          AND p.owner_user_id=actor AND p.archived_at IS NULL
          AND (author_role='coach' OR (p.visibility='private' AND p.kind='regular'))
        FOR UPDATE OF p;
        IF NOT FOUND THEN RETURN NULL; END IF;
    END IF;
    SELECT p.id,p.kind,v.translations_snapshot->>'title' AS title INTO src
    FROM studio.program_versions v JOIN studio.programs p ON p.id=v.program_id
    WHERE v.id=source_id AND v.publication_state='published' AND p.archived_at IS NULL
        AND (p.owner_user_id=actor OR (p.visibility='catalog' AND mode='private_derivative'))
        AND (author_role='coach' OR p.kind='regular')
    FOR SHARE OF p;
    IF NOT FOUND THEN RETURN NULL; END IF;

    PERFORM 1 FROM studio.exercises e WHERE e.id IN (
        SELECT x.exercise_id FROM studio.program_exercises x WHERE x.program_version_id=source_id
    ) ORDER BY e.id FOR SHARE;
    IF src.title IS NULL OR EXISTS (
        SELECT FROM studio.program_exercises x
        WHERE x.program_version_id=source_id AND NOT EXISTS (
            SELECT FROM studio.published_catalog c
            WHERE c.version_id=x.exercise_version_id AND c.exercise_id=x.exercise_id
        )
    ) THEN
        RAISE EXCEPTION 'Invalid source' USING ERRCODE='23514',CONSTRAINT='ck_clone_source';
    END IF;

    IF mode='new_revision' THEN
        dest_program := src.id;
        IF EXISTS(SELECT FROM studio.program_versions v WHERE v.program_id=dest_program
                  AND v.publication_state='draft') THEN
            RAISE EXCEPTION 'Draft already exists' USING ERRCODE='23505',CONSTRAINT='uq_program_draft';
        END IF;
        -- Rename commands address the identity. Never recycle their revision
        -- tokens, even when branching from an older publication.
        SELECT max(v.version_number)+1,max(v.row_version)+1 INTO next_number,next_revision
            FROM studio.program_versions v
            WHERE v.program_id=dest_program;
        UPDATE studio.programs SET title=src.title,updated_at=now() WHERE id=dest_program;
    ELSE
        INSERT INTO studio.programs(owner_user_id,title,visibility,kind)
        VALUES(actor,src.title,'private',src.kind) RETURNING id INTO dest_program;
        next_number := 1;
    END IF;
    INSERT INTO studio.program_versions(program_id,version_number,created_by_user_id,
                                         created_actor_type,source_program_version_id,row_version)
    VALUES(dest_program,next_number,actor,author_role,source_id,next_revision) RETURNING id INTO dest_version;

    -- Map parent IDs by their unique positions under the newly created version.
    INSERT INTO studio.program_workouts(program_version_id,week_number,position,titles,
                                        planned_minutes,standalone_allowed,planning_metadata)
    SELECT dest_version,week_number,position,titles,planned_minutes,standalone_allowed,planning_metadata
    FROM studio.program_workouts WHERE program_version_id=source_id;

    INSERT INTO studio.workout_blocks(program_version_id,program_workout_id,position,block_kind,title)
    SELECT dest_version,dw.id,b.position,b.block_kind,b.title
    FROM studio.workout_blocks b
    JOIN studio.program_workouts w ON w.id=b.program_workout_id
    JOIN studio.program_workouts dw ON dw.program_version_id=dest_version
         AND (dw.week_number,dw.position)=(w.week_number,w.position)
    WHERE b.program_version_id=source_id;

    INSERT INTO studio.program_exercises(program_version_id,workout_block_id,exercise_id,
                                         exercise_version_id,position,side_mode,notes_snapshot)
    SELECT dest_version,db.id,x.exercise_id,x.exercise_version_id,x.position,x.side_mode,x.notes_snapshot
    FROM studio.program_exercises x
    JOIN studio.workout_blocks b ON b.id=x.workout_block_id
    JOIN studio.program_workouts w ON w.id=b.program_workout_id
    JOIN studio.program_workouts dw ON dw.program_version_id=dest_version
         AND (dw.week_number,dw.position)=(w.week_number,w.position)
    JOIN studio.workout_blocks db ON db.program_workout_id=dw.id AND db.position=b.position
    WHERE x.program_version_id=source_id;

    INSERT INTO studio.program_set_targets(program_version_id,program_exercise_id,set_number,side,
                tracking_kind,reps_min,reps_max,duration_ms_min,duration_ms_max,load_kg,rest_ms)
    SELECT dest_version,dx.id,t.set_number,t.side,t.tracking_kind,t.reps_min,t.reps_max,
           t.duration_ms_min,t.duration_ms_max,t.load_kg,t.rest_ms
    FROM studio.program_set_targets t
    JOIN studio.program_exercises x ON x.id=t.program_exercise_id
    JOIN studio.workout_blocks b ON b.id=x.workout_block_id
    JOIN studio.program_workouts w ON w.id=b.program_workout_id
    JOIN studio.program_workouts dw ON dw.program_version_id=dest_version
         AND (dw.week_number,dw.position)=(w.week_number,w.position)
    JOIN studio.workout_blocks db ON db.program_workout_id=dw.id AND db.position=b.position
    JOIN studio.program_exercises dx ON dx.workout_block_id=db.id AND dx.position=x.position
    WHERE x.program_version_id=source_id;
    RETURN dest_program;
END
$clone$
""")
    op.execute("""
REVOKE ALL ON FUNCTION studio.clone_program(uuid,text) FROM PUBLIC, anon,
    authenticated, studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("GRANT EXECUTE ON FUNCTION studio.clone_program(uuid,text) TO studio_web")


def downgrade() -> None:
    raise RuntimeError("Preserve source lineage and use forward repair")
