"""Program identity and version lock, shared by member and coach authoring."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Text, UniqueConstraint, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from studio.accounts.models import User
from studio.db import Base


class Program(Base):
    __tablename__ = "programs"
    __table_args__ = (Index("ix_programs_owner", "owner_user_id"),)
    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    owner_user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id))
    title: Mapped[str] = mapped_column(Text)
    visibility: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class ProgramVersion(Base):
    __tablename__ = "program_versions"
    __table_args__ = (
        UniqueConstraint("program_id", "version_number", name="uq_program_number"),
        Index(
            "uq_program_draft",
            "program_id",
            unique=True,
            postgresql_where=text("publication_state='draft'"),
        ),
    )
    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    program_id: Mapped[UUID] = mapped_column(ForeignKey(Program.id))
    version_number: Mapped[int] = mapped_column(Integer)
    publication_state: Mapped[str] = mapped_column(Text, server_default=text("'draft'"))
    translations_snapshot: Mapped[dict[str, object]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb")
    )
    schema_version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    row_version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    created_by_user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id))
    created_actor_type: Mapped[str] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_by_user_id: Mapped[UUID | None] = mapped_column(ForeignKey(User.id))
    source_program_version_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("studio.program_versions.id")
    )
