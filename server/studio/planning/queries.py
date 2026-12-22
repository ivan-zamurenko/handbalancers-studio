"""Student-only reads. Never create an empty plan or change a schedule from GET."""

from datetime import date

from sqlalchemy import text
from sqlalchemy.orm import Session

from studio.accounts.service import WebTransaction
from studio.billing.lifecycle import current_access
from studio.shared.authorization import SubscriptionRequired
from studio.shared.context import Actor

# Keep all returned sources inside the same statement snapshot. Catalogue
# visibility can change after a calendar entry has been created.
_CONTEXT = """
WITH member AS (
    SELECT id, timezone, (statement_timestamp() AT TIME ZONE timezone)::date AS today
    FROM studio.users WHERE id=:owner AND is_active
), current_plan AS (
    SELECT p.id,p.user_id,p.row_version AS revision,p.context_revision,p.status
    FROM studio.training_plans p JOIN member m ON m.id=p.user_id
    WHERE p.status IN ('active','paused')
)
"""
_SLOT = """
SELECT s.id,s.status,s.origin_kind,s.scheduled_for,s.scheduled_at,s.row_version AS revision,
       s.timezone_snapshot AS timezone,
       s.scheduled_for=(statement_timestamp() AT TIME ZONE s.timezone_snapshot)::date AS is_today,
       v.title AS program_title,v.version_number,w.titles,w.planned_minutes,
       w.version_id AS program_version_id,w.workout_id AS program_workout_id
FROM selected_slots s
LEFT JOIN studio.available_program_versions v
    ON v.version_id=s.program_version_id AND v.publication_state='published'
LEFT JOIN LATERAL (
    SELECT version_id,workout_id,titles,planned_minutes FROM studio.available_program_rows
    WHERE version_id=v.version_id AND workout_id=s.program_workout_id LIMIT 1
) w ON true
"""

_OVERVIEW = text(
    _CONTEXT
    + """
, selected_slots AS (
    SELECT s.*,week.timezone_snapshot FROM studio.scheduled_workouts s
    JOIN current_plan p ON p.id=s.training_plan_id AND p.user_id=s.user_id
    JOIN studio.training_weeks week ON week.id=s.training_week_id AND week.user_id=s.user_id
    WHERE p.status='active' AND (s.status='in_progress' OR
        (s.status='planned' AND week.status='open' AND
          (s.scheduled_at>=statement_timestamp() OR
            (s.scheduled_at IS NULL AND s.scheduled_for>=
                (statement_timestamp() AT TIME ZONE week.timezone_snapshot)::date))))
    ORDER BY (s.status='in_progress') DESC,s.scheduled_for,s.scheduled_at NULLS LAST,s.id
    LIMIT 1
), next_slot AS (
"""
    + _SLOT
    + """
), main_program AS (
    SELECT a.id,a.starts_on,a.status,v.title,v.version_number,v.version_id AS program_version_id
    FROM studio.user_programs a JOIN current_plan p ON p.id=a.training_plan_id AND p.user_id=a.user_id
    LEFT JOIN studio.available_program_versions v
        ON v.version_id=a.program_version_id AND v.publication_state='published'
    WHERE a.assignment_role='primary' AND a.status IN ('pending','active','paused')
)
SELECT m.today,m.timezone,
       (SELECT to_jsonb(p)-'user_id' FROM current_plan p) AS plan,
       (SELECT to_jsonb(a) FROM main_program a) AS primary,
       (SELECT to_jsonb(s) FROM next_slot s) AS next
FROM member m
"""
)

_CALENDAR = text(
    _CONTEXT
    + """
, selected_slots AS (
    SELECT s.*,week.timezone_snapshot FROM studio.scheduled_workouts s
    JOIN current_plan p ON p.id=s.training_plan_id AND p.user_id=s.user_id
    JOIN studio.training_weeks week ON week.id=s.training_week_id AND week.user_id=s.user_id
    WHERE s.status<>'cancelled' AND s.scheduled_for BETWEEN :first AND :last
)
"""
    + _SLOT
    + " ORDER BY s.scheduled_for,s.scheduled_at NULLS LAST,s.id"
)


def _require_access(session: Session, actor: Actor) -> None:
    access = current_access(session, actor, ready=frozenset({"published_catalog"}))
    if "published_catalog" not in access.rights.capabilities:
        raise SubscriptionRequired


def overview(transaction: WebTransaction, actor: Actor) -> dict:
    with transaction(actor) as session:
        _require_access(session, actor)
        return dict(session.execute(_OVERVIEW, {"owner": actor.user_id}).mappings().one())


def calendar(transaction: WebTransaction, actor: Actor, first: date, last: date) -> dict:
    if not 0 <= (last - first).days < 42:
        raise ValueError("Choose between one and 42 calendar days")
    with transaction(actor) as session:
        _require_access(session, actor)
        rows = session.execute(
            _CALENDAR, {"owner": actor.user_id, "first": first, "last": last}
        ).mappings()
        return {"items": [dict(row) for row in rows]}
