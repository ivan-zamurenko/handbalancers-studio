"""Coach visibility is checked in the same statement that reads the roster."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from studio.accounts.service import WebTransaction
from studio.shared.authorization import ResourceHidden, require_coach
from studio.shared.context import Actor


def roster(transaction: WebTransaction, actor: Actor, *, after: UUID | None, limit: int) -> dict:
    with transaction(actor) as session:
        require_coach(session, actor)
        rows = (
            session.execute(
                text(
                    "SELECT id, first_name, last_name FROM studio.coach_roster "
                    "WHERE CAST(:after AS uuid) IS NULL OR id > :after ORDER BY id LIMIT :size"
                ),
                {"after": after, "size": limit + 1},
            )
            .mappings()
            .all()
        )
        return {
            "clients": [dict(row) for row in rows[:limit]],
            "next": rows[limit - 1]["id"] if len(rows) > limit else None,
        }


def require_client(session: Session, actor: Actor, member_id: UUID) -> dict:
    """Check inside each command. A previous roster response grants no access."""
    require_coach(session, actor)
    row = (
        session.execute(
            text("SELECT id, first_name, last_name FROM studio.coach_roster WHERE id=:member"),
            {"member": member_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ResourceHidden
    return dict(row)


def client_detail(transaction: WebTransaction, actor: Actor, member_id: UUID) -> dict:
    with transaction(actor) as session:
        return require_client(session, actor, member_id)
