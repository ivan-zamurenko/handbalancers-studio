"""Explicit operator grants. Keep the existing own-only profile policies."""

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
CREATE TABLE studio.coach_member_access (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    coach_user_id uuid NOT NULL REFERENCES studio.users(id),
    user_id uuid NOT NULL REFERENCES studio.users(id),
    status text NOT NULL DEFAULT 'active',
    source text NOT NULL,
    granted_at timestamptz NOT NULL DEFAULT now(),
    revoked_at timestamptz,
    CONSTRAINT ck_access_distinct CHECK (coach_user_id <> user_id),
    CONSTRAINT ck_access_source CHECK (source = 'operator'),
    CONSTRAINT ck_access_period CHECK (
        isfinite(granted_at) AND (
            (status = 'active' AND revoked_at IS NULL) OR
            (status = 'revoked' AND revoked_at IS NOT NULL AND
                isfinite(revoked_at))
        )
    )
)
""")
    op.execute("""
CREATE UNIQUE INDEX uq_current_coach_member
ON studio.coach_member_access (coach_user_id, user_id) WHERE status = 'active'
""")
    op.execute("ALTER TABLE studio.coach_member_access ENABLE ROW LEVEL SECURITY")
    op.execute("""
REVOKE ALL ON studio.coach_member_access FROM PUBLIC, anon, authenticated,
    studio_auth_runtime, studio_web, studio_worker
""")
    # The migration owner owns the view and tables. All access predicates must
    # be explicit here because this projection intentionally crosses own-row RLS.
    op.execute("""
CREATE VIEW studio.coach_roster WITH (security_barrier = true) AS
SELECT m.id, m.first_name, m.last_name
FROM studio.coach_member_access AS a
JOIN studio.users AS c ON c.id = a.coach_user_id
JOIN studio.users AS m ON m.id = a.user_id
WHERE c.id = NULLIF(pg_catalog.current_setting('studio.user_id', true), '')::uuid
  AND c.role = 'coach' AND c.is_active
  AND m.role = 'member' AND m.is_active
  AND a.status = 'active' AND a.revoked_at IS NULL
  AND a.granted_at <= pg_catalog.statement_timestamp()
""")
    op.execute("""
REVOKE ALL ON studio.coach_roster FROM PUBLIC, anon, authenticated,
    studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("GRANT SELECT ON studio.coach_roster TO studio_web")


def downgrade() -> None:
    raise RuntimeError("Preserve access history with a forward repair")
