"""One protected database command clones all rows of an immutable source."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from studio.accounts.service import WebTransaction
from studio.programs import service
from studio.shared.authorization import ResourceHidden
from studio.shared.context import Actor


class Clone(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    mode: Literal["new_revision", "private_derivative"]


def clone(transaction: WebTransaction, actor: Actor, version_id: UUID, data: Clone) -> dict:
    with transaction(actor) as session:
        service._authorize(session, actor, actor.user_id, "private", "regular")
        try:
            program_id = session.scalar(
                text("SELECT studio.clone_program(:source,:mode)"),
                {"source": version_id, "mode": data.mode},
            )
        except IntegrityError as exc:
            name = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
            if name in {"uq_program_draft", "uq_program_number"}:
                raise service.StaleProgram from None
            if name in {"ck_target_source", "ck_clone_source"}:
                raise service.InvalidStructure from None
            raise
        if program_id is None:
            raise ResourceHidden
        return service._draft(session, actor, program_id)
