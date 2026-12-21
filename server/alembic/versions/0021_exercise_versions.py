"""Append-only exercise history with a durable one-publication-per-draft guard."""

from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None

OWNER = """
published_by_user_id = NULLIF(pg_catalog.current_setting('studio.user_id', true),'')::uuid
AND EXISTS (SELECT 1 FROM studio.exercises AS e
            WHERE e.id=exercise_id AND e.created_by_user_id=published_by_user_id
"""


def upgrade() -> None:
    op.execute("""
CREATE TABLE studio.exercise_versions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    exercise_id uuid NOT NULL REFERENCES studio.exercises(id),
    source_revision integer NOT NULL CHECK (source_revision > 0),
    version_number integer NOT NULL CHECK (version_number > 0),
    tracking_kind text NOT NULL CHECK (tracking_kind IN ('reps','duration','reps_load')),
    translations_snapshot jsonb NOT NULL CHECK (
        jsonb_typeof(translations_snapshot)='array'
        AND jsonb_array_length(translations_snapshot)=2
        AND translations_snapshot @> '[{"locale":"uk"},{"locale":"en"}]'::jsonb
    ),
    category_codes text[] NOT NULL,
    demo_url text,
    metadata_schema_version integer NOT NULL CHECK (metadata_schema_version>0),
    planning_metadata jsonb NOT NULL CHECK (jsonb_typeof(planning_metadata)='object'),
    published_by_user_id uuid NOT NULL REFERENCES studio.users(id),
    published_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_exercise_number UNIQUE (exercise_id,version_number),
    CONSTRAINT uq_exercise_source UNIQUE (exercise_id,source_revision),
    CONSTRAINT uq_exercise_anchor UNIQUE (id,exercise_id)
)
""")
    op.execute("ALTER TABLE studio.exercise_versions ENABLE ROW LEVEL SECURITY")
    op.execute("""
REVOKE ALL ON studio.exercise_versions FROM PUBLIC, anon, authenticated,
    studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("""
GRANT SELECT, INSERT (exercise_id, source_revision, version_number, tracking_kind,
    translations_snapshot, category_codes, metadata_schema_version, planning_metadata,
    published_by_user_id) ON studio.exercise_versions TO studio_web
""")
    op.execute(f"""CREATE POLICY published_by_coach ON studio.exercise_versions
FOR SELECT TO studio_web USING ({OWNER}))""")
    op.execute(f"""CREATE POLICY publish_current ON studio.exercise_versions
FOR INSERT TO studio_web WITH CHECK ({OWNER}
    AND e.row_version=source_revision AND e.draft_tracking_kind=tracking_kind))""")
    op.execute("""
CREATE FUNCTION studio_private.check_exercise_snapshot() RETURNS trigger
LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog, pg_temp AS $body$
DECLARE
    expected_text jsonb;
    expected_categories text[];
    next_number integer;
BEGIN
    -- Lock in the same order as the service. This function sees the caller's
    -- RLS policies and never grants access to other coaches' drafts.
    PERFORM 1 FROM studio.exercises AS e
        WHERE e.id=NEW.exercise_id AND e.created_by_user_id=NEW.published_by_user_id
          AND e.row_version=NEW.source_revision AND e.draft_tracking_kind=NEW.tracking_kind
        FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Invalid exercise source' USING ERRCODE='23514';
    END IF;
    SELECT jsonb_agg((to_jsonb(t) - 'exercise_id') ORDER BY t.locale DESC)
        INTO expected_text FROM studio.exercise_translations AS t
        WHERE t.exercise_id=NEW.exercise_id;
    SELECT ARRAY(SELECT c.code FROM studio.categories AS c
        JOIN studio.exercise_categories AS link ON link.category_id=c.id
        WHERE link.exercise_id=NEW.exercise_id ORDER BY c.code)
        INTO expected_categories;
    SELECT coalesce(max(v.version_number),0)+1 INTO next_number
        FROM studio.exercise_versions AS v WHERE v.exercise_id=NEW.exercise_id;
    IF NEW.translations_snapshot IS DISTINCT FROM expected_text
       OR NEW.category_codes IS DISTINCT FROM expected_categories
       OR NEW.version_number IS DISTINCT FROM next_number
       OR NEW.metadata_schema_version <> 1
       OR NEW.planning_metadata <> '{"completeness":"unknown"}'::jsonb
       OR NEW.demo_url IS NOT NULL THEN
        RAISE EXCEPTION 'Exercise snapshot mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END
$body$
""")
    op.execute("""
REVOKE ALL ON FUNCTION studio_private.check_exercise_snapshot() FROM PUBLIC, anon,
    authenticated, studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("""
CREATE TRIGGER check_exercise_snapshot BEFORE INSERT ON studio.exercise_versions
FOR EACH ROW EXECUTE FUNCTION studio_private.check_exercise_snapshot()
""")
    op.execute("""
CREATE FUNCTION studio_private.prevent_exercise_rewrite() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $body$
BEGIN
    RAISE EXCEPTION 'Immutable exercise version' USING ERRCODE='23514';
END
$body$
""")
    op.execute("""
REVOKE ALL ON FUNCTION studio_private.prevent_exercise_rewrite() FROM PUBLIC, anon,
    authenticated, studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("""
CREATE TRIGGER immutable_exercise_version BEFORE UPDATE OR DELETE ON studio.exercise_versions
FOR EACH ROW EXECUTE FUNCTION studio_private.prevent_exercise_rewrite()
""")


def downgrade() -> None:
    raise RuntimeError("Preserve published exercise versions, use forward repair")
