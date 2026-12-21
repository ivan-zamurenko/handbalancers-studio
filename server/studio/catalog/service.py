"""Serialize all draft edits on the exercise row and keep child writes atomic."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session
from studio.accounts.service import WebTransaction
from studio.catalog.models import (
    Category,
    Exercise,
    ExerciseCategory,
    ExerciseTranslation,
    ExerciseVersion,
)
from studio.catalog.schemas import TrackingKind
from studio.shared.authorization import ResourceHidden, require_coach
from studio.shared.context import Actor
from studio.shared.idempotency import Receipt, execute_once

Code = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]


class DraftInput(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        strict=True,
        hide_input_in_errors=True,
        str_max_length=8000,
    )

    @model_validator(mode="after")
    def valid_text(self) -> Self:
        if any(isinstance(v, str) and "\x00" in v for v in self.__dict__.values()):
            raise ValueError("Invalid text")
        return self


class Translation(DraftInput):
    locale: Literal["uk", "en"]
    title: str = Field(min_length=1, max_length=240)
    instructions: str = Field(min_length=1, max_length=8000)
    coaching_cues: str | None = Field(default=None, min_length=1, max_length=2000)


Translations = Annotated[list[Translation], Field(min_length=2, max_length=2)]
Codes = Annotated[list[Code], Field(max_length=32)]


class Changes(DraftInput):
    tracking_kind: TrackingKind | None = None
    translations: Translations | None = None
    category_codes: Codes | None = None
    demo_url: str | None = Field(
        default=None,
        pattern=r"^https://(?:youtu\.be/|(?:www\.)?youtube\.com/(?:watch\?v=|shorts/))[a-zA-Z0-9_-]{11}$",
    )

    @model_validator(mode="after")
    def validate_changes(self) -> Self:
        fields = self.model_fields_set - {"expected_revision"}
        if not fields or any(getattr(self, k) is None for k in fields if k != "demo_url"):
            raise ValueError("Provide draft fields")
        if self.translations and {item.locale for item in self.translations} != {"uk", "en"}:
            raise ValueError("Both languages are required")
        if self.category_codes and len(self.category_codes) != len(set(self.category_codes)):
            raise ValueError("Duplicate category")
        return self


class CreateDraft(Changes):
    tracking_kind: TrackingKind
    translations: Translations


class PatchDraft(Changes):
    expected_revision: int = Field(ge=1, le=2147483646)


class StaleDraft(Exception):
    pass


class UnknownCategory(Exception):
    pass


def _write_children(session: Session, exercise_id: UUID, data: Changes) -> None:
    if data.translations:
        # Each language may omit different optional fields. An explicit null
        # clears a cue, whereas an omitted cue survives the edit.
        for translation in data.translations:
            values = translation.model_dump(exclude_unset=True)
            stmt = pg_insert(ExerciseTranslation).values(exercise_id=exercise_id, **values)
            session.execute(
                stmt.on_conflict_do_update(
                    index_elements=["exercise_id", "locale"],
                    set_={field: stmt.excluded[field] for field in values if field != "locale"},
                )
            )
    if data.category_codes is not None:
        categories = session.scalars(
            select(Category.id).where(
                Category.code.in_(data.category_codes), Category.archived_at.is_(None)
            )
        ).all()
        if len(categories) != len(data.category_codes):
            raise UnknownCategory
        session.execute(delete(ExerciseCategory).where(ExerciseCategory.exercise_id == exercise_id))
        if categories:
            session.execute(
                insert(ExerciseCategory),
                [{"exercise_id": exercise_id, "category_id": c} for c in categories],
            )


def _draft(session: Session, actor: Actor, exercise_id: UUID) -> dict:
    # Single snapshot for the root and its collections, including concurrent GET.
    translations = (
        select(
            func.jsonb_agg(
                func.jsonb_build_object(
                    "locale",
                    ExerciseTranslation.locale,
                    "title",
                    ExerciseTranslation.title,
                    "instructions",
                    ExerciseTranslation.instructions,
                    "coaching_cues",
                    ExerciseTranslation.coaching_cues,
                )
            ).aggregate_order_by(ExerciseTranslation.locale.desc())
        )
        .where(ExerciseTranslation.exercise_id == Exercise.id)
        .scalar_subquery()
    )
    codes = (
        select(func.array_agg(Category.code).aggregate_order_by(Category.code))
        .join(ExerciseCategory, ExerciseCategory.category_id == Category.id)
        .where(ExerciseCategory.exercise_id == Exercise.id)
        .scalar_subquery()
    )
    row = (
        session.execute(
            select(
                Exercise.id,
                Exercise.row_version.label("revision"),
                Exercise.draft_tracking_kind.label("tracking_kind"),
                Exercise.draft_demo_url.label("demo_url"),
                select(ExerciseVersion.version_number)
                .where(
                    ExerciseVersion.exercise_id == Exercise.id,
                    ExerciseVersion.source_revision == Exercise.row_version,
                )
                .scalar_subquery()
                .label("published_version"),
                translations.label("translations"),
                codes.label("category_codes"),
            ).where(
                Exercise.id == exercise_id,
                Exercise.created_by_user_id == actor.user_id,
                Exercise.archived_at.is_(None),
            )
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ResourceHidden
    return {**row, "category_codes": row["category_codes"] or []}


def get_draft(transaction: WebTransaction, actor: Actor, exercise_id: UUID) -> dict:
    with transaction(actor) as session:
        require_coach(session, actor)
        return _draft(session, actor, exercise_id)


def create_draft(
    transaction: WebTransaction, actor: Actor, data: CreateDraft, key: str | None = None
) -> dict:
    def create(session: Session) -> Receipt:
        exercise_id = session.execute(
            insert(Exercise)
            .values(
                created_by_user_id=actor.user_id,
                draft_tracking_kind=data.tracking_kind,
                draft_demo_url=data.demo_url,
            )
            .returning(Exercise.id)
        ).scalar_one()
        _write_children(session, exercise_id, data)
        return Receipt(exercise_id, 201)

    with transaction(actor) as session:
        if key is None:
            require_coach(session, actor)
            receipt = create(session)
        else:
            receipt = execute_once(
                session,
                actor,
                operation="exercise.create",
                key=key,
                payload=data.model_dump(mode="json"),
                authorize=lambda db: require_coach(db, actor),
                effect=create,
                expires_at=datetime.now(UTC) + timedelta(days=1),
            )
        return _draft(session, actor, receipt.resource_id)


def patch_draft(
    transaction: WebTransaction, actor: Actor, exercise_id: UUID, data: PatchDraft
) -> dict:
    with transaction(actor) as session:
        require_coach(session, actor)
        version = session.scalar(
            select(Exercise.row_version)
            .where(
                Exercise.id == exercise_id,
                Exercise.created_by_user_id == actor.user_id,
                Exercise.archived_at.is_(None),
            )
            .with_for_update()
        )
        if version is None:
            raise ResourceHidden
        if data.expected_revision != version:
            raise StaleDraft
        change = (
            update(Exercise)
            .where(Exercise.id == exercise_id)
            .values(row_version=version + 1, updated_at=func.now())
        )
        if data.tracking_kind:
            change = change.values(draft_tracking_kind=data.tracking_kind)
        if "demo_url" in data.model_fields_set:
            change = change.values(draft_demo_url=data.demo_url)
        session.execute(change)
        _write_children(session, exercise_id, data)
        return _draft(session, actor, exercise_id)


def authorize_editor(transaction: WebTransaction, actor: Actor, exercise_id: UUID | None) -> None:
    with transaction(actor) as session:
        require_coach(session, actor)
        if (
            exercise_id is not None
            and session.scalar(
                select(Exercise.id).where(
                    Exercise.id == exercise_id,
                    Exercise.created_by_user_id == actor.user_id,
                    Exercise.archived_at.is_(None),
                )
            )
            is None
        ):
            raise ResourceHidden
