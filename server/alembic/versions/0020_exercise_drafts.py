"""Private bilingual drafts. Publishing has a separate immutable representation."""

from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None

COACH = """EXISTS (SELECT 1 FROM studio.users AS u
 WHERE u.id = NULLIF(pg_catalog.current_setting('studio.user_id', true),'')::uuid
   AND u.is_active AND u.role='coach')"""
OWN = f"""created_by_user_id = NULLIF(pg_catalog.current_setting('studio.user_id',true),'')::uuid
 AND archived_at IS NULL AND {COACH}"""
CHILD = "EXISTS (SELECT 1 FROM studio.exercises AS e WHERE e.id=exercise_id)"


def upgrade() -> None:
    op.execute("""
CREATE TABLE studio.categories (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    code text NOT NULL UNIQUE CHECK (code COLLATE "C" ~ '^[a-z][a-z0-9_-]{0,63}$'),
    names jsonb NOT NULL CHECK (
        jsonb_typeof(names)='object' AND names ?& ARRAY['uk','en']
        AND names - 'uk' - 'en' = '{}'::jsonb
        AND jsonb_typeof(names->'uk')='string' AND jsonb_typeof(names->'en')='string'
        AND length(btrim(names->>'uk')) BETWEEN 1 AND 120
        AND length(btrim(names->>'en')) BETWEEN 1 AND 120
    ),
    sort_order integer NOT NULL,
    archived_at timestamptz
)
""")
    op.execute("""
CREATE TABLE studio.exercises (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    created_by_user_id uuid NOT NULL REFERENCES studio.users(id),
    draft_tracking_kind text NOT NULL CHECK (draft_tracking_kind IN ('reps','duration','reps_load')),
    draft_demo_url text,
    archived_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    row_version integer NOT NULL DEFAULT 1 CHECK (row_version > 0)
)
""")
    op.execute("CREATE INDEX ix_exercises_creator ON studio.exercises(created_by_user_id)")
    op.execute("""
CREATE TABLE studio.exercise_translations (
    exercise_id uuid NOT NULL REFERENCES studio.exercises(id),
    locale text NOT NULL CHECK (locale IN ('uk','en')),
    title text NOT NULL CHECK (length(title) <= 240 AND title ~ '[^[:space:]]'),
    instructions text NOT NULL CHECK (length(instructions) <= 8000 AND instructions ~ '[^[:space:]]'),
    coaching_cues text CHECK (length(coaching_cues) <= 2000),
    PRIMARY KEY (exercise_id, locale)
)
""")
    op.execute("""
CREATE TABLE studio.exercise_categories (
    exercise_id uuid NOT NULL REFERENCES studio.exercises(id),
    category_id uuid NOT NULL REFERENCES studio.categories(id),
    PRIMARY KEY (exercise_id, category_id)
)
""")
    op.execute(
        "CREATE INDEX ix_exercise_categories_category ON studio.exercise_categories(category_id)"
    )
    for table in ("categories", "exercises", "exercise_translations", "exercise_categories"):
        op.execute(f"ALTER TABLE studio.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"REVOKE ALL ON studio.{table} FROM PUBLIC, anon, authenticated, studio_auth_runtime, studio_web, studio_worker"
        )
        op.execute(f"GRANT SELECT ON studio.{table} TO studio_web")
    op.execute(
        f"CREATE POLICY active_categories ON studio.categories FOR SELECT TO studio_web USING (archived_at IS NULL AND {COACH})"
    )
    op.execute(
        f"CREATE POLICY own_exercises ON studio.exercises TO studio_web USING ({OWN}) WITH CHECK ({OWN})"
    )
    op.execute(
        "GRANT INSERT (created_by_user_id,draft_tracking_kind), UPDATE (draft_tracking_kind,row_version,updated_at) ON studio.exercises TO studio_web"
    )
    op.execute(
        f"CREATE POLICY own_translations ON studio.exercise_translations TO studio_web USING ({CHILD}) WITH CHECK ({CHILD})"
    )
    op.execute(
        "GRANT INSERT, UPDATE (title,instructions,coaching_cues) ON studio.exercise_translations TO studio_web"
    )
    op.execute(f"""CREATE POLICY own_category_links ON studio.exercise_categories TO studio_web
USING ({CHILD}) WITH CHECK ({CHILD} AND EXISTS (SELECT 1 FROM studio.categories AS c WHERE c.id=category_id))""")
    op.execute("GRANT INSERT, DELETE ON studio.exercise_categories TO studio_web")


def downgrade() -> None:
    raise RuntimeError("Preserve drafts and translations, use forward repair")
