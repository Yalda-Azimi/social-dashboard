"""Institute and user account models."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import Role
from app.models.types import db_enum


class Institute(UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "institutes"

    name: Mapped[str] = mapped_column(String(150), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False, unique=True, index=True)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Tehran")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    users: Mapped[list["User"]] = relationship(back_populates="institute")


class User(UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "users"
    __table_args__ = (
        Index("ix_users_role_active", "role", "is_active"),
        Index("ix_users_full_name", "full_name"),
    )

    institute_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("institutes.id", ondelete="RESTRICT"), nullable=False
    )
    username: Mapped[str] = mapped_column(String(60), nullable=False, unique=True, index=True)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(30))
    role: Mapped[Role] = mapped_column(db_enum(Role), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locale: Mapped[str] = mapped_column(String(5), nullable=False, default="en")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    institute: Mapped[Institute] = relationship(back_populates="users")
    consultant_profile: Mapped["ConsultantProfile | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan", foreign_keys="ConsultantProfile.user_id"
    )
    student_profile: Mapped["StudentProfile | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan", foreign_keys="StudentProfile.user_id"
    )
    parent_profile: Mapped["ParentProfile | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan", foreign_keys="ParentProfile.user_id"
    )
    notifications: Mapped[list["Notification"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", foreign_keys="Notification.user_id"
    )
    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", foreign_keys="RefreshToken.user_id"
    )
    parent_links: Mapped[list["ParentStudentLink"]] = relationship(
        back_populates="student",
        cascade="all, delete-orphan",
        foreign_keys="ParentStudentLink.student_id",
    )

