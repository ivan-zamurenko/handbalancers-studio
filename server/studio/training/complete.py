"""Complete only the revision whose set log the member has confirmed."""

from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from studio.accounts.service import WebTransaction
from studio.billing.lifecycle import current_access
from studio.shared.authorization import AccessDenied, ResourceHidden, SubscriptionRequired
from studio.shared.context import Actor
from studio.shared.idempotency import Receipt, execute_once
from studio.training import reports


class Completion(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)
    expected_revision: int = Field(ge=1, le=2147483647)
    completion_kind: Literal["partial", "full"]
    reason: str | None = Field(default=None, min_length=1, max_length=500, pattern=r"^[^\x00]+$")


class Conflict(Exception):
    """Refresh the composition of this workout."""


class TimeConfirmationRequired(Exception):
    """Resolve the gap with the existing clock command before completing."""


def finish_session(
    session: Session, actor: Actor, sid: UUID, body: Completion, key: str, *, enabled: bool
) -> dict:
    if not enabled:
        raise AccessDenied

    def authorize(db: Session) -> None:
        if not db.scalar(
            text("""
            SELECT h.id FROM studio.training_sessions h
            JOIN studio.users u ON u.id=h.user_id AND u.is_active AND u.role='member'
            WHERE h.id=:sid AND h.user_id=:member AND h.source='guided'
        """),
            {"sid": sid, "member": actor.user_id},
        ):
            raise ResourceHidden
        access = current_access(db, actor, ready=frozenset({"training_write"}))
        if "training_write" not in access.rights.capabilities:
            raise SubscriptionRequired

    def effect(db: Session) -> Receipt:
        result = db.scalar(
            text(
                "SELECT studio.complete_session(:sid,:expected_revision,:completion_kind,:reason)"
            ),
            dict(body.model_dump(), sid=sid),
        )
        if not result:
            raise ResourceHidden
        if result.get("error") == "unpaid":
            raise SubscriptionRequired
        if result.get("error") == "time_confirmation_required":
            raise TimeConfirmationRequired
        if "id" not in result:
            raise Conflict
        return Receipt(UUID(result["id"]), 200)

    receipt = execute_once(
        session,
        actor,
        operation="training.complete",
        key=key,
        payload=dict(body.model_dump(), session_id=str(sid)),
        authorize=authorize,
        effect=effect,
        expires_at=datetime.now(UTC) + timedelta(days=7),
    )
    return reports.load(session, actor, sid, receipt.resource_id)


def finish(
    transaction: WebTransaction,
    actor: Actor,
    sid: UUID,
    body: Completion,
    key: str,
    *,
    enabled: bool,
) -> dict:
    with transaction(actor) as session:
        return finish_session(session, actor, sid, body, key, enabled=enabled)
