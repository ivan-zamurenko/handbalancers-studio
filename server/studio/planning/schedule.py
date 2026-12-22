"""One authorised calendar slot in the caller's transaction, with a pinned source."""

from dataclasses import asdict, dataclass
from datetime import date, datetime
from typing import Literal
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
from sqlalchemy.orm import Mapped, Session, mapped_column

from studio.accounts.models import User
from studio.db import Base
from studio.planning.assignments import Assignment
from studio.planning.models import TrainingPlan
from studio.planning.plans import ensure_current
from studio.planning.weeks import TrainingWeek
from studio.programs.workouts import ProgramWorkout
from studio.shared.authorization import AccessDenied, ResourceHidden
from studio.shared.context import Actor


class ScheduledWorkout(Base):
    __tablename__ = "scheduled_workouts"
    __table_args__ = (
        UniqueConstraint(
            "id", "user_id", "training_plan_id", "program_version_id", name="uq_slot_source"
        ),
        UniqueConstraint("id", "user_id", "training_plan_id", name="uq_slot_plan"),
        ForeignKeyConstraint(
            ["training_plan_id", "user_id"],
            [TrainingPlan.id, TrainingPlan.user_id],
            name="fk_slot_plan",
        ),
        ForeignKeyConstraint(
            ["training_week_id", "user_id", "training_plan_id"],
            [TrainingWeek.id, TrainingWeek.user_id, TrainingWeek.training_plan_id],
            name="fk_slot_week",
        ),
        ForeignKeyConstraint(
            ["program_workout_id", "program_version_id"],
            [ProgramWorkout.id, ProgramWorkout.program_version_id],
            name="fk_slot_workout",
        ),
        ForeignKeyConstraint(
            ["user_program_id", "user_id", "training_plan_id", "program_version_id"],
            [
                Assignment.id,
                Assignment.user_id,
                Assignment.training_plan_id,
                Assignment.program_version_id,
            ],
            name="fk_slot_assignment",
        ),
        ForeignKeyConstraint(
            ["replaced_occurrence_id", "user_id", "training_plan_id"],
            [
                "studio.scheduled_workouts.id",
                "studio.scheduled_workouts.user_id",
                "studio.scheduled_workouts.training_plan_id",
            ],
            name="fk_slot_predecessor",
        ),
        UniqueConstraint("user_program_id", "sequence_number", name="uq_slot_sequence"),
        UniqueConstraint("user_id", "request_id", name="uq_extra_request"),
        Index("ix_slot_calendar", "user_id", "scheduled_for", "id"),
        Index("ix_slot_week", "training_week_id"),
    )
    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id))
    training_plan_id: Mapped[UUID] = mapped_column(Uuid)
    training_week_id: Mapped[UUID] = mapped_column(Uuid)
    program_version_id: Mapped[UUID] = mapped_column(Uuid)
    program_workout_id: Mapped[UUID] = mapped_column(Uuid)
    user_program_id: Mapped[UUID | None] = mapped_column(Uuid)
    origin_kind: Mapped[str] = mapped_column(Text)
    sequence_number: Mapped[int | None] = mapped_column(Integer)
    request_id: Mapped[UUID | None] = mapped_column(Uuid)
    scheduled_for: Mapped[date] = mapped_column(Date)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(Text, server_default=text("'planned'"))
    skip_reason: Mapped[str | None] = mapped_column(Text)
    replaced_occurrence_id: Mapped[UUID | None] = mapped_column(Uuid)
    row_version: Mapped[int] = mapped_column(Integer, server_default=text("1"))


@dataclass(frozen=True, slots=True, kw_only=True)
class Slot:
    training_week_id: UUID
    program_version_id: UUID
    program_workout_id: UUID
    origin_kind: Literal["primary", "assessment", "additional"]
    scheduled_for: date
    scheduled_at: datetime | None = None
    user_program_id: UUID | None = None
    sequence_number: int | None = None
    request_id: UUID | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Occurrence(Slot):
    id: UUID
    user_id: UUID
    training_plan_id: UUID
    status: str
    skip_reason: str | None
    replaced_occurrence_id: UUID | None
    row_version: int


class SlotConflict(Exception):
    """The same assignment position or additional request was used for a different slot."""


def materialize(
    session: Session, actor: Actor, slot: Slot, *, ready: frozenset[str] = frozenset()
) -> Occurrence:
    """Consume an explicit choice, without generating a default clock or selecting a load."""
    if isinstance(slot.scheduled_for, datetime) or (
        slot.scheduled_at is not None and slot.scheduled_at.utcoffset() is None
    ):
        raise ValueError("A calendar date and an optional timezone-aware instant are required")
    plan = ensure_current(session, actor, ready=ready)
    if plan.status != "active":
        raise AccessDenied
    result = session.scalar(
        text("""SELECT studio.materialize_slot(
            :plan,:training_week_id,:program_version_id,:program_workout_id,:origin_kind,
            :scheduled_for,:scheduled_at,:user_program_id,:sequence_number,:request_id)"""),
        {"plan": plan.id, **asdict(slot)},
    )
    if result is None:
        raise ResourceHidden
    if "error" in result:
        raise SlotConflict
    row = (
        session.execute(
            select(ScheduledWorkout.__table__).where(
                ScheduledWorkout.user_id == actor.user_id,
                ScheduledWorkout.training_plan_id == plan.id,
                ScheduledWorkout.id == UUID(result["id"]),
            )
        )
        .mappings()
        .one()
    )
    return Occurrence(**row)
