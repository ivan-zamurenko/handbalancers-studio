"""Guided execution records, independent of subsequent catalogue changes."""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    SmallInteger,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from studio.accounts.models import User
from studio.catalog.models import ExerciseVersion
from studio.db import Base
from studio.planning.assignments import Assignment
from studio.planning.schedule import ScheduledWorkout
from studio.programs.prescriptions import ProgramExercise


class TrainingSession(Base):
    __tablename__ = "training_sessions"
    __table_args__ = (
        UniqueConstraint("scheduled_workout_id", name="uq_session_occurrence"),
        UniqueConstraint("id", "user_id", name="uq_session_owner"),
        UniqueConstraint("id", "user_id", "program_version_id", name="uq_session_source"),
        ForeignKeyConstraint(
            ["scheduled_workout_id", "user_id", "training_plan_id", "program_version_id"],
            [
                ScheduledWorkout.id,
                ScheduledWorkout.user_id,
                ScheduledWorkout.training_plan_id,
                ScheduledWorkout.program_version_id,
            ],
            name="fk_session_occurrence",
        ),
        ForeignKeyConstraint(
            ["user_program_id", "user_id", "training_plan_id", "program_version_id"],
            [
                Assignment.id,
                Assignment.user_id,
                Assignment.training_plan_id,
                Assignment.program_version_id,
            ],
            name="fk_session_assignment",
        ),
        Index(
            "uq_live_session",
            "user_id",
            unique=True,
            postgresql_where=text("status IN ('in_progress','paused')"),
        ),
    )
    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id))
    training_plan_id: Mapped[UUID] = mapped_column(Uuid)
    scheduled_workout_id: Mapped[UUID] = mapped_column(Uuid)
    program_version_id: Mapped[UUID] = mapped_column(Uuid)
    user_program_id: Mapped[UUID | None] = mapped_column(Uuid)
    source: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    performed_on: Mapped[date] = mapped_column(Date)
    timezone_snapshot: Mapped[str] = mapped_column(Text)
    workout_snapshot: Mapped[dict] = mapped_column(JSONB)
    data_revision: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    row_version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class SessionExercise(Base):
    __tablename__ = "session_exercises"
    __table_args__ = (
        ForeignKeyConstraint(
            ["training_session_id", "user_id", "program_version_id"],
            [TrainingSession.id, TrainingSession.user_id, TrainingSession.program_version_id],
            name="fk_performance_session",
        ),
        ForeignKeyConstraint(
            ["program_exercise_id", "program_version_id"],
            [ProgramExercise.id, ProgramExercise.program_version_id],
            name="fk_performance_source",
        ),
        UniqueConstraint("id", "user_id", name="uq_performance_owner"),
        UniqueConstraint("training_session_id", "position", name="uq_performance_order"),
        UniqueConstraint(
            "training_session_id", "program_exercise_id", name="uq_performance_source"
        ),
    )
    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    training_session_id: Mapped[UUID] = mapped_column(Uuid)
    user_id: Mapped[UUID] = mapped_column(Uuid)
    program_version_id: Mapped[UUID] = mapped_column(Uuid)
    program_exercise_id: Mapped[UUID] = mapped_column(Uuid)
    exercise_version_id: Mapped[UUID] = mapped_column(ForeignKey(ExerciseVersion.id))
    position: Mapped[int] = mapped_column(SmallInteger)
    tracking_kind: Mapped[str] = mapped_column(Text)
    prescription_snapshot: Mapped[dict] = mapped_column(JSONB)
    snapshot_schema_version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    row_version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
