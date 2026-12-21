"""Atomic authoring of planned targets. Never records progress or an actual rest."""

from decimal import Decimal
from typing import Annotated, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import (
    BigInteger,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    SmallInteger,
    Text,
    UniqueConstraint,
    Uuid,
    delete,
    insert,
    select,
    text,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column
from studio.accounts.service import WebTransaction
from studio.catalog.measurements import _SIDES
from studio.catalog.schemas import MAX_MS, Side
from studio.db import Base
from studio.programs.prescriptions import ProgramExercise
from studio.programs.service import InvalidStructure, edit_version
from studio.shared.authorization import ResourceHidden
from studio.shared.context import Actor


class SetTarget(Base):
    __tablename__ = "program_set_targets"
    __table_args__ = (
        ForeignKeyConstraint(
            ["program_exercise_id", "program_version_id"],
            [ProgramExercise.id, ProgramExercise.program_version_id],
            name="fk_target_prescription",
        ),
        UniqueConstraint("program_exercise_id", "set_number", "side", name="uq_target_slot"),
    )
    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    program_exercise_id: Mapped[UUID] = mapped_column(Uuid)
    program_version_id: Mapped[UUID] = mapped_column(Uuid)
    set_number: Mapped[int] = mapped_column(SmallInteger)
    side: Mapped[str] = mapped_column(Text)
    tracking_kind: Mapped[str] = mapped_column(Text)
    reps_min: Mapped[int | None] = mapped_column(Integer)
    reps_max: Mapped[int | None] = mapped_column(Integer)
    duration_ms_min: Mapped[int | None] = mapped_column(BigInteger)
    duration_ms_max: Mapped[int | None] = mapped_column(BigInteger)
    load_kg: Mapped[Decimal | None] = mapped_column(Numeric)
    rest_ms: Mapped[int] = mapped_column(Integer)


Count = Annotated[int, Field(ge=1, le=2147483647)]
Duration = Annotated[int, Field(ge=1, le=MAX_MS)]


class Target(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    set_number: int = Field(ge=1, le=32767)
    side: Side
    rest_ms: int = Field(ge=0, le=2147483647)
    reps_min: Count | None = None
    reps_max: Count | None = None
    duration_ms_min: Duration | None = None
    duration_ms_max: Duration | None = None
    load_kg: str | None = Field(default=None, pattern=r"^[0-9]+(?:\.[0-9]+)?$", max_length=147456)

    def validate_measurement(self, kind: str, mode: str) -> None:
        if self.side not in _SIDES.get(mode, set()):
            raise InvalidStructure
        if kind == "duration":
            if self.reps_min is not None or self.reps_max is not None:
                raise InvalidStructure
            lower, upper = self.duration_ms_min, self.duration_ms_max
        elif kind in ("reps", "reps_load"):
            if self.duration_ms_min is not None or self.duration_ms_max is not None:
                raise InvalidStructure
            lower, upper = self.reps_min, self.reps_max
        else:
            raise InvalidStructure
        if (
            lower is None
            or upper is None
            or lower > upper
            or (self.load_kg is not None) != (kind == "reps_load")
        ):
            raise InvalidStructure
        if self.load_kg is not None:
            integer, _, fraction = self.load_kg.partition(".")
            if len(integer) > 131072 or len(fraction) > 16383 or Decimal(self.load_kg) <= 0:
                raise InvalidStructure


class SetTargets(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    expected_revision: int = Field(ge=1, le=2147483646)
    targets: list[Target] = Field(max_length=65534)

    @model_validator(mode="after")
    def unique(self) -> Self:
        if len({(t.set_number, t.side) for t in self.targets}) != len(self.targets):
            raise ValueError("Duplicate set and side")
        return self


def replace(transaction: WebTransaction, actor: Actor, item_id: UUID, data: SetTargets) -> dict:
    with transaction(actor) as session:
        version = session.scalar(
            select(ProgramExercise.program_version_id).where(ProgramExercise.id == item_id)
        )
        if version is None:
            raise ResourceHidden
        revision = edit_version(session, actor, version, data.expected_revision)
        clear = delete(SetTarget).where(
            SetTarget.program_exercise_id == item_id, SetTarget.program_version_id == version
        )
        # An archived source can still be removed from an owned draft.
        if not data.targets:
            session.execute(clear)
            return {"revision": revision, "targets": []}
        source = session.execute(
            text("""
SELECT p.side_mode,c.tracking_kind FROM studio.program_exercises p
JOIN studio.published_catalog c ON c.version_id=p.exercise_version_id AND c.exercise_id=p.exercise_id
WHERE p.id=:id AND p.program_version_id=:v
"""),
            {"id": item_id, "v": version},
        ).one_or_none()
        if source is None:
            raise InvalidStructure
        rows = []
        for target in data.targets:
            target.validate_measurement(source.tracking_kind, source.side_mode)
            values = target.model_dump()
            if target.load_kg is not None:
                values["load_kg"] = Decimal(target.load_kg)
            rows.append(
                {
                    **values,
                    "program_version_id": version,
                    "program_exercise_id": item_id,
                    "tracking_kind": source.tracking_kind,
                }
            )
        session.execute(clear)
        try:
            session.execute(insert(SetTarget), rows)
        except IntegrityError as exc:
            # The catalog can be archived during replacement. Roll back the
            # whole command while keeping unrelated failures distinguishable.
            if (
                getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
                == "ck_target_source"
            ):
                raise InvalidStructure from None
            raise
        result = session.scalars(
            select(SetTarget)
            .where(
                SetTarget.program_exercise_id == item_id, SetTarget.program_version_id == version
            )
            .order_by(SetTarget.set_number, SetTarget.side)
        )
        return {
            "revision": revision,
            "targets": [
                {
                    "id": row.id,
                    "tracking_kind": row.tracking_kind,
                    "set_number": row.set_number,
                    "side": row.side,
                    "rest_ms": row.rest_ms,
                    "reps_min": row.reps_min,
                    "reps_max": row.reps_max,
                    "duration_ms_min": row.duration_ms_min,
                    "duration_ms_max": row.duration_ms_max,
                    "load_kg": format(row.load_kg, "f") if row.load_kg is not None else None,
                }
                for row in result
            ],
        }
