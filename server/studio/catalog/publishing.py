"""Publish a single immutable version while holding the same root lock as edits."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import insert, select
from sqlalchemy.orm import Session
from studio.accounts.service import WebTransaction
from studio.catalog import planning_metadata, service
from studio.catalog.models import Exercise, ExerciseVersion
from studio.shared.authorization import ResourceHidden, require_coach
from studio.shared.context import Actor
from studio.shared.idempotency import Receipt, execute_once


class PublishDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    expected_revision: int = Field(ge=1, le=2147483647)


class IncompleteDraft(Exception):
    pass


def _snapshot(session: Session, actor: Actor, exercise_id: UUID, revision: int) -> Receipt:
    draft = service._draft(session, actor, exercise_id)
    if draft["revision"] != revision:
        raise service.StaleDraft
    try:
        # Revalidate stored data. Legacy/incomplete drafts never yield partial versions.
        service.CreateDraft.model_validate(
            {k: draft[k] for k in ("tracking_kind", "translations", "category_codes")}
        )
    except ValidationError:
        raise IncompleteDraft from None
    latest = session.execute(
        select(ExerciseVersion.version_number, ExerciseVersion.source_revision)
        .where(ExerciseVersion.exercise_id == exercise_id)
        .order_by(ExerciseVersion.version_number.desc())
        .limit(1)
    ).one_or_none()
    if latest and latest.source_revision == revision:
        raise service.StaleDraft
    version_id = session.execute(
        insert(ExerciseVersion)
        .values(
            exercise_id=exercise_id,
            source_revision=revision,
            version_number=latest.version_number + 1 if latest else 1,
            tracking_kind=draft["tracking_kind"],
            translations_snapshot=draft["translations"],
            category_codes=draft["category_codes"],
            metadata_schema_version=planning_metadata.SCHEMA_VERSION,
            planning_metadata=planning_metadata.snapshot(draft["tracking_kind"]).model_dump(
                mode="json", exclude_defaults=True
            ),
            published_by_user_id=actor.user_id,
        )
        .returning(ExerciseVersion.id)
    ).scalar_one()
    return Receipt(version_id, 201)


def publish(
    transaction: WebTransaction, actor: Actor, exercise_id: UUID, data: PublishDraft, key: str
) -> dict:
    def authorize(session: Session) -> None:
        require_coach(session, actor)
        current = session.scalar(
            select(Exercise.id)
            .where(
                Exercise.id == exercise_id,
                Exercise.created_by_user_id == actor.user_id,
                Exercise.archived_at.is_(None),
            )
            .with_for_update()
        )
        if current is None:
            raise ResourceHidden

    with transaction(actor) as session:
        receipt = execute_once(
            session,
            actor,
            operation="exercise.publish",
            key=key,
            payload={"exercise_id": str(exercise_id), "expected_revision": data.expected_revision},
            authorize=authorize,
            effect=lambda db: _snapshot(db, actor, exercise_id, data.expected_revision),
            expires_at=datetime.now(UTC) + timedelta(days=1),
        )
        version = (
            session.execute(
                select(
                    ExerciseVersion.id, ExerciseVersion.exercise_id, ExerciseVersion.version_number
                ).where(
                    ExerciseVersion.id == receipt.resource_id,
                    ExerciseVersion.exercise_id == exercise_id,
                )
            )
            .mappings()
            .one_or_none()
        )
        if version is None:
            raise ResourceHidden
        return dict(version)
