"""Private coach drafts, independent from published exercise versions."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Text, UniqueConstraint, Uuid, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from studio.accounts.models import User
from studio.catalog.demonstrations import DemoApproval
from studio.db import Base


class Category(Base):
    __tablename__ = "categories"
    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    code: Mapped[str] = mapped_column(Text, unique=True)
    names: Mapped[dict[str, str]] = mapped_column(JSONB)
    sort_order: Mapped[int] = mapped_column(Integer)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Exercise(Base):
    __tablename__ = "exercises"
    __table_args__ = (Index("ix_exercises_creator", "created_by_user_id"),)
    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    created_by_user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id))
    draft_tracking_kind: Mapped[str] = mapped_column(Text)
    draft_demo_url: Mapped[str | None] = mapped_column(Text)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    row_version: Mapped[int] = mapped_column(Integer, server_default=text("1"))


class ExerciseTranslation(Base):
    __tablename__ = "exercise_translations"
    exercise_id: Mapped[UUID] = mapped_column(ForeignKey(Exercise.id), primary_key=True)
    locale: Mapped[str] = mapped_column(Text, primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    instructions: Mapped[str] = mapped_column(Text)
    coaching_cues: Mapped[str | None] = mapped_column(Text)


class ExerciseCategory(Base):
    __tablename__ = "exercise_categories"
    __table_args__ = (Index("ix_exercise_categories_category", "category_id"),)
    exercise_id: Mapped[UUID] = mapped_column(ForeignKey(Exercise.id), primary_key=True)
    category_id: Mapped[UUID] = mapped_column(ForeignKey(Category.id), primary_key=True)


class ExerciseVersion(Base):
    __tablename__ = "exercise_versions"
    __table_args__ = (
        UniqueConstraint("exercise_id", "version_number", name="uq_exercise_number"),
        UniqueConstraint("exercise_id", "source_revision", name="uq_exercise_source"),
        UniqueConstraint("id", "exercise_id", name="uq_exercise_anchor"),
    )
    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    exercise_id: Mapped[UUID] = mapped_column(ForeignKey(Exercise.id))
    source_revision: Mapped[int] = mapped_column(Integer)
    version_number: Mapped[int] = mapped_column(Integer)
    tracking_kind: Mapped[str] = mapped_column(Text)
    translations_snapshot: Mapped[list[dict[str, str | None]]] = mapped_column(JSONB)
    category_codes: Mapped[list[str]] = mapped_column(ARRAY(Text))
    demo_approval_id: Mapped[UUID | None] = mapped_column(ForeignKey(DemoApproval.id))
    demo_url: Mapped[str | None] = mapped_column(Text)
    metadata_schema_version: Mapped[int] = mapped_column(Integer)
    planning_metadata: Mapped[dict[str, object]] = mapped_column(JSONB)
    published_by_user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id))
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
