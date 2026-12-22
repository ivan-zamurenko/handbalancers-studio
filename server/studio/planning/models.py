"""Plan identity and revisions shared by future assignments and schedule commands."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from studio.accounts.models import User
from studio.db import Base


class TrainingPlan(Base):
    __tablename__ = "training_plans"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_training_plan_owner"),
        Index(
            "uq_current_training_plan",
            "user_id",
            unique=True,
            postgresql_where=text("status IN ('active','paused')"),
        ),
    )
    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id))
    management_mode: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default=text("'active'"))
    planning_rule_set_id: Mapped[UUID | None] = mapped_column(Uuid)
    coach_user_id: Mapped[UUID | None] = mapped_column(ForeignKey(User.id))
    row_version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    context_revision: Mapped[int] = mapped_column(BigInteger, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
