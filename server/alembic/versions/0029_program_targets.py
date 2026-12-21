"""Prescribed slots are separate from workout facts."""

from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None

VISIBLE = """EXISTS (SELECT 1 FROM studio.program_exercises p
 WHERE p.id=program_exercise_id AND p.program_version_id=program_set_targets.program_version_id)"""
DRAFT = f"""{VISIBLE} AND EXISTS (SELECT 1 FROM studio.program_versions v
 WHERE v.id=program_version_id AND v.publication_state='draft')"""


def upgrade() -> None:
    op.execute("""
CREATE TABLE studio.program_set_targets (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    program_version_id uuid NOT NULL,
    program_exercise_id uuid NOT NULL,
    set_number smallint NOT NULL CHECK (set_number>0),
    side text NOT NULL CHECK (side IN ('none','both','left','right')),
    tracking_kind text NOT NULL CHECK (tracking_kind IN ('reps','duration','reps_load')),
    reps_min integer, reps_max integer,
    duration_ms_min bigint, duration_ms_max bigint,
    load_kg numeric,
    rest_ms integer NOT NULL CHECK (rest_ms>=0),
    CHECK (
        (tracking_kind='duration' AND duration_ms_min IS NOT NULL AND duration_ms_max IS NOT NULL
            AND duration_ms_min>0 AND duration_ms_max>=duration_ms_min
            AND reps_min IS NULL AND reps_max IS NULL)
        OR (tracking_kind IN ('reps','reps_load') AND reps_min IS NOT NULL AND reps_max IS NOT NULL
            AND reps_min>0 AND reps_max>=reps_min
            AND duration_ms_min IS NULL AND duration_ms_max IS NULL)
    ),
    CHECK (
        (tracking_kind='reps_load' AND load_kg IS NOT NULL AND load_kg>0 AND load_kg<'Infinity'::numeric)
        OR (tracking_kind<>'reps_load' AND load_kg IS NULL)
    ),
    CONSTRAINT fk_target_prescription FOREIGN KEY (program_exercise_id, program_version_id)
        REFERENCES studio.program_exercises (id, program_version_id),
    CONSTRAINT uq_target_slot UNIQUE (program_exercise_id, set_number, side)
)
""")
    op.execute("ALTER TABLE studio.program_set_targets ENABLE ROW LEVEL SECURITY")
    op.execute("""
REVOKE ALL ON studio.program_set_targets FROM PUBLIC, anon, authenticated,
    studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("""
GRANT SELECT, DELETE, INSERT (program_exercise_id,program_version_id,set_number,side,
    tracking_kind,reps_min,reps_max,duration_ms_min,duration_ms_max,load_kg,rest_ms)
    ON studio.program_set_targets TO studio_web
""")
    op.execute(
        f"CREATE POLICY read_own ON studio.program_set_targets FOR SELECT TO studio_web USING ({VISIBLE})"
    )
    op.execute(
        f"CREATE POLICY set_own ON studio.program_set_targets FOR INSERT TO studio_web WITH CHECK ({DRAFT})"
    )
    op.execute(
        f"CREATE POLICY clear_own ON studio.program_set_targets FOR DELETE TO studio_web USING ({DRAFT})"
    )
    # PostgreSQL invokes same-phase triggers in name order. Lock before resolving
    # the current side and the measurement of the pinned, visible exercise.
    op.execute("""
CREATE TRIGGER guard_target_root BEFORE INSERT OR UPDATE OR DELETE
ON studio.program_set_targets FOR EACH ROW EXECUTE FUNCTION studio_private.guard_program_child()
""")
    op.execute("""
CREATE FUNCTION studio_private.validate_target_slot() RETURNS trigger
LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog, pg_temp AS $guard$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM studio.program_exercises p
        JOIN studio.published_catalog c ON c.version_id=p.exercise_version_id AND c.exercise_id=p.exercise_id
        WHERE p.id=NEW.program_exercise_id AND c.tracking_kind=NEW.tracking_kind AND (
            (p.side_mode='none' AND NEW.side='none') OR (p.side_mode='bilateral' AND NEW.side='both')
            OR (p.side_mode='per_side' AND NEW.side IN ('left','right'))
        )
    ) THEN
        RAISE EXCEPTION 'Invalid target' USING ERRCODE='23514', CONSTRAINT='ck_target_source';
    END IF;
    RETURN NEW;
END
$guard$
""")
    op.execute("""
CREATE TRIGGER validate_target BEFORE INSERT OR UPDATE ON studio.program_set_targets
FOR EACH ROW EXECUTE FUNCTION studio_private.validate_target_slot()
""")
    op.execute("""
CREATE FUNCTION studio_private.guard_target_side() RETURNS trigger
LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog, pg_temp AS $guard$
BEGIN
    IF NEW.side_mode IS DISTINCT FROM OLD.side_mode AND EXISTS (
        SELECT 1 FROM studio.program_set_targets t WHERE t.program_exercise_id=OLD.id
    ) THEN
        RAISE EXCEPTION 'Clear targets before changing side mode' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END
$guard$
""")
    op.execute("""
CREATE TRIGGER validate_side_mode BEFORE UPDATE OF side_mode ON studio.program_exercises
FOR EACH ROW EXECUTE FUNCTION studio_private.guard_target_side()
""")
    for name in ("validate_target_slot", "guard_target_side"):
        op.execute(
            f"REVOKE ALL ON FUNCTION studio_private.{name}() FROM PUBLIC, anon, authenticated, studio_auth_runtime, studio_web, studio_worker"
        )


def downgrade() -> None:
    raise RuntimeError("Preserve author targets and use forward repair")
