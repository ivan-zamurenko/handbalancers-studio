"""Resolve a trusted instant in the athlete's own training calendar."""

from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from studio.accounts.models import User
from studio.db import Base
from studio.planning.models import TrainingPlan
from studio.planning.plans import ensure_current
from studio.shared.authorization import AccessDenied
from studio.shared.context import Actor


class TrainingWeek(Base):
    __tablename__ = "training_weeks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["training_plan_id", "user_id"],
            [TrainingPlan.id, TrainingPlan.user_id],
            name="fk_week_owner",
        ),
        UniqueConstraint("id", "user_id", name="uq_week_owner"),
        UniqueConstraint("id", "user_id", "training_plan_id", name="uq_week_plan"),
        UniqueConstraint("user_id", "starts_on", name="uq_week_sunday"),
        Index("ix_week_plan", "training_plan_id", "user_id"),
    )
    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id))
    training_plan_id: Mapped[UUID] = mapped_column(Uuid)
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    timezone_snapshot: Mapped[str] = mapped_column(Text)
    target_minutes: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(Text, server_default=text("'open'"))
    plan_snapshot: Mapped[dict] = mapped_column(JSONB)


@dataclass(frozen=True, slots=True)
class Week:
    id: UUID
    user_id: UUID
    training_plan_id: UUID
    starts_on: date
    ends_on: date
    starts_at: datetime
    ends_at: datetime
    timezone_snapshot: str
    target_minutes: int
    plan_snapshot: dict
    status: str


class ScheduleRequired(Exception):
    pass


class WeekConflict(Exception):
    """The new local week overlaps a date or instant already assigned to another period."""


def ensure_week(
    session: Session, actor: Actor, instant: datetime, *, ready: frozenset[str] = frozenset()
) -> Week:
    if instant.utcoffset() is None:
        raise ValueError("A timezone-aware instant is required")
    plan = ensure_current(session, actor, ready=ready)
    if plan.status != "active":
        raise AccessDenied
    try:
        week_id = session.scalar(
            text("SELECT studio.ensure_training_week(:plan,:instant)"),
            {"plan": plan.id, "instant": instant},
        )
    except IntegrityError as error:
        if getattr(getattr(error.orig, "diag", None), "constraint_name", None) in {
            "ex_member_week",
            "uq_week_sunday",
        }:
            raise WeekConflict from None
        raise
    if week_id is None:
        raise ScheduleRequired
    row = (
        session.execute(
            select(TrainingWeek.__table__).where(
                TrainingWeek.user_id == actor.user_id,
                TrainingWeek.training_plan_id == plan.id,
                TrainingWeek.id == week_id,
            )
        )
        .mappings()
        .one()
    )
    return Week(**row)
