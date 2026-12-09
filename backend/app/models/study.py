"""Daily study reports and subject breakdowns."""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class StudyReport(UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "study_reports"
    __table_args__ = (
        UniqueConstraint("student_id", "report_date", name="uq_study_report_student_date"),
        CheckConstraint("study_minutes >= 0 AND study_minutes <= 1440", name="study_minutes_range"),
        CheckConstraint("multiple_choice_count >= 0", name="mc_count_non_negative"),
        CheckConstraint("descriptive_count >= 0", name="descriptive_count_non_negative"),
        Index("ix_study_reports_date", "report_date"),
        Index("ix_study_reports_student_date", "student_id", "report_date"),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    consultant_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    report_date: Mapped[date] = mapped_column(Date, nullable=False)
    study_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    multiple_choice_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    descriptive_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    notes: Mapped[str | None] = mapped_column(Text)
    consultant_private_notes: Mapped[str | None] = mapped_column(Text)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    student: Mapped["User"] = relationship(foreign_keys=[student_id])
    subjects: Mapped[list["StudyReportSubject"]] = relationship(
        back_populates="report", cascade="all, delete-orphan", order_by="StudyReportSubject.subject_name"
    )


class StudyReportSubject(UUIDPrimaryKeyMixin):
    __tablename__ = "study_report_subjects"
    __table_args__ = (
        UniqueConstraint("report_id", "subject_name", name="uq_report_subject"),
        CheckConstraint("minutes >= 0 AND minutes <= 1440", name="subject_minutes_range"),
    )

    report_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("study_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_name: Mapped[str] = mapped_column(String(80), nullable=False)
    minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    report: Mapped[StudyReport] = relationship(back_populates="subjects")


from app.models.user import User  # noqa: E402,F401
