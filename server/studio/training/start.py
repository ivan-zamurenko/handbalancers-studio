"""Begin one scheduled workout. Return only the member's saved prescriptions."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from studio.accounts.service import WebTransaction
from studio.billing.lifecycle import current_access
from studio.shared.authorization import AccessDenied, ResourceHidden, SubscriptionRequired
from studio.shared.context import Actor
from studio.shared.idempotency import Receipt, execute_once


class ActiveSession(Exception):
    """The member must finish the other workout first."""


class StartConflict(Exception):
    """The calendar entry or source is no longer available as requested."""


_RESULT = text("""
SELECT h.id AS session_id, h.row_version AS revision, h.data_revision,
       h.workout_snapshot || jsonb_build_object(
           'program_version_id',h.program_version_id,
           'scheduled_workout_id',h.scheduled_workout_id,
           'user_program_id',h.user_program_id,
           'exercises',(
              SELECT jsonb_agg(x.prescription_snapshot || jsonb_build_object(
                  'session_exercise_id',x.id,'position',x.position,
                  'program_exercise_id',x.program_exercise_id,
                  'exercise_version_id',x.exercise_version_id,
                  'tracking_kind',x.tracking_kind,'schema_version',x.snapshot_schema_version
              ) ORDER BY x.position)
              FROM studio.session_exercises x WHERE x.training_session_id=h.id AND x.user_id=h.user_id
           )
       ) AS snapshot
FROM studio.training_sessions h
WHERE h.id=:session_id AND h.user_id=:member AND h.scheduled_workout_id=:slot
""")


def begin(
    session: Session, actor: Actor, slot: UUID, revision: int, key: str, *, enabled: bool
) -> dict:
    if not enabled:
        raise AccessDenied

    def authorize(db: Session) -> None:
        if not db.scalar(
            text("""
                SELECT s.id FROM studio.scheduled_workouts s
                JOIN studio.users u ON u.id=s.user_id AND u.is_active AND u.role='member'
                WHERE s.id=:slot AND s.user_id=:member
            """),
            {"slot": slot, "member": actor.user_id},
        ):
            raise ResourceHidden
        rights = current_access(db, actor, ready=frozenset({"training_write"})).rights
        if "training_write" not in rights.capabilities:
            raise SubscriptionRequired

    def effect(db: Session) -> Receipt:
        result = db.scalar(
            text("SELECT studio.start_guided(:slot,:revision)"),
            {"slot": slot, "revision": revision},
        )
        if not result:
            raise ResourceHidden
        if result.get("error") == "unpaid":
            raise SubscriptionRequired
        if result.get("error") == "active_session_exists":
            raise ActiveSession
        if "id" not in result:
            raise StartConflict
        return Receipt(UUID(result["id"]), 201)

    receipt = execute_once(
        session,
        actor,
        operation="training.start",
        key=key,
        payload={"scheduled_workout_id": str(slot), "expected_revision": revision},
        authorize=authorize,
        effect=effect,
        expires_at=datetime.now(UTC) + timedelta(days=7),
    )
    row = (
        session.execute(
            _RESULT, {"member": actor.user_id, "slot": slot, "session_id": receipt.resource_id}
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise ResourceHidden
    return dict(row)


def start(
    transaction: WebTransaction, actor: Actor, slot: UUID, revision: int, key: str, *, enabled: bool
) -> dict:
    with transaction(actor) as session:
        return begin(session, actor, slot, revision, key, enabled=enabled)
