"""One author per program and one editable version per program."""

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

ACTOR = "NULLIF(pg_catalog.current_setting('studio.user_id', true),'')::uuid"
OWNER = f"""owner_user_id={ACTOR} AND archived_at IS NULL AND EXISTS (
 SELECT 1 FROM studio.users u WHERE u.id=owner_user_id AND u.is_active
 AND (u.role='coach' OR (u.role='member' AND visibility='private' AND kind='regular'))
)"""
BUILDER = f"""EXISTS (
 SELECT 1 FROM studio.users u WHERE u.id={ACTOR} AND u.is_active
 AND (u.role='coach' OR EXISTS (
   SELECT 1 FROM studio.subscriptions s WHERE s.user_id=u.id
   AND s.plan_code IN ('essential','plus','pro','pro-plus')
   AND (s.status='active' OR (s.status='trialing' AND s.plan_code IN ('essential','plus')))
   AND s.current_period_start <= transaction_timestamp()
   AND transaction_timestamp() < s.current_period_end
 )))"""
PARENT = "EXISTS (SELECT 1 FROM studio.programs p WHERE p.id=program_id)"
DRAFT = f"{PARENT} AND publication_state='draft' AND {BUILDER}"


def upgrade() -> None:
    op.execute("""
CREATE TABLE studio.programs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id uuid NOT NULL REFERENCES studio.users(id),
    title text NOT NULL CHECK (length(title) <= 240 AND title ~ '[^[:space:]]'),
    visibility text NOT NULL CHECK (visibility IN ('private','catalog')),
    kind text NOT NULL CHECK (kind IN ('regular','assessment')),
    archived_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
)
""")
    op.execute("CREATE INDEX ix_programs_owner ON studio.programs(owner_user_id)")
    op.execute("""
CREATE TABLE studio.program_versions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    program_id uuid NOT NULL REFERENCES studio.programs(id),
    version_number integer NOT NULL CHECK (version_number>0),
    publication_state text NOT NULL DEFAULT 'draft' CHECK (publication_state IN ('draft','published')),
    translations_snapshot jsonb NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(translations_snapshot)='object'),
    schema_version integer NOT NULL DEFAULT 1 CHECK (schema_version>0),
    row_version integer NOT NULL DEFAULT 1 CHECK (row_version>0),
    created_by_user_id uuid NOT NULL REFERENCES studio.users(id),
    created_actor_type text NOT NULL CHECK (created_actor_type IN ('member','coach')),
    published_at timestamptz,
    published_by_user_id uuid REFERENCES studio.users(id),
    source_program_version_id uuid REFERENCES studio.program_versions(id),
    CHECK ((publication_state='draft' AND published_at IS NULL AND published_by_user_id IS NULL)
        OR (publication_state='published' AND published_at IS NOT NULL AND published_by_user_id IS NOT NULL)),
    CONSTRAINT uq_program_number UNIQUE(program_id,version_number)
)
""")
    op.execute(
        "CREATE UNIQUE INDEX uq_program_draft ON studio.program_versions(program_id) WHERE publication_state='draft'"
    )
    for table in ("programs", "program_versions"):
        op.execute(f"ALTER TABLE studio.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"REVOKE ALL ON studio.{table} FROM PUBLIC, anon, authenticated, studio_auth_runtime, studio_web, studio_worker"
        )
        op.execute(f"GRANT SELECT ON studio.{table} TO studio_web")
    op.execute(
        "GRANT INSERT (owner_user_id, title, visibility, kind), UPDATE (title, updated_at) ON studio.programs TO studio_web"
    )
    op.execute(
        "GRANT INSERT (program_id,version_number,created_by_user_id,created_actor_type), UPDATE (row_version) ON studio.program_versions TO studio_web"
    )
    op.execute(
        f"CREATE POLICY read_own ON studio.programs FOR SELECT TO studio_web USING ({OWNER})"
    )
    op.execute(
        f"CREATE POLICY create_own ON studio.programs FOR INSERT TO studio_web WITH CHECK ({OWNER} AND {BUILDER})"
    )
    op.execute(
        f"CREATE POLICY edit_own ON studio.programs FOR UPDATE TO studio_web USING ({OWNER} AND {BUILDER}) WITH CHECK ({OWNER} AND {BUILDER})"
    )
    op.execute(
        f"CREATE POLICY read_version ON studio.program_versions FOR SELECT TO studio_web USING ({PARENT})"
    )
    op.execute(f"""
CREATE POLICY create_version ON studio.program_versions FOR INSERT TO studio_web WITH CHECK (
    {DRAFT} AND created_by_user_id={ACTOR} AND version_number=1
    AND created_actor_type=(SELECT u.role FROM studio.users u WHERE u.id={ACTOR} AND u.is_active)
)
""")
    op.execute(
        f"CREATE POLICY edit_version ON studio.program_versions FOR UPDATE TO studio_web USING ({DRAFT}) WITH CHECK ({DRAFT})"
    )


def downgrade() -> None:
    raise RuntimeError("Preserve authored programs and use forward repair")
