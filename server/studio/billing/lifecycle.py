"""Management follows the effective subscription, including its paid-through end."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from studio.accounts.models import User
from studio.billing.entitlements import (
    Entitlements,
    SubscriptionProjection,
    evaluate_entitlements,
    load_timed_subscription,
)
from studio.shared.authorization import ResourceHidden
from studio.shared.context import Actor

Mode = Literal["self", "ai", "coach"]


@dataclass(frozen=True, slots=True)
class PlanAccess:
    rights: Entitlements
    mode: Mode | None
    subscription_revision: int | None


def evaluate_access(
    actor: Actor,
    subscription: SubscriptionProjection | None,
    *,
    now: datetime,
    ready: frozenset[str],
) -> PlanAccess:
    rights = evaluate_entitlements(actor=actor, subscription=subscription, now=now, ready=ready)
    if subscription is None or subscription.user_id != actor.user_id:
        return PlanAccess(rights, None, None)
    # A missing workflow must not silently transfer control to a different party.
    mode: Mode | None = None
    if "training_write" in rights.capabilities:
        if subscription.plan_code == "essential":
            mode = "self"
        elif subscription.plan_code == "plus" and "ai_guidance" in rights.capabilities:
            mode = "ai"
        elif (
            subscription.plan_code in {"pro", "pro-plus"}
            and "weekly_human_review" in rights.capabilities
        ):
            mode = "coach"
    return PlanAccess(rights, mode, subscription.row_version)


def current_access(
    session: Session, actor: Actor, *, ready: frozenset[str] = frozenset()
) -> PlanAccess:
    """Read the current user's own projection inside the web command transaction."""
    if not session.scalar(select(User.id).where(User.id == actor.user_id, User.is_active)):
        raise ResourceHidden
    return read_management(session, actor, ready=ready)


def read_management(session: Session, subject: Actor, *, ready: frozenset[str]) -> PlanAccess:
    """Requires an authorized subject. For a coach, first check the roster."""
    timed = load_timed_subscription(session, subject)
    if timed is None:
        return PlanAccess(Entitlements(), None, None)
    subscription, now = timed
    return evaluate_access(subject, subscription, now=now, ready=ready)
