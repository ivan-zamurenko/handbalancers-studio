"""Own program identity commands. The first version is created in the same transaction."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, insert, select, update
from sqlalchemy.orm import Session
from studio.accounts.models import User
from studio.accounts.service import WebTransaction
from studio.billing.entitlements import evaluate_entitlements, load_subscription
from studio.programs.models import Program, ProgramVersion
from studio.shared.authorization import AccessDenied, ResourceHidden, SubscriptionRequired
from studio.shared.context import Actor


class Title(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, str_strip_whitespace=True, hide_input_in_errors=True
    )
    title: str = Field(min_length=1, max_length=240, pattern=r"^[^\x00]+$")


class CreateProgram(Title):
    visibility: Literal["private", "catalog"] = "private"
    kind: Literal["regular", "assessment"] = "regular"


class RenameProgram(Title):
    expected_revision: int = Field(ge=1, le=2147483646)


class StaleProgram(Exception):
    pass


def _authorize(session: Session, actor: Actor, owner: UUID, visibility: str, kind: str) -> str:
    if actor.user_id != owner:
        raise ResourceHidden
    role = session.scalar(select(User.role).where(User.id == actor.user_id, User.is_active))
    if role == "coach":
        return role
    if role != "member" or visibility != "private" or kind != "regular":
        raise AccessDenied
    # The migration's RLS policy uses this same instant, even if a renewal
    # arrives between starting the command and reading the projection.
    rights = evaluate_entitlements(
        actor=actor,
        subscription=load_subscription(session, actor),
        now=session.execute(select(func.transaction_timestamp())).scalar_one(),
        ready=frozenset({"program_builder"}),
    )
    if "program_builder" not in rights.capabilities:
        raise SubscriptionRequired
    return role


def _draft(session: Session, actor: Actor, program_id: UUID) -> dict:
    row = (
        session.execute(
            select(
                Program.id,
                Program.owner_user_id,
                Program.title,
                Program.visibility,
                Program.kind,
                ProgramVersion.id.label("version_id"),
                ProgramVersion.version_number,
                ProgramVersion.publication_state,
                ProgramVersion.row_version.label("revision"),
            )
            .join(ProgramVersion, ProgramVersion.program_id == Program.id)
            .where(
                Program.id == program_id,
                Program.owner_user_id == actor.user_id,
                Program.archived_at.is_(None),
                ProgramVersion.publication_state == "draft",
            )
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ResourceHidden
    draft = dict(row)
    _authorize(session, actor, draft.pop("owner_user_id"), draft["visibility"], draft["kind"])
    return draft


def create(transaction: WebTransaction, actor: Actor, data: CreateProgram) -> dict:
    with transaction(actor) as session:
        role = _authorize(session, actor, actor.user_id, data.visibility, data.kind)
        program_id = session.execute(
            insert(Program)
            .values(
                owner_user_id=actor.user_id,
                title=data.title,
                visibility=data.visibility,
                kind=data.kind,
            )
            .returning(Program.id)
        ).scalar_one()
        session.execute(
            insert(ProgramVersion).values(
                program_id=program_id,
                version_number=1,
                created_by_user_id=actor.user_id,
                created_actor_type=role,
            )
        )
        return _draft(session, actor, program_id)


def get(transaction: WebTransaction, actor: Actor, program_id: UUID) -> dict:
    with transaction(actor) as session:
        return _draft(session, actor, program_id)


class InvalidStructure(Exception):
    pass


def authorize_version(session: Session, actor: Actor, version_id: UUID) -> None:
    author = session.execute(
        select(Program.owner_user_id, Program.visibility, Program.kind)
        .join(ProgramVersion, ProgramVersion.program_id == Program.id)
        .where(
            ProgramVersion.id == version_id,
            Program.owner_user_id == actor.user_id,
            Program.archived_at.is_(None),
        )
    ).one_or_none()
    if author is None:
        raise ResourceHidden
    _authorize(session, actor, author.owner_user_id, author.visibility, author.kind)


def edit_version(session: Session, actor: Actor, version_id: UUID, expected_revision: int) -> int:
    """Acquire the draft lock and reserve its next revision until the command commits."""
    authorize_version(session, actor, version_id)
    revision = session.scalar(
        update(ProgramVersion)
        .where(
            ProgramVersion.id == version_id,
            ProgramVersion.publication_state == "draft",
            ProgramVersion.row_version == expected_revision,
        )
        .values(row_version=ProgramVersion.row_version + 1)
        .returning(ProgramVersion.row_version)
    )
    if revision is None:
        raise StaleProgram
    # The lock may have waited while access was revoked.
    authorize_version(session, actor, version_id)
    return revision


def rename(
    transaction: WebTransaction, actor: Actor, program_id: UUID, data: RenameProgram
) -> dict:
    with transaction(actor) as session:
        draft = _draft(session, actor, program_id)
        if data.expected_revision != draft["revision"]:
            raise StaleProgram
        edit_version(session, actor, draft["version_id"], data.expected_revision)
        result = session.scalar(
            update(Program)
            .where(
                Program.id == program_id,
                Program.owner_user_id == actor.user_id,
                Program.archived_at.is_(None),
            )
            .values(title=data.title, updated_at=func.now())
            .returning(Program.id)
        )
        if result is None:
            raise ResourceHidden
        return _draft(session, actor, program_id)
