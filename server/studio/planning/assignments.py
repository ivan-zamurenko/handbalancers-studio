"""An explicit coach action pins a published catalogue version in the member's plan."""

from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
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
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column

from studio.accounts.coach_access import require_client
from studio.accounts.models import User
from studio.accounts.service import WebTransaction
from studio.db import Base
from studio.planning.models import TrainingPlan
from studio.programs.models import ProgramVersion
from studio.shared.authorization import AccessDenied, ResourceHidden
from studio.shared.context import Actor
from studio.shared.idempotency import Receipt, execute_once


class Assignment(Base):
    __tablename__ = "user_programs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["training_plan_id", "user_id"],
            [TrainingPlan.id, TrainingPlan.user_id],
            name="fk_assignment_owner",
        ),
        UniqueConstraint(
            "id", "user_id", "training_plan_id", "program_version_id", name="uq_assignment_source"
        ),
        UniqueConstraint("id", "user_id", "training_plan_id", name="uq_assignment_plan"),
        ForeignKeyConstraint(
            ["replaces_assignment_id", "user_id", "training_plan_id"],
            [
                "studio.user_programs.id",
                "studio.user_programs.user_id",
                "studio.user_programs.training_plan_id",
            ],
            name="fk_assignment_predecessor",
        ),
        UniqueConstraint("replaces_assignment_id", name="uq_assignment_successor"),
        Index(
            "uq_current_primary",
            "training_plan_id",
            unique=True,
            postgresql_where=text(
                "assignment_role='primary' AND status IN ('pending','active','paused')"
            ),
        ),
        Index("ix_member_assignments", "user_id", "training_plan_id"),
    )
    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id))
    training_plan_id: Mapped[UUID] = mapped_column(Uuid)
    program_version_id: Mapped[UUID] = mapped_column(ForeignKey(ProgramVersion.id))
    assignment_role: Mapped[str] = mapped_column(Text)
    assignment_source: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date | None] = mapped_column(Date)
    timezone_snapshot: Mapped[str] = mapped_column(Text)
    schedule_snapshot: Mapped[dict] = mapped_column(JSONB)
    replaces_assignment_id: Mapped[UUID | None] = mapped_column(Uuid)
    assigned_by_user_id: Mapped[UUID | None] = mapped_column(ForeignKey(User.id))
    analysis_run_id: Mapped[UUID | None] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    row_version: Mapped[int] = mapped_column(Integer, server_default=text("1"))


class AssignmentDates(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    program_version_id: UUID
    starts_on: date

    @field_validator("starts_on", mode="before")
    @classmethod
    def date_only(cls, value: object) -> date:
        if (
            not isinstance(value, str)
            or len(value) != 10
            or date.fromisoformat(value).isoformat() != value
        ):
            raise ValueError("Expected an ISO calendar date")
        return date.fromisoformat(value)


class AssignPrimary(AssignmentDates):
    training_plan_id: UUID | None = None
    expected_revision: int = Field(strict=True, ge=0, le=2147483646)
    replaces_assignment_id: UUID | None = None


class CalendarRequest(AssignmentDates):
    action: Literal["preview", "confirm"]
    weekdays: list[Annotated[int, Field(strict=True, ge=1, le=7)]] | None = Field(
        default=None, min_length=1, max_length=3
    )
    preview_token: str | None = Field(default=None, pattern=r"^[0-9]{10}:[0-9a-f]{64}$")

    @model_validator(mode="after")
    def check_confirmation(self) -> Self:
        if (self.action == "confirm") != (self.preview_token is not None):
            raise ValueError("Confirm a preview exactly as displayed")
        if self.weekdays and len(set(self.weekdays)) != len(self.weekdays):
            raise ValueError("Choose distinct days")
        return self


class AssignmentConflict(Exception):
    def __init__(self, current: dict) -> None:
        self.current = current


class InvalidStart(Exception):
    pass


def _checked(result: dict | None) -> dict:
    if result is None:
        raise ResourceHidden
    if result.get("error") == "denied":
        raise AccessDenied
    if result.get("error") == "date":
        raise InvalidStart
    if "error" in result:
        raise AssignmentConflict(result.get("current", {}))
    return result


def assign_primary(
    transaction: WebTransaction,
    actor: Actor,
    member_id: UUID,
    data: AssignPrimary,
    *,
    ready: frozenset[str] = frozenset(),
) -> dict:
    with transaction(actor) as session:
        require_client(session, actor, member_id)
        if not {"training_write", "weekly_human_review"}.issubset(ready):
            raise AccessDenied
        # Cross-owner access is limited to this command. No client billing row
        # or unassigned private programme can be read by the coach.
        result = session.scalar(
            text("SELECT studio.assign_primary(:member,:version,:day,:plan,:revision,:previous)"),
            {
                "member": member_id,
                "version": data.program_version_id,
                "day": data.starts_on,
                "plan": data.training_plan_id,
                "revision": data.expected_revision,
                "previous": data.replaces_assignment_id,
            },
        )
        return _checked(result)


def calendar(
    transaction: WebTransaction,
    actor: Actor,
    member_id: UUID,
    data: CalendarRequest,
    *,
    ready: frozenset[str],
    key: str | None,
) -> dict:
    def run(session: Session, token: str | None) -> dict:
        return _checked(
            session.scalar(
                text(
                    "SELECT studio.coach_calendar(:member,:version,:day,CAST(:days AS smallint[]),:token)"
                ),
                {
                    "member": member_id,
                    "version": data.program_version_id,
                    "day": data.starts_on,
                    "days": data.weekdays,
                    "token": token,
                },
            )
        )

    def authorize(session: Session) -> None:
        # A receipt is never an access grant, even for the same coach.
        run(session, "authorize")

    def write(session: Session) -> Receipt:
        result = run(session, data.preview_token)
        return Receipt(UUID(result["id"]), 201)

    with transaction(actor) as session:
        require_client(session, actor, member_id)
        if not {"training_write", "weekly_human_review"}.issubset(ready):
            raise AccessDenied
        if data.action == "preview":
            return run(session, None)
        if key is None:
            raise InvalidStart
        receipt = execute_once(
            session,
            actor,
            operation="coach.calendar",
            key=key,
            payload={"member_id": str(member_id), **data.model_dump(mode="json")},
            authorize=authorize,
            effect=write,
            expires_at=datetime.now(UTC) + timedelta(days=1),
        )
        return {"id": str(receipt.resource_id)}
