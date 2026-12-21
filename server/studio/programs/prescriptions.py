"""Select an immutable exercise version. Never copy or pin a demonstration URL."""

from typing import Annotated, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import (
    ForeignKeyConstraint,
    Index,
    SmallInteger,
    Text,
    UniqueConstraint,
    Uuid,
    bindparam,
    func,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from studio.accounts.service import WebTransaction
from studio.catalog.models import ExerciseVersion
from studio.catalog.schemas import SideMode
from studio.db import Base
from studio.programs.blocks import WorkoutBlock
from studio.programs.service import InvalidStructure, StaleProgram, authorize_version, edit_version
from studio.shared.authorization import ResourceHidden
from studio.shared.context import Actor


class ProgramExercise(Base):
    __tablename__ = "program_exercises"
    __table_args__ = (
        ForeignKeyConstraint(
            ["workout_block_id", "program_version_id"],
            [WorkoutBlock.id, WorkoutBlock.program_version_id],
            name="fk_prescription_block",
        ),
        ForeignKeyConstraint(
            ["exercise_version_id", "exercise_id"],
            [ExerciseVersion.id, ExerciseVersion.exercise_id],
            name="fk_prescription_exercise",
        ),
        Index("ix_program_exercises_version", "program_version_id"),
        Index("ix_prescription_source", "exercise_version_id", "exercise_id"),
        UniqueConstraint("workout_block_id", "position", name="uq_prescription_order"),
        UniqueConstraint("id", "program_version_id", name="uq_prescription_anchor"),
    )
    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    workout_block_id: Mapped[UUID] = mapped_column(Uuid)
    program_version_id: Mapped[UUID] = mapped_column(Uuid)
    exercise_id: Mapped[UUID] = mapped_column(Uuid)
    exercise_version_id: Mapped[UUID] = mapped_column(Uuid)
    position: Mapped[int] = mapped_column(SmallInteger)
    side_mode: Mapped[str] = mapped_column(Text)
    notes_snapshot: Mapped[dict[str, str] | None] = mapped_column(JSONB(none_as_null=True))


Note = Annotated[str, Field(min_length=1, max_length=2000, pattern=r"^[^\x00]+$")]


class Instructions(BaseModel):
    """Public bilingual directions for this slot, never private coach feedback."""

    model_config = ConfigDict(
        extra="forbid", strict=True, str_strip_whitespace=True, hide_input_in_errors=True
    )
    uk: Note
    en: Note


class CreatePrescription(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    expected_revision: int = Field(strict=True, ge=1, le=2147483646)
    exercise_id: UUID
    exercise_version_id: UUID
    side_mode: SideMode
    notes_snapshot: Instructions | None = None


class PatchPrescription(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    expected_revision: int = Field(ge=1, le=2147483646)
    side_mode: SideMode | None = None
    notes_snapshot: Instructions | None = None

    @model_validator(mode="after")
    def require_changes(self) -> Self:
        if not (self.model_fields_set - {"expected_revision"}) or (
            "side_mode" in self.model_fields_set and self.side_mode is None
        ):
            raise ValueError("Provide changes")
        return self


def append(
    transaction: WebTransaction, actor: Actor, block_id: UUID, data: CreatePrescription
) -> dict:
    with transaction(actor) as session:
        version = session.scalar(
            select(WorkoutBlock.program_version_id).where(WorkoutBlock.id == block_id)
        )
        if version is None:
            raise ResourceHidden
        revision = edit_version(session, actor, version, data.expected_revision)
        last = (
            session.scalar(
                select(func.max(ProgramExercise.position)).where(
                    ProgramExercise.workout_block_id == block_id
                )
            )
            or 0
        )
        if last == 32767:
            raise InvalidStructure
        # Select and insert with one PostgreSQL snapshot. A concurrent archive
        # or revocation before this statement produces no row, not an RLS error.
        statement = text("""
INSERT INTO studio.program_exercises (workout_block_id,program_version_id,position,
    exercise_id,exercise_version_id,side_mode,notes_snapshot)
SELECT :block, :program, :position, c.exercise_id, c.version_id, :side_mode, :notes_snapshot
FROM studio.published_catalog c
WHERE c.exercise_id=:exercise_id AND c.version_id=:exercise_version_id
RETURNING id,workout_block_id,program_version_id,position,exercise_id,exercise_version_id,
    side_mode,notes_snapshot
""").bindparams(bindparam("notes_snapshot", type_=JSONB(none_as_null=True)))
        item = (
            session.execute(
                statement,
                {
                    **data.model_dump(exclude={"expected_revision"}),
                    "block": block_id,
                    "program": version,
                    "position": last + 1,
                },
            )
            .mappings()
            .one_or_none()
        )
        if item is None:
            authorize_version(session, actor, version)
            raise InvalidStructure
        return {**item, "revision": revision}


def patch(
    transaction: WebTransaction, actor: Actor, item_id: UUID, data: PatchPrescription
) -> dict:
    with transaction(actor) as session:
        version = session.scalar(
            select(ProgramExercise.program_version_id).where(ProgramExercise.id == item_id)
        )
        if version is None:
            raise ResourceHidden
        revision = edit_version(session, actor, version, data.expected_revision)
        if data.side_mode is not None and session.scalar(
            text("""
SELECT 1 FROM studio.program_exercises p WHERE p.id=:id AND p.side_mode<>:side
AND EXISTS (SELECT 1 FROM studio.program_set_targets t WHERE t.program_exercise_id=p.id)
"""),
            {"id": item_id, "side": data.side_mode},
        ):
            raise StaleProgram
        item = (
            session.execute(
                update(ProgramExercise)
                .where(ProgramExercise.id == item_id, ProgramExercise.program_version_id == version)
                .values(**data.model_dump(exclude_unset=True, exclude={"expected_revision"}))
                .returning(*ProgramExercise.__table__.c)
            )
            .mappings()
            .one_or_none()
        )
        if item is None:
            raise ResourceHidden
        return {**item, "revision": revision}
