"""Ordered blocks, tied to their workout and its exact draft version."""

from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None

VISIBLE = """EXISTS (SELECT 1 FROM studio.program_workouts w
 WHERE w.id=program_workout_id AND w.program_version_id=workout_blocks.program_version_id)"""
DRAFT = f"""{VISIBLE} AND EXISTS (SELECT 1 FROM studio.program_versions v
 WHERE v.id=program_version_id AND v.publication_state='draft')"""


def upgrade() -> None:
    op.execute("""
CREATE TABLE studio.workout_blocks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    program_version_id uuid NOT NULL,
    program_workout_id uuid NOT NULL,
    position smallint NOT NULL CHECK (position>0),
    block_kind text NOT NULL CHECK (block_kind IN ('warmup','main','cooldown','custom')),
    title jsonb NOT NULL CHECK (
        jsonb_typeof(title)='object' AND title ?& ARRAY['uk','en']
        AND title - 'uk' - 'en' = '{}'::jsonb
        AND jsonb_typeof(title->'uk')='string' AND jsonb_typeof(title->'en')='string'
        AND length(title->>'uk') BETWEEN 1 AND 240 AND (title->>'uk') ~ '[^[:space:]]'
        AND length(title->>'en') BETWEEN 1 AND 240 AND (title->>'en') ~ '[^[:space:]]'
    ),
    CONSTRAINT fk_block_workout FOREIGN KEY (program_workout_id,program_version_id)
        REFERENCES studio.program_workouts (id,program_version_id),
    CONSTRAINT uq_block_anchor UNIQUE (id,program_version_id),
    CONSTRAINT uq_block_order UNIQUE (program_workout_id,position)
)
""")
    op.execute("ALTER TABLE studio.workout_blocks ENABLE ROW LEVEL SECURITY")
    op.execute("""
REVOKE ALL ON studio.workout_blocks FROM PUBLIC, anon, authenticated,
    studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("""
GRANT SELECT, INSERT (program_workout_id,program_version_id,position,block_kind,title),
    UPDATE (block_kind,title) ON studio.workout_blocks TO studio_web
""")
    op.execute(
        f"CREATE POLICY read_own ON studio.workout_blocks FOR SELECT TO studio_web USING ({VISIBLE})"
    )
    op.execute(
        f"CREATE POLICY create_own ON studio.workout_blocks FOR INSERT TO studio_web WITH CHECK ({DRAFT})"
    )
    op.execute(
        f"CREATE POLICY edit_own ON studio.workout_blocks FOR UPDATE TO studio_web USING ({DRAFT}) WITH CHECK ({DRAFT})"
    )
    op.execute("""
CREATE TRIGGER guard_workout_blocks BEFORE INSERT OR UPDATE OR DELETE
ON studio.workout_blocks FOR EACH ROW EXECUTE FUNCTION studio_private.guard_program_child()
""")


def downgrade() -> None:
    raise RuntimeError("Preserve blocks and use forward repair")
