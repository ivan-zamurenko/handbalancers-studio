"""Read-only, entitlement-filtered program rows without private author information."""

from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
CREATE VIEW studio.available_program_versions WITH (security_barrier=true) AS
SELECT p.id, v.id AS version_id, v.version_number, v.row_version AS revision, v.publication_state,
       p.kind, p.visibility,
       CASE WHEN v.publication_state='published' THEN v.translations_snapshot->>'title'
            ELSE p.title END AS title,
       (p.owner_user_id=u.id AND (u.role='coach' OR (p.visibility='private' AND p.kind='regular'))) AS mine,
       (SELECT count(*) FROM studio.program_workouts w WHERE w.program_version_id=v.id) AS workout_count,
       (SELECT count(DISTINCT week_number) FROM studio.program_workouts w
        WHERE w.program_version_id=v.id) AS week_count
FROM studio.programs p JOIN studio.program_versions v ON p.id=v.program_id
JOIN studio.users u ON u.id=NULLIF(current_setting('studio.user_id',true),'')::uuid
WHERE p.archived_at IS NULL AND u.is_active
  AND ((p.visibility='catalog' AND v.publication_state='published') OR
       (p.owner_user_id=u.id AND (u.role='coach' OR (p.visibility='private' AND p.kind='regular'))))
  AND (u.role='coach' OR (u.role='member' AND EXISTS (
      SELECT FROM studio.subscriptions s WHERE s.user_id=u.id
        AND s.plan_code IN ('essential','plus','pro','pro-plus')
        AND (s.status='active' OR (s.status='trialing' AND s.plan_code IN ('essential','plus')))
        AND s.current_period_start<=transaction_timestamp()
        AND transaction_timestamp()<s.current_period_end
  )))
""")
    # Keep empty drafts and incomplete blocks visible to their author. Only the
    # published_catalog projection can supply an approved, non-revoked video.
    op.execute("""
CREATE VIEW studio.available_program_rows WITH (security_barrier=true) AS
SELECT v.version_id, w.id AS workout_id, w.week_number, w.position AS workout_position,
       w.titles,w.planned_minutes,w.standalone_allowed,
       b.id AS block_id,b.position AS block_position,b.title AS block_title,b.block_kind,
       x.id AS prescription_id,x.position AS exercise_position,x.side_mode,x.notes_snapshot,
       x.exercise_id,x.exercise_version_id,ev.tracking_kind,ev.translations_snapshot,c.approved_demo,
       COALESCE((
           SELECT jsonb_agg(jsonb_build_object(
               'id', t.id, 'side',t.side,'set_number',t.set_number,'tracking_kind',t.tracking_kind,
               'reps_min',t.reps_min,'reps_max',t.reps_max,'duration_ms_min',t.duration_ms_min,
               'duration_ms_max',t.duration_ms_max,'load_kg',t.load_kg::text,'rest_ms',t.rest_ms
           ) ORDER BY t.set_number,t.side)
           FROM studio.program_set_targets t WHERE t.program_exercise_id=x.id
       ),'[]'::jsonb) AS targets
FROM studio.available_program_versions v
JOIN studio.program_workouts w ON w.program_version_id=v.version_id
LEFT JOIN studio.workout_blocks b ON b.program_workout_id=w.id
LEFT JOIN studio.program_exercises x ON x.workout_block_id=b.id
LEFT JOIN studio.exercise_versions ev ON ev.id=x.exercise_version_id
LEFT JOIN studio.published_catalog c ON c.version_id=x.exercise_version_id
""")
    op.execute("""
REVOKE ALL ON studio.available_program_versions, studio.available_program_rows
FROM PUBLIC, anon, authenticated, studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("""
GRANT SELECT ON studio.available_program_versions, studio.available_program_rows TO studio_web
""")


def downgrade() -> None:
    raise RuntimeError("Preserve access boundaries and use forward repair")
