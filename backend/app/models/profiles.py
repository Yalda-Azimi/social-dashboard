"""Role-specific profile models and parent/student relationships."""
from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class ConsultantProfile(TimestampMixin):
    __tablename__ = "consultant_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False, default="Educational Consultant")
    bio: Mapped[str | None] = mapped_column(Text)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Tehran")
    appointment_duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    interval_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    # NULL means "inherit the platform setting".
    parent_can_view_notes: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    parent_can_view_subjects: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    parent_can_view_study_minutes: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    parent_can_view_test_counts: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    parent_can_view_appointments: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    minimum_booking_lead_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15)

    user: Mapped["User"] = relationship(back_populates="consultant_profile", foreign_keys=[user_id])


class StudentProfile(TimestampMixin):
    __tablename__ = "student_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    consultant_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    grade_level: Mapped[str | None] = mapped_column(String(60))
    school: Mapped[str | None] = mapped_column(String(150))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    enrollment_date: Mapped[date | None] = mapped_column(Date)
    notes_private: Mapped[str | None] = mapped_column(Text)

    user: Mapped["User"] = relationship(back_populates="student_profile", foreign_keys=[user_id])
    consultant: Mapped["User | None"] = relationship(foreign_keys=[consultant_id])
    parent_links: Mapped[list["ParentStudentLink"]] = relationship(
        primaryjoin="StudentProfile.user_id == ParentStudentLink.student_id",
        foreign_keys="ParentStudentLink.student_id",
        viewonly=True,
    )


class ParentProfile(TimestampMixin):
    __tablename__ = "parent_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    occupation: Mapped[str | None] = mapped_column(String(120))
    alternate_phone: Mapped[str | None] = mapped_column(String(30))

    user: Mapped["User"] = relationship(back_populates="parent_profile", foreign_keys=[user_id])
    student_links: Mapped[list["ParentStudentLink"]] = relationship(
        primaryjoin="ParentProfile.user_id == ParentStudentLink.parent_id",
        foreign_keys="ParentStudentLink.parent_id",
        viewonly=True,
    )


class ParentStudentLink(UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "parent_student_links"
    __table_args__ = (
        UniqueConstraint("parent_id", "student_id", name="uq_parent_student_link"),
        CheckConstraint("parent_id <> student_id", name="parent_student_distinct"),
    )

    parent_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    relationship_label: Mapped[str] = mapped_column(String(40), nullable=False, default="Guardian")
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    parent: Mapped["User"] = relationship(foreign_keys=[parent_id])
    student: Mapped["User"] = relationship(foreign_keys=[student_id], back_populates="parent_links")

