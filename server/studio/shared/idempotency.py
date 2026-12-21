"""Repeat a local product command in the caller's READ COMMITTED transaction."""

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, SmallInteger, Text, UniqueConstraint, Uuid, text
from sqlalchemy.orm import Mapped, Session, mapped_column

from studio.accounts.models import User
from studio.db import Base
from studio.shared.authorization import AccessDenied
from studio.shared.context import Actor


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_records"
    __table_args__ = (
        UniqueConstraint(
            "actor_user_id", "operation", "idempotency_key", name="uq_command_receipt"
        ),
        {"schema": "studio_private"},
    )
    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    actor_user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id))
    operation: Mapped[str] = mapped_column(Text)
    idempotency_key: Mapped[str] = mapped_column(Text)
    request_hash: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default=text("'completed'"))
    response_resource_id: Mapped[UUID] = mapped_column(Uuid)
    response_code: Mapped[int] = mapped_column(SmallInteger)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class IdempotencyMismatch(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Receipt:
    resource_id: UUID
    status_code: int


def execute_once(
    session: Session,
    actor: Actor,
    *,
    operation: str,
    key: str,
    payload: dict[str, object],
    authorize: Callable[[Session], None],
    effect: Callable[[Session], Receipt],
    expires_at: datetime,
) -> Receipt:
    """Pass validated JSON including target IDs. Never perform network I/O in callbacks.

    Expiration permits future cleanup. Until then the recorded result wins.
    Business-level uniqueness must hold even after receipt cleanup.
    """
    if not re.fullmatch(r"[!-~]{1,128}", key) or not re.fullmatch(
        r"[A-Za-z0-9._-]{1,96}", operation
    ):
        raise ValueError("Invalid idempotency key or operation")
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    if session.scalar(text("SELECT current_setting('studio.user_id', true)")) != str(actor.user_id):
        raise AccessDenied
    scope = {"actor": actor.user_id, "operation": operation, "key": key}
    # Separate statements give the waiter a fresh snapshot after the winner commits.
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
        {"scope": f"receipt:{actor.user_id}:{operation}:{key}"},
    )
    authorize(session)
    saved = session.execute(
        text("""
SELECT request_hash, response_resource_id, response_code FROM studio.command_receipts
WHERE actor_user_id=:actor AND operation=:operation AND idempotency_key=:key
"""),
        scope,
    ).one_or_none()
    if saved is not None:
        if saved.request_hash != digest:
            raise IdempotencyMismatch
        return Receipt(saved.response_resource_id, saved.response_code)
    result = effect(session)
    session.execute(
        text("""
INSERT INTO studio.command_receipts
    (actor_user_id, operation, idempotency_key, request_hash,
     response_resource_id, response_code, expires_at)
VALUES (:actor, :operation, :key, :digest, :resource, :code, :expires)
"""),
        {
            **scope,
            "digest": digest,
            "resource": result.resource_id,
            "code": result.status_code,
            "expires": expires_at,
        },
    )
    return result
