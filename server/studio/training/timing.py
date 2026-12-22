"""Server-owned activity intervals. A pause and a background disconnect are distinct."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, Session, mapped_column

from studio.accounts.service import WebTransaction
from studio.billing.lifecycle import current_access
from studio.db import Base
from studio.shared.authorization import AccessDenied, ResourceHidden, SubscriptionRequired
from studio.shared.context import Actor
from studio.training.models import TrainingSession


class TimeSegment(Base):
    __tablename__ = "session_time_segments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["training_session_id", "user_id"],
            [TrainingSession.id, TrainingSession.user_id],
            name="fk_segment_owner",
        ),
        UniqueConstraint("training_session_id", "revision", name="uq_segment_revision"),
        Index(
            "uq_open_segment",
            "training_session_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
        ),
    )
    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    training_session_id: Mapped[UUID] = mapped_column(Uuid)
    user_id: Mapped[UUID] = mapped_column(Uuid)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    prompt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    action: Mapped[str] = mapped_column(Text)
    revision: Mapped[int] = mapped_column(Integer)


class Conflict(Exception):
    """Refresh the session after a competing transition."""


def change(
    session: Session, actor: Actor, sid: UUID, action: str, revision: int, *, enabled: bool
) -> dict:
    if not enabled:
        raise AccessDenied
    if not session.scalar(
        text("""
        SELECT h.id FROM studio.training_sessions h
        JOIN studio.users u ON u.id=h.user_id AND u.is_active AND u.role='member'
        WHERE h.id=:sid AND h.user_id=:member
    """),
        {"sid": sid, "member": actor.user_id},
    ):
        raise ResourceHidden
    access = current_access(session, actor, ready=frozenset({"training_write"}))
    if "training_write" not in access.rights.capabilities:
        raise SubscriptionRequired
    result = session.scalar(
        text("SELECT studio.time_session(:sid,:action,:revision)"),
        {"sid": sid, "action": action, "revision": revision},
    )
    if not result:
        raise ResourceHidden
    if result.get("error") == "unpaid":
        raise SubscriptionRequired
    if result.get("error") == "time_confirmation_required":
        # Commit the prompt boundary so another tab or a delayed response sees the same gap.
        return dict(result)
    if result.get("error"):
        raise Conflict
    return dict(result)


def apply(
    transaction: WebTransaction,
    actor: Actor,
    sid: UUID,
    action: str,
    revision: int,
    *,
    enabled: bool,
) -> dict:
    with transaction(actor) as session:
        return change(session, actor, sid, action, revision, enabled=enabled)
