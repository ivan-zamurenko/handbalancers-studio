"""Append to a week or atomically permute exactly one existing week."""

from typing import Annotated, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import (
    Boolean,
    ForeignKey,
    SmallInteger,
    UniqueConstraint,
    Uuid,
    func,
    insert,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from studio.accounts.service import WebTransaction
from studio.db import Base
from studio.programs.models import ProgramVersion
from studio.programs.service import InvalidStructure, edit_version
from studio.shared.context import Actor


class ProgramWorkout(Base):
    __tablename__ = "program_workouts"
    __table_args__ = (
        UniqueConstraint(
            "program_version_id",
            "week_number",
            "position",
            name="uq_week_position",
            deferrable=True,
            initially="IMMEDIATE",
        ),
        UniqueConstraint("id", "program_version_id", name="uq_workout_anchor"),
    )
    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    program_version_id: Mapped[UUID] = mapped_column(ForeignKey(ProgramVersion.id))
    week_number: Mapped[int] = mapped_column(SmallInteger)
    position: Mapped[int] = mapped_column(SmallInteger)
    titles: Mapped[dict[str, str]] = mapped_column(JSONB)
    planned_minutes: Mapped[int] = mapped_column(SmallInteger)
    standalone_allowed: Mapped[bool] = mapped_column(Boolean)
    planning_metadata: Mapped[dict[str, object]] = mapped_column(
        JSONB, server_default=text("""'{"completeness":"unknown"}'::jsonb""")
    )


Title = Annotated[str, Field(min_length=1, max_length=240, pattern=r"^[^\x00]+$")]


class Titles(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, str_strip_whitespace=True, hide_input_in_errors=True
    )
    uk: Title
    en: Title


class CreateWorkout(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    expected_revision: int = Field(ge=1, le=2147483646)
    week_number: int = Field(ge=1, le=32767)
    planned_minutes: int = Field(ge=1, le=32767)
    standalone_allowed: bool
    titles: Titles


class Reorder(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    expected_revision: int = Field(strict=True, ge=1, le=2147483646)
    ids: list[UUID] = Field(min_length=1, max_length=32767)

    @model_validator(mode="after")
    def unique(self) -> Self:
        if len(set(self.ids)) != len(self.ids):
            raise ValueError("Duplicate workout")
        return self


def append(
    transaction: WebTransaction, actor: Actor, version_id: UUID, data: CreateWorkout
) -> dict:
    with transaction(actor) as session:
        revision = edit_version(session, actor, version_id, data.expected_revision)
        last = (
            session.scalar(
                select(func.max(ProgramWorkout.position)).where(
                    ProgramWorkout.program_version_id == version_id,
                    ProgramWorkout.week_number == data.week_number,
                )
            )
            or 0
        )
        if last == 32767:
            raise InvalidStructure
        fields = data.model_dump(exclude={"expected_revision"})
        workout_id = session.execute(
            insert(ProgramWorkout)
            .values(program_version_id=version_id, position=last + 1, **fields)
            .returning(ProgramWorkout.id)
        ).scalar_one()
        return {**fields, "id": workout_id, "position": last + 1, "revision": revision}


def reorder(transaction: WebTransaction, actor: Actor, version_id: UUID, data: Reorder) -> dict:
    with transaction(actor) as session:
        revision = edit_version(session, actor, version_id, data.expected_revision)
        week = (
            select(ProgramWorkout.week_number)
            .where(
                ProgramWorkout.id == data.ids[0], ProgramWorkout.program_version_id == version_id
            )
            .scalar_subquery()
        )
        current = session.scalars(
            select(ProgramWorkout.id).where(
                ProgramWorkout.program_version_id == version_id, ProgramWorkout.week_number == week
            )
        )
        if set(current) != set(data.ids):
            raise InvalidStructure
        # The deferrable UNIQUE is checked at the end of this single statement.
        result = session.execute(
            text("""
UPDATE studio.program_workouts AS w SET position=source.ord::smallint
FROM unnest(CAST(:ids AS uuid[])) WITH ORDINALITY AS source(id,ord)
WHERE w.id=source.id AND w.program_version_id=:version
RETURNING w.id
"""),
            {"ids": data.ids, "version": version_id},
        )
        if set(result.scalars()) != set(data.ids):
            raise InvalidStructure
        return {"ids": data.ids, "revision": revision}
