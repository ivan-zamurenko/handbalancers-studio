"""Minimal product profile; managed Auth metadata is reference-only."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    SmallInteger,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from studio.db import Base

# A cross-schema FK needs a target Column, but auth must never enter product
# metadata/create_all/autogenerate. Supabase owns this table and its full schema.
_auth_users = Table("users", MetaData(), Column("id", Uuid, primary_key=True), schema="auth")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("auth_user_id", name="uq_users_auth_user_id"),
        CheckConstraint("role IN ('member', 'coach')", name="ck_users_role"),
        CheckConstraint("locale IN ('uk', 'en')", name="ck_users_locale"),
        CheckConstraint("row_version > 0", name="ck_users_row_version"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    auth_user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey(_auth_users.c.id, name="fk_users_auth_user_id"), nullable=False
    )
    display_name: Mapped[str | None] = mapped_column(Text)
    first_name: Mapped[str | None] = mapped_column(Text)
    last_name: Mapped[str | None] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'member'"))
    locale: Mapped[str] = mapped_column(Text, nullable=False)
    timezone: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))


class AuditEvent(Base):
    """Operator-written history; no runtime role can read or write it."""

    __tablename__ = "audit_events"
    __table_args__ = (
        CheckConstraint("actor_type IN ('human', 'system')", name="ck_audit_actor_type"),
        CheckConstraint("length(actor) BETWEEN 1 AND 100", name="ck_audit_actor"),
        CheckConstraint("action ~ '^[a-z_]{1,64}$'", name="ck_audit_action"),
        {"schema": "studio_private"},
    )

    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("clock_timestamp()")
    )
    actor_type: Mapped[str] = mapped_column(Text, nullable=False)
    actor: Mapped[str] = mapped_column(Text, nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    subject_user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id), nullable=False, index=True)


class UserPreferences(Base):
    __tablename__ = "user_preferences"
    __table_args__ = (
        CheckConstraint(
            "theme_preference IN ('auto', 'light', 'dark')", name="ck_preferences_theme"
        ),
        CheckConstraint("revision > 0", name="ck_preferences_revision"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id), primary_key=True)
    theme_preference: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'auto'")
    )
    revision: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class OnboardingProfile(Base):
    """Self-reported questionnaire; never an objective assessment or readiness."""

    __tablename__ = "onboarding_profiles"

    user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id), primary_key=True)
    goal_codes: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    self_reported_level: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    session_minutes: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    weekdays: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger), nullable=False)
    time_of_day: Mapped[str | None] = mapped_column(Text)
    birth_year: Mapped[int | None] = mapped_column(SmallInteger)
    height_cm: Mapped[int | None] = mapped_column(SmallInteger)
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))


class CoachMemberAccess(Base):
    __tablename__ = "coach_member_access"
    __table_args__ = (
        CheckConstraint("coach_user_id <> user_id", name="ck_access_distinct"),
        CheckConstraint("source = 'operator'", name="ck_access_source"),
        CheckConstraint(
            "isfinite(granted_at) AND ((status = 'active' AND revoked_at IS NULL) OR "
            "(status = 'revoked' AND revoked_at IS NOT NULL AND "
            "isfinite(revoked_at)))",
            name="ck_access_period",
        ),
        Index(
            "uq_current_coach_member",
            "coach_user_id",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    coach_user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id))
    user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id))
    status: Mapped[str] = mapped_column(Text, server_default=text("'active'"))
    source: Mapped[str] = mapped_column(Text)
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
