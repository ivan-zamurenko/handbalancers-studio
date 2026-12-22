"""An explicit coach action pins a published catalogue version in the member's plan."""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator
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
from sqlalchemy.orm import Mapped, mapped_column

from studio.accounts.coach_access import require_client
from studio.accounts.models import User
from studio.accounts.service import RevisionConflict, WebTransaction
from studio.db import Base
from studio.planning.models import TrainingPlan
from studio.programs.models import ProgramVersion
from studio.shared.authorization import AccessDenied, ResourceHidden
from studio.shared.context import Actor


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


class AssignPrimary(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    program_version_id: UUID
    starts_on: date
    training_plan_id: UUID | None = None
    expected_revision: int = Field(strict=True, ge=0, le=2147483646)
    replaces_assignment_id: UUID | None = None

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


class InvalidStart(Exception):
    pass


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
        if result is None:
            raise ResourceHidden
        if result.get("error") == "denied":
            raise AccessDenied
        if result.get("error") == "date":
            raise InvalidStart
    if "error" in result:
        raise RevisionConflict(result["current"])
    return result
