"""Parent contact requests, in-app notifications and refresh tokens."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from app.models.enums import ContactCategory, ContactRequestStatus, NotificationType
from app.models.types import db_enum


class ParentContactRequest(UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "parent_contact_requests"
    __table_args__ = (
        Index("ix_contact_requests_consultant_status", "consultant_id", "status"),
        Index("ix_contact_requests_parent", "parent_id", "created_at"),
    )

    parent_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    student_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    consultant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    category: Mapped[ContactCategory] = mapped_column(db_enum(ContactCategory), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    contact_phone: Mapped[str] = mapped_column(String(30), nullable=False)
    preferred_contact_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    preferred_time_note: Mapped[str | None] = mapped_column(String(200))
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="normal")
    follow_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    internal_notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ContactRequestStatus] = mapped_column(
        db_enum(ContactRequestStatus), nullable=False, default=ContactRequestStatus.NEW
    )
    outcome_notes: Mapped[str | None] = mapped_column(Text)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    contact_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    parent: Mapped["User"] = relationship(foreign_keys=[parent_id])
    student: Mapped["User | None"] = relationship(foreign_keys=[student_id])
    consultant: Mapped["User"] = relationship(foreign_keys=[consultant_id])


class Notification(UUIDPrimaryKeyMixin):
    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_user_created", "user_id", "created_at"),
        Index("ix_notifications_user_unread", "user_id", "is_read"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    type: Mapped[NotificationType] = mapped_column(db_enum(NotificationType), nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    data: Mapped[dict | None] = mapped_column(JSON, default=dict)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )

    user: Mapped["User"] = relationship(back_populates="notifications", foreign_keys=[user_id])


class NotificationPreference(UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "notification_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    in_app_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    appointment_updates: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    report_updates: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    parent_requests: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    email_updates: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    user: Mapped["User"] = relationship(foreign_keys=[user_id])


class RefreshToken(UUIDPrimaryKeyMixin):
    __tablename__ = "refresh_tokens"
    __table_args__ = (Index("ix_refresh_tokens_user", "user_id", "expires_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replaced_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("refresh_tokens.id", ondelete="SET NULL")
    )
    user_agent: Mapped[str | None] = mapped_column(String(255))
    ip_address: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    user: Mapped["User"] = relationship(back_populates="refresh_tokens", foreign_keys=[user_id])


from app.models.user import User  # noqa: E402,F401
