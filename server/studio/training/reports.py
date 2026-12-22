"""Member-facing exercise facts from one specific, immutable report version."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKeyConstraint,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column

from studio.db import Base
from studio.shared.authorization import ResourceHidden
from studio.shared.context import Actor
from studio.training.models import TrainingSession


class TrainingReport(Base):
    __tablename__ = "training_reports"
    __table_args__ = (
        ForeignKeyConstraint(
            ["training_session_id", "user_id"],
            [TrainingSession.id, TrainingSession.user_id],
            name="fk_report_owner",
        ),
        UniqueConstraint("training_session_id", "version_number", name="uq_report_version"),
        UniqueConstraint(
            "training_session_id",
            "source_data_revision",
            "algorithm_version",
            name="uq_report_origin",
        ),
    )
    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    training_session_id: Mapped[UUID] = mapped_column(Uuid)
    user_id: Mapped[UUID] = mapped_column(Uuid)
    source_data_revision: Mapped[int] = mapped_column(Integer)
    version_number: Mapped[int] = mapped_column(Integer)
    algorithm_version: Mapped[int] = mapped_column(Integer)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completion_kind: Mapped[str] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    active_ms: Mapped[int] = mapped_column(BigInteger)
    payload: Mapped[dict] = mapped_column(JSONB)


def load(session: Session, actor: Actor, sid: UUID, report_id: UUID) -> dict:
    result = (
        session.execute(
            text("""
        SELECT r.id AS report_id,r.training_session_id AS session_id,r.version_number,
            r.algorithm_version,r.source_data_revision,r.completed_at,r.completion_kind,
            r.active_ms,r.payload,h.status,h.row_version AS revision
        FROM studio.training_reports r JOIN studio.training_sessions h
            ON h.id=r.training_session_id AND h.user_id=r.user_id
        WHERE r.id=:id AND r.training_session_id=:sid AND r.user_id=:member AND h.status='completed'
    """),
            {"id": report_id, "sid": sid, "member": actor.user_id},
        )
        .mappings()
        .one_or_none()
    )
    if not result:
        raise ResourceHidden
    fields = dict(result)
    payload = fields.pop("payload")
    return {
        **fields,
        "technique_status": payload["technique_status"],
        "counts": payload["counts"],
        "sets": payload["sets"],
    }
