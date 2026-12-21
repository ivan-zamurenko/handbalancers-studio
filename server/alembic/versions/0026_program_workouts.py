"""Week order and reusable draft root guard for program children."""

from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

VISIBLE = "EXISTS (SELECT 1 FROM studio.program_versions v WHERE v.id=program_version_id)"
DRAFT = """EXISTS (SELECT 1 FROM studio.program_versions v
 WHERE v.id=program_version_id AND v.publication_state='draft')"""


def upgrade() -> None:
    op.execute("""
CREATE TABLE studio.program_workouts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    program_version_id uuid NOT NULL REFERENCES studio.program_versions(id),
    week_number smallint NOT NULL CHECK (week_number>0),
    position smallint NOT NULL CHECK (position>0),
    titles jsonb NOT NULL CHECK (
        jsonb_typeof(titles)='object' AND titles ?& ARRAY['uk','en']
        AND titles - 'uk' - 'en' = '{}'::jsonb
        AND jsonb_typeof(titles->'uk')='string' AND jsonb_typeof(titles->'en')='string'
        AND length(titles->>'uk') BETWEEN 1 AND 240 AND (titles->>'uk') ~ '[^[:space:]]'
        AND length(titles->>'en') BETWEEN 1 AND 240 AND (titles->>'en') ~ '[^[:space:]]'
    ),
    planned_minutes smallint NOT NULL CHECK (planned_minutes>0),
    standalone_allowed boolean NOT NULL,
    planning_metadata jsonb NOT NULL DEFAULT '{"completeness":"unknown"}'::jsonb
        CHECK (planning_metadata='{"completeness":"unknown"}'::jsonb),
    CONSTRAINT uq_workout_anchor UNIQUE (id,program_version_id),
    CONSTRAINT uq_week_position UNIQUE (program_version_id,week_number,position)
        DEFERRABLE INITIALLY IMMEDIATE
)
""")
    op.execute("ALTER TABLE studio.program_workouts ENABLE ROW LEVEL SECURITY")
    op.execute("""
REVOKE ALL ON studio.program_workouts FROM PUBLIC, anon, authenticated,
    studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("""
GRANT SELECT, INSERT (program_version_id,week_number,position,titles,planned_minutes,standalone_allowed),
    UPDATE(position) ON studio.program_workouts TO studio_web
""")
    op.execute(
        f"CREATE POLICY read_own ON studio.program_workouts FOR SELECT TO studio_web USING ({VISIBLE})"
    )
    op.execute(
        f"CREATE POLICY create_own ON studio.program_workouts FOR INSERT TO studio_web WITH CHECK ({DRAFT})"
    )
    op.execute(
        f"CREATE POLICY edit_own ON studio.program_workouts FOR UPDATE TO studio_web USING ({DRAFT}) WITH CHECK ({DRAFT})"
    )
    # SECURITY INVOKER also applies the version UPDATE policy (including current
    # subscription) when locking the parent. Never permit a re-parenting update.
    op.execute("""
CREATE FUNCTION studio_private.guard_program_child() RETURNS trigger
LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog, pg_temp AS $body$
DECLARE
    root_id uuid;
BEGIN
    IF TG_OP='UPDATE' AND NEW.program_version_id IS DISTINCT FROM OLD.program_version_id THEN
        RAISE EXCEPTION 'Cannot move between versions' USING ERRCODE='42501';
    END IF;
    IF TG_OP='DELETE' THEN
        root_id := OLD.program_version_id;
    ELSE
        root_id := NEW.program_version_id;
    END IF;
    PERFORM 1 FROM studio.program_versions AS v
        WHERE v.id=root_id AND v.publication_state='draft' FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Unavailable draft' USING ERRCODE='42501';
    END IF;
    IF TG_OP='DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END
$body$
""")
    op.execute("""
REVOKE ALL ON FUNCTION studio_private.guard_program_child() FROM PUBLIC, anon,
    authenticated, studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("""
CREATE TRIGGER guard_program_workouts BEFORE INSERT OR UPDATE OR DELETE
ON studio.program_workouts FOR EACH ROW EXECUTE FUNCTION studio_private.guard_program_child()
""")


def downgrade() -> None:
    raise RuntimeError("Preserve workouts and use forward repair")
