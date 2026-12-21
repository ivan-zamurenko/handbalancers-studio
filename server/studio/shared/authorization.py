"""Command guards. Caller supplies a trusted actor and its current RLS transaction."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from studio.accounts.models import User
from studio.billing.entitlements import evaluate_entitlements, load_subscription
from studio.shared.context import Actor


class AccessDenied(Exception):
    pass


class ResourceHidden(AccessDenied):
    pass


class SubscriptionRequired(AccessDenied):
    pass


def require_coach(session: Session, actor: Actor) -> None:
    role = session.scalar(select(User.role).where(User.id == actor.user_id, User.is_active))
    if role != "coach":
        raise AccessDenied


def require_owner(actor: Actor, owner_id: UUID) -> None:
    """Pass the persisted owner of the resource, never an owner from the request."""
    if actor.user_id != owner_id:
        raise ResourceHidden


def require_paid_owner(
    session: Session,
    actor: Actor,
    owner_id: UUID,
    capability: str,
    *,
    ready: frozenset[str] = frozenset(),
) -> None:
    require_owner(actor, owner_id)
    rights = evaluate_entitlements(
        actor=actor,
        subscription=load_subscription(session, actor),
        now=datetime.now(UTC),
        ready=ready,
    )
    if capability not in rights.capabilities:
        raise SubscriptionRequired
