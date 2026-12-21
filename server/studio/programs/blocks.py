"""Sequential groups of exercises in a versioned workout."""

from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import (
    ForeignKeyConstraint,
    SmallInteger,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    insert,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from studio.accounts.service import WebTransaction
from studio.db import Base
from studio.programs.service import InvalidStructure, edit_version
from studio.programs.workouts import ProgramWorkout, Titles
from studio.shared.authorization import ResourceHidden
from studio.shared.context import Actor


class WorkoutBlock(Base):
    __tablename__ = "workout_blocks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["program_workout_id", "program_version_id"],
            [ProgramWorkout.id, ProgramWorkout.program_version_id],
            name="fk_block_workout",
        ),
        UniqueConstraint("program_workout_id", "position", name="uq_block_order"),
        UniqueConstraint("id", "program_version_id", name="uq_block_anchor"),
    )
    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    program_workout_id: Mapped[UUID] = mapped_column(Uuid)
    program_version_id: Mapped[UUID] = mapped_column(Uuid)
    position: Mapped[int] = mapped_column(SmallInteger)
    block_kind: Mapped[str] = mapped_column(Text)
    title: Mapped[dict[str, str]] = mapped_column(JSONB)


Kind = Literal["warmup", "main", "cooldown", "custom"]


class CreateBlock(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    expected_revision: int = Field(ge=1, le=2147483646)
    block_kind: Kind
    title: Titles


class PatchBlock(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    expected_revision: int = Field(ge=1, le=2147483646)
    block_kind: Kind | None = None
    title: Titles | None = None

    @model_validator(mode="after")
    def require_changes(self) -> Self:
        changes = self.model_fields_set - {"expected_revision"}
        if not changes or any(getattr(self, field) is None for field in changes):
            raise ValueError("Provide block fields")
        return self


def append(transaction: WebTransaction, actor: Actor, workout_id: UUID, data: CreateBlock) -> dict:
    with transaction(actor) as session:
        version = session.scalar(
            select(ProgramWorkout.program_version_id).where(ProgramWorkout.id == workout_id)
        )
        if version is None:
            raise ResourceHidden
        revision = edit_version(session, actor, version, data.expected_revision)
        last = (
            session.scalar(
                select(func.max(WorkoutBlock.position)).where(
                    WorkoutBlock.program_workout_id == workout_id
                )
            )
            or 0
        )
        if last == 32767:
            raise InvalidStructure
        block = (
            session.execute(
                insert(WorkoutBlock)
                .values(
                    program_workout_id=workout_id,
                    program_version_id=version,
                    position=last + 1,
                    title=data.title.model_dump(),
                    block_kind=data.block_kind,
                )
                .returning(*WorkoutBlock.__table__.c)
            )
            .mappings()
            .one()
        )
        return {**block, "revision": revision}


def patch(transaction: WebTransaction, actor: Actor, block_id: UUID, data: PatchBlock) -> dict:
    with transaction(actor) as session:
        version = session.scalar(
            select(WorkoutBlock.program_version_id).where(WorkoutBlock.id == block_id)
        )
        if version is None:
            raise ResourceHidden
        revision = edit_version(session, actor, version, data.expected_revision)
        updated = (
            session.execute(
                update(WorkoutBlock)
                .where(WorkoutBlock.id == block_id, WorkoutBlock.program_version_id == version)
                .values(**data.model_dump(exclude_unset=True, exclude={"expected_revision"}))
                .returning(*WorkoutBlock.__table__.c)
            )
            .mappings()
            .one_or_none()
        )
        if updated is None:
            raise ResourceHidden
        return {**updated, "revision": revision}
