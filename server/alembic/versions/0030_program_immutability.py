"""One transition per authored version, no web UPDATE grant on publication columns."""

from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX ix_program_exercises_version ON studio.program_exercises(program_version_id)"
    )
    op.execute("""
CREATE FUNCTION studio_private.guard_published_program() RETURNS trigger
LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog, pg_temp AS $guard$
BEGIN
    IF OLD.publication_state='published' THEN
        RAISE EXCEPTION 'Immutable program version' USING ERRCODE='42501';
    END IF;
    IF TG_OP='DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END
$guard$
""")
    op.execute("""
REVOKE ALL ON FUNCTION studio_private.guard_published_program() FROM PUBLIC, anon,
    authenticated, studio_auth_runtime, studio_web, studio_worker
""")
    op.execute("""
CREATE TRIGGER guard_published_program BEFORE UPDATE OR DELETE ON studio.program_versions
FOR EACH ROW EXECUTE FUNCTION studio_private.guard_published_program()
""")
    # Child triggers (0026–0029) require an exclusive lock on this same draft.
    # This function is deliberately narrow. Accept neither a publisher nor any
    # snapshot fields as input, and check the whole owner chain inside the DB.
    op.execute("""
CREATE FUNCTION studio.publish_program_version(target uuid, expected integer) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $publish$
DECLARE
    actor uuid := NULLIF(current_setting('studio.user_id', true),'')::uuid;
    author_role text;
    program_title text;
BEGIN
    PERFORM 1 FROM studio.program_versions v JOIN studio.programs p ON p.id=v.program_id
        WHERE v.id=target AND v.publication_state='draft' AND v.row_version=expected
        AND p.owner_user_id=actor AND p.archived_at IS NULL FOR UPDATE OF v;
    IF NOT FOUND THEN RETURN 'stale'; END IF;

    SELECT u.role,p.title INTO author_role,program_title
    FROM studio.program_versions v JOIN studio.programs p ON p.id=v.program_id
    JOIN studio.users u ON u.id=p.owner_user_id
    WHERE v.id=target AND u.id=actor AND u.is_active AND p.archived_at IS NULL
      AND (u.role='coach' OR (u.role='member' AND p.visibility='private' AND p.kind='regular'))
    FOR SHARE OF u,p;
    IF NOT FOUND THEN RETURN 'stale'; END IF;
    IF author_role='member' THEN
        PERFORM 1 FROM studio.subscriptions s WHERE s.user_id=actor
          AND s.plan_code IN ('essential','plus','pro','pro-plus')
          AND (s.status='active' OR (s.status='trialing' AND s.plan_code IN ('essential','plus')))
          AND s.current_period_start <= transaction_timestamp()
          AND transaction_timestamp() < s.current_period_end FOR SHARE;
        IF NOT FOUND THEN RETURN 'stale'; END IF;
    END IF;

    -- Serialize archival with publication, in stable order for shared sources.
    PERFORM 1 FROM studio.exercises e WHERE e.id IN (
        SELECT x.exercise_id FROM studio.program_exercises x WHERE x.program_version_id=target
    ) ORDER BY e.id FOR SHARE;
    IF NOT EXISTS (SELECT FROM studio.program_workouts w WHERE w.program_version_id=target)
       OR EXISTS (
        SELECT FROM studio.program_workouts w
        LEFT JOIN studio.workout_blocks b ON b.program_workout_id=w.id
        LEFT JOIN studio.program_exercises x ON x.workout_block_id=b.id
        LEFT JOIN studio.published_catalog c ON c.version_id=x.exercise_version_id
                                            AND c.exercise_id=x.exercise_id
        WHERE w.program_version_id=target AND (
            c.version_id IS NULL
            OR EXISTS (SELECT FROM jsonb_array_elements(c.translations_snapshot) AS tr
                       WHERE coalesce(tr->>'instructions','') !~ '[^[:space:]]')
            OR NOT EXISTS (SELECT FROM studio.program_set_targets t
                           WHERE t.program_exercise_id=x.id)
        )
    ) THEN RETURN 'invalid'; END IF;

    UPDATE studio.program_versions SET publication_state='published', published_at=now(),
        published_by_user_id=actor, row_version=row_version+1,
        translations_snapshot=jsonb_build_object('title',program_title)
    WHERE id=target;
    RETURN 'published';
END
$publish$
""")
    op.execute("""
REVOKE ALL ON FUNCTION studio.publish_program_version(uuid,integer) FROM PUBLIC, anon,
    authenticated, studio_auth_runtime, studio_web, studio_worker
""")
    op.execute(
        "GRANT EXECUTE ON FUNCTION studio.publish_program_version(uuid,integer) TO studio_web"
    )


def downgrade() -> None:
    raise RuntimeError("Preserve published programs and use forward repair")
