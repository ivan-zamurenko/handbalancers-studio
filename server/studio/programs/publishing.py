"""Atomically publish a complete program, retaining the pinned exercise versions."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from studio.accounts.service import WebTransaction
from studio.programs.models import ProgramVersion
from studio.programs.service import InvalidStructure, StaleProgram, authorize_version
from studio.shared.authorization import ResourceHidden
from studio.shared.context import Actor
from studio.shared.idempotency import Receipt, execute_once


class PublishDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    expected_revision: int = Field(ge=1, le=2147483646)


def publish(
    transaction: WebTransaction, actor: Actor, version_id: UUID, data: PublishDraft, key: str
) -> dict:
    def authorize(db: Session) -> None:
        authorize_version(db, actor, version_id)

    def publish_once(db: Session) -> Receipt:
        result = db.scalar(
            text("SELECT studio.publish_program_version(:version, :revision)"),
            {"version": version_id, "revision": data.expected_revision},
        )
        # Authorization may have changed while waiting for the draft.
        authorize(db)
        if result == "invalid":
            raise InvalidStructure
        if result != "published":
            raise StaleProgram
        return Receipt(version_id, 201)

    with transaction(actor) as session:
        receipt = execute_once(
            session,
            actor,
            operation="program.publish",
            key=key,
            payload={"version_id": str(version_id), "expected_revision": data.expected_revision},
            authorize=authorize,
            effect=publish_once,
            expires_at=datetime.now(UTC) + timedelta(days=1),
        )
        saved = (
            session.execute(
                select(
                    ProgramVersion.id.label("version_id"),
                    ProgramVersion.row_version.label("revision"),
                    ProgramVersion.publication_state,
                ).where(
                    ProgramVersion.id == version_id,
                    ProgramVersion.id == receipt.resource_id,
                    ProgramVersion.publication_state == "published",
                )
            )
            .mappings()
            .one_or_none()
        )
        if saved is None:
            raise ResourceHidden
        return dict(saved)
