"""Restrict subscriber access to published material, with no draft/table grants."""

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Owner view bypasses draft RLS. Recheck active identity and membership
    # here as well as in the application policy. Omit actor and internal fields.
    op.execute("""
CREATE VIEW studio.published_catalog WITH (security_barrier = true) AS
SELECT v.exercise_id, v.id AS version_id, v.version_number, v.tracking_kind,
       v.translations_snapshot, v.category_codes
FROM studio.exercise_versions AS v
JOIN studio.exercises AS e ON e.id=v.exercise_id
WHERE e.archived_at IS NULL AND EXISTS (
    SELECT 1 FROM studio.users AS u
    LEFT JOIN studio.subscriptions AS s ON s.user_id=u.id
    WHERE u.id=NULLIF(pg_catalog.current_setting('studio.user_id', true),'')::uuid
      AND u.is_active AND (
          u.role='coach' OR (
              s.plan_code IN ('essential','plus','pro','pro-plus')
              AND (s.status='active' OR (s.status='trialing' AND s.plan_code IN ('essential','plus')))
              AND s.current_period_start <= transaction_timestamp()
              AND transaction_timestamp() < s.current_period_end
          )
      )
)
""")
    op.execute("""
REVOKE ALL ON studio.published_catalog FROM PUBLIC, anon, authenticated,
    studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("GRANT SELECT ON studio.published_catalog TO studio_web")


def downgrade() -> None:
    raise RuntimeError("Preserve restricted catalog access and use forward repair")
