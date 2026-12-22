"""Persist actuals against a pinned session slot. No implicit success for missing data."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import Field, StrictInt, field_validator
from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    SmallInteger,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, Session, mapped_column

from studio.accounts.service import WebTransaction
from studio.billing.lifecycle import current_access
from studio.catalog.measurements import validate_actual
from studio.catalog.schemas import Actual
from studio.db import Base
from studio.programs.targets import SetTarget
from studio.shared.authorization import AccessDenied, ResourceHidden, SubscriptionRequired
from studio.shared.context import Actor
from studio.training.models import SessionExercise


class SetLog(Base):
    __tablename__ = "set_logs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["session_exercise_id", "user_id"],
            [SessionExercise.id, SessionExercise.user_id],
            name="fk_log_exercise",
        ),
        UniqueConstraint("session_exercise_id", "set_number", "side", name="uq_recorded_set"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    session_exercise_id: Mapped[UUID] = mapped_column(Uuid)
    user_id: Mapped[UUID] = mapped_column(Uuid)
    target_set_id: Mapped[UUID | None] = mapped_column(ForeignKey(SetTarget.id))
    set_number: Mapped[int] = mapped_column(SmallInteger)
    side: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    tracking_kind: Mapped[str] = mapped_column(Text)
    reps: Mapped[int | None] = mapped_column(Integer)
    duration_ms: Mapped[int | None] = mapped_column(BigInteger)
    load_kg: Mapped[Decimal | None] = mapped_column(Numeric)
    skip_reason: Mapped[str | None] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("clock_timestamp()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("clock_timestamp()")
    )
    row_version: Mapped[int] = mapped_column(Integer, server_default=text("1"))


class Conflict(Exception):
    """Refresh the current session before changing this slot."""


class InvalidRecord(Exception):
    """The result does not match the prescription."""


class Record(Actual):
    session_exercise_id: UUID
    target_set_id: UUID | None
    set_number: StrictInt = Field(ge=1, le=32767)
    expected_revision: StrictInt = Field(ge=0, le=2147483646)
    skip_reason: str | None = Field(
        default=None, min_length=1, max_length=500, pattern=r"^[^\x00]+$"
    )

    @field_validator("load_kg", mode="before")
    @classmethod
    def lossless_weight(cls, value: object) -> object:
        # JSON fractional numbers have already passed through binary floating point.
        if isinstance(value, (bool, float)):
            # Pydantic surfaces TypeError as an application failure.
            raise ValueError("Use decimal text for fractional kilograms")  # noqa: TRY004
        return value

    @field_validator("skip_reason")
    @classmethod
    def nonempty(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Empty skip reason")
        return value


def save(
    session: Session, actor: Actor, session_id: UUID, log_id: UUID, body: Record, *, enabled: bool
) -> dict:
    if not enabled:
        raise AccessDenied
    source = session.execute(
        text("""
        SELECT x.tracking_kind,x.prescription_snapshot FROM studio.session_exercises x
        JOIN studio.users u ON u.id=x.user_id AND u.is_active AND u.role='member'
        WHERE x.training_session_id=:sid AND x.user_id=:user AND x.id=:exercise
    """),
        {"sid": session_id, "user": actor.user_id, "exercise": body.session_exercise_id},
    ).one_or_none()
    if not source:
        raise ResourceHidden
    access = current_access(session, actor, ready=frozenset({"training_write"}))
    if "training_write" not in access.rights.capabilities:
        raise SubscriptionRequired
    snapshot = source.prescription_snapshot
    try:
        validate_actual(
            source.tracking_kind,
            snapshot["side_mode"],
            body.model_dump(include=set(Actual.model_fields)),
        )
    except ValueError:
        raise InvalidRecord from None
    if body.status != "skipped" and body.skip_reason is not None:
        raise InvalidRecord
    target = next(
        (
            x["id"]
            for x in snapshot["targets"]
            if x["set_number"] == body.set_number and x["side"] == body.side
        ),
        None,
    )
    if target != (str(body.target_set_id) if body.target_set_id else None):
        raise InvalidRecord

    result = session.scalar(
        text("""
        SELECT studio.record_set(:session,:log,:session_exercise_id,:target_set_id,:set_number,
            :side,:status,:reps,:duration_ms,:load_kg,:skip_reason,:expected_revision)
        """),
        dict(body.model_dump(), session=session_id, log=log_id),
    )
    if not result:
        raise ResourceHidden
    if result.get("error") == "unpaid":
        raise SubscriptionRequired
    if result.get("error"):
        raise Conflict
    row = (
        session.execute(
            text("""
        SELECT l.id,l.session_exercise_id,l.target_set_id,l.set_number,l.side,l.status,l.tracking_kind,
            l.reps,l.duration_ms,l.load_kg::text AS load_kg,l.skip_reason,l.row_version AS revision,
            h.data_revision
        FROM studio.set_logs l JOIN studio.session_exercises x ON x.id=l.session_exercise_id
        JOIN studio.training_sessions h ON h.id=x.training_session_id
        WHERE l.id=:log AND l.user_id=:user AND h.id=:session
        """),
            {"log": log_id, "user": actor.user_id, "session": session_id},
        )
        .mappings()
        .one()
    )
    return dict(row)


def record(
    transaction: WebTransaction,
    actor: Actor,
    session_id: UUID,
    log_id: UUID,
    body: Record,
    *,
    enabled: bool,
) -> dict:
    with transaction(actor) as session:
        return save(session, actor, session_id, log_id, body, enabled=enabled)
