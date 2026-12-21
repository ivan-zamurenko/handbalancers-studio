"""A prescription belongs to one program tree and a published exercise version."""

from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None

VISIBLE = """EXISTS (SELECT 1 FROM studio.workout_blocks b
 WHERE b.id=workout_block_id AND b.program_version_id=program_exercises.program_version_id)"""
DRAFT = f"""{VISIBLE} AND EXISTS (SELECT 1 FROM studio.program_versions v
 WHERE v.id=program_version_id AND v.publication_state='draft')"""
LISTED = """EXISTS (SELECT 1 FROM studio.published_catalog c
 WHERE c.version_id=program_exercises.exercise_version_id AND c.exercise_id=program_exercises.exercise_id)"""


def upgrade() -> None:
    op.execute("""
CREATE TABLE studio.program_exercises (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    workout_block_id uuid NOT NULL,
    program_version_id uuid NOT NULL,
    exercise_id uuid NOT NULL,
    exercise_version_id uuid NOT NULL,
    position smallint NOT NULL CHECK (position>0),
    side_mode text NOT NULL CHECK (side_mode IN ('none','bilateral','per_side')),
    notes_snapshot jsonb CHECK (
        jsonb_typeof(notes_snapshot)='object' AND notes_snapshot ?& ARRAY['uk','en']
        AND notes_snapshot - 'uk' - 'en' = '{}'::jsonb
        AND jsonb_typeof(notes_snapshot->'uk')='string' AND jsonb_typeof(notes_snapshot->'en')='string'
        AND length(notes_snapshot->>'uk') BETWEEN 1 AND 2000 AND (notes_snapshot->>'uk') ~ '[^[:space:]]'
        AND length(notes_snapshot->>'en') BETWEEN 1 AND 2000 AND (notes_snapshot->>'en') ~ '[^[:space:]]'
    ),
    CONSTRAINT fk_prescription_block FOREIGN KEY (workout_block_id,program_version_id)
        REFERENCES studio.workout_blocks (id,program_version_id),
    CONSTRAINT fk_prescription_exercise FOREIGN KEY (exercise_version_id,exercise_id)
        REFERENCES studio.exercise_versions (id,exercise_id),
    CONSTRAINT uq_prescription_anchor UNIQUE (id,program_version_id),
    CONSTRAINT uq_prescription_order UNIQUE (workout_block_id,position)
)
""")
    op.execute(
        "CREATE INDEX ix_prescription_source ON studio.program_exercises(exercise_version_id,exercise_id)"
    )
    op.execute("ALTER TABLE studio.program_exercises ENABLE ROW LEVEL SECURITY")
    op.execute("""
REVOKE ALL ON studio.program_exercises FROM PUBLIC, anon, authenticated,
    studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("""
GRANT SELECT, INSERT (workout_block_id,program_version_id,exercise_id,exercise_version_id,position,side_mode,notes_snapshot),
    UPDATE (side_mode,notes_snapshot) ON studio.program_exercises TO studio_web
""")
    op.execute(
        f"CREATE POLICY read_own ON studio.program_exercises FOR SELECT TO studio_web USING ({VISIBLE})"
    )
    op.execute(
        f"CREATE POLICY create_own ON studio.program_exercises FOR INSERT TO studio_web WITH CHECK ({DRAFT} AND {LISTED})"
    )
    op.execute(
        f"CREATE POLICY edit_own ON studio.program_exercises FOR UPDATE TO studio_web USING ({DRAFT}) WITH CHECK ({DRAFT})"
    )
    op.execute("""
CREATE TRIGGER guard_program_exercises BEFORE INSERT OR UPDATE OR DELETE
ON studio.program_exercises FOR EACH ROW EXECUTE FUNCTION studio_private.guard_program_child()
""")


def downgrade() -> None:
    raise RuntimeError("Preserve prescribed exercises and use forward repair")
