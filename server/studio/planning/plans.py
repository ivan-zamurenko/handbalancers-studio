"""One current plan per member. No client-supplied plan, role or mode."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from studio.billing.lifecycle import Mode, current_access
from studio.planning.models import TrainingPlan
from studio.shared.authorization import AccessDenied, SubscriptionRequired
from studio.shared.context import Actor


@dataclass(frozen=True, slots=True)
class CurrentPlan:
    id: UUID
    user_id: UUID
    management_mode: Mode
    status: str
    row_version: int
    context_revision: int


def ensure_current(
    session: Session, actor: Actor, *, ready: frozenset[str] = frozenset()
) -> CurrentPlan:
    """Hold the selected root through the caller's command, including an initial insert."""
    access = current_access(session, actor, ready=ready)
    if "training_write" not in access.rights.capabilities:
        raise SubscriptionRequired
    if access.mode is None:
        raise AccessDenied
    plan_id = session.scalar(
        text("SELECT studio.ensure_current_plan(:revision)"),
        {"revision": access.subscription_revision},
    )
    if plan_id is None:
        raise SubscriptionRequired
    row = session.execute(
        select(
            TrainingPlan.id,
            TrainingPlan.user_id,
            TrainingPlan.management_mode,
            TrainingPlan.status,
            TrainingPlan.row_version,
            TrainingPlan.context_revision,
        ).where(TrainingPlan.id == plan_id, TrainingPlan.user_id == actor.user_id)
    ).one()
    if row.management_mode != access.mode:
        raise AccessDenied
    return CurrentPlan(
        row.id, row.user_id, access.mode, row.status, row.row_version, row.context_revision
    )
