"""Explicit consent decisions. This module grants no provider or data access by itself."""

import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    Uuid,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Mapped, Session, mapped_column

from studio.accounts.models import User
from studio.db import Base
from studio.shared.authorization import AccessDenied, require_owner
from studio.shared.context import Actor

Purpose = Literal["personalization", "model_training"]


class ProcessingPermission(Base):
    __tablename__ = "processing_permissions"
    __table_args__ = (
        UniqueConstraint("user_id", "decision_id", name="uq_permission_decision"),
        Index(
            "uq_current_processing_permission",
            "user_id",
            "purpose",
            unique=True,
            postgresql_where=text("status='granted'"),
        ),
    )
    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id))
    decision_id: Mapped[UUID] = mapped_column(Uuid)
    purpose: Mapped[str] = mapped_column(Text)
    policy_version: Mapped[str] = mapped_column(Text)
    private_notes: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'granted'"))
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("statement_timestamp()")
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


def _validate(purpose: Purpose, policy_version: str) -> None:
    if purpose not in ("personalization", "model_training") or not re.fullmatch(
        r"[!-~]{1,128}", policy_version
    ):
        raise ValueError("An explicit processing purpose and policy version are required")


def grant(
    session: Session,
    actor: Actor,
    *,
    purpose: Purpose,
    policy_version: str,
    decision_id: UUID,
    private_notes: bool = False,
) -> UUID:
    """Use one stable decision_id per explicit opt-in, including concurrent retries."""
    _validate(purpose, policy_version)
    if not isinstance(decision_id, UUID):
        raise TypeError("An explicit decision ID is required")
    if type(private_notes) is not bool or (private_notes and purpose != "personalization"):
        raise ValueError("Invalid note permission")
    table = ProcessingPermission
    inserted = session.scalar(
        insert(table)
        .values(
            decision_id=decision_id,
            user_id=actor.user_id,
            purpose=purpose,
            policy_version=policy_version,
            private_notes=private_notes,
        )
        .on_conflict_do_nothing()
        .returning(table.id)
    )
    if inserted is not None:
        return inserted
    existing = session.scalar(
        select(table.id).where(
            table.user_id == actor.user_id,
            table.status == "granted",
            table.purpose == purpose,
            table.policy_version == policy_version,
            table.decision_id == decision_id,
            table.private_notes == private_notes,
        )
    )
    if existing is None:
        raise AccessDenied
    return existing


def revoke(session: Session, actor: Actor, grant_id: UUID) -> None:
    table = ProcessingPermission
    revoked = session.scalar(
        update(table)
        .where(table.user_id == actor.user_id, table.id == grant_id, table.status == "granted")
        .values(status="revoked")
        .returning(table.id)
    )
    if revoked is None:
        raise AccessDenied


def _current(
    session: Session,
    actor: Actor,
    purpose: Purpose,
    policy_version: str,
    grant_id: UUID | None,
    *,
    note: bool,
) -> UUID:
    _validate(purpose, policy_version)
    table = ProcessingPermission
    query = select(table.id).where(
        table.user_id == actor.user_id,
        table.status == "granted",
        table.purpose == purpose,
        table.policy_version == policy_version,
    )
    if grant_id is not None:
        query = query.where(table.id == grant_id)
    if note:
        query = query.where(table.private_notes)
    current = session.scalar(query)
    if current is None:
        raise AccessDenied
    return current


def require_permission(
    session: Session,
    actor: Actor,
    *,
    purpose: Purpose,
    policy_version: str,
    grant_id: UUID | None = None,
) -> UUID:
    """Pin the returned ID on enqueue. Recheck that exact ID before each use."""
    return _current(session, actor, purpose, policy_version, grant_id, note=False)


def require_private_note(
    session: Session,
    actor: Actor,
    *,
    policy_version: str,
    grant_id: UUID,
    note_owner: UUID,
    coach_authorized: bool,
) -> UUID:
    """Caller must separately check the coach's current grant for this exact note."""
    require_owner(actor, note_owner)
    if coach_authorized is not True or not isinstance(grant_id, UUID):
        raise AccessDenied
    return _current(session, actor, "personalization", policy_version, grant_id, note=True)
