"""Private approval records. An approval does not certify external availability."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Integer, Text, UniqueConstraint, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column
from studio.db import Base


class DemoApproval(Base):
    __tablename__ = "exercise_demo_approvals"
    __table_args__ = (
        UniqueConstraint("exercise_id", "source_revision", name="uq_exercise_demo_approval"),
        {"schema": "studio_private"},
    )
    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    exercise_id: Mapped[UUID] = mapped_column(ForeignKey("studio.exercises.id"))
    source_revision: Mapped[int] = mapped_column(Integer)
    url: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    approved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


def example(approved_url: str | None) -> dict[str, str]:
    if approved_url is None:
        return {"status": "unavailable"}
    return {"status": "approved", "url": approved_url}
