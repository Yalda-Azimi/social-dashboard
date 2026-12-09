"""Daily study report business logic and edit rules."""
from __future__ import annotations

import uuid
from datetime import datetime, time, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.time import combine_local, ensure_utc, get_zone, local_date, now_utc
from app.models import Role, StudentProfile, StudyReport, StudyReportSubject, User, utcnow
from app.repositories import reports as report_repo
from app.services import notification_service, serializers, settings_service
from app.services.audit_service import record_audit

MAX_BACKFILL_DAYS = 365
NON_SAME_DAY_EDIT_DAYS = 7


def _reporting_tz(db: Session) -> str:
    return settings_service.reporting_timezone(db)


def _today(db: Session):
    return local_date(now_utc(), _reporting_tz(db))


def _deadline_for_report(db: Session, report_date):
    """Submission deadline for report_date: next calendar day at configured local time.

    Default: 03:00 Asia/Tehran on the day after report_date.
    """
    tz = _reporting_tz(db)
    hour = int(settings_service.get_value(db, "report_submission_deadline_hour") or 3)
    minute = int(settings_service.get_value(db, "report_submission_deadline_minute") or 0)
    hour = max(0, min(23, hour))
    minute = max(0, min(59, minute))
    deadline_local_day = report_date + timedelta(days=1)
    return combine_local(deadline_local_day, time(hour, minute), tz)


def _assert_before_deadline(db: Session, report_date, *, actor: User, action: str) -> None:
    # Admin/consultant manual corrections are handled by dedicated flows (audited).
    if actor.role in (Role.ADMIN, Role.CONSULTANT):
        return
    deadline = _deadline_for_report(db, report_date)
    if ensure_utc(now_utc()) >= ensure_utc(deadline):
        raise ConflictError(
            "The submission deadline for this report has passed.",
            code="report_deadline_passed",
            details={
                "report_date": report_date.isoformat(),
                "deadline_at": deadline.isoformat(),
                "timezone": _reporting_tz(db),
            },
        )


def reporting_day_status(db: Session, report_date):
    """Return deadline metadata for a report date."""
    deadline = _deadline_for_report(db, report_date)
    now = ensure_utc(now_utc())
    return {
        "report_date": report_date,
        "deadline_at": deadline,
        "timezone": _reporting_tz(db),
        "is_open": now < ensure_utc(deadline),
    }


def _replace_subjects(db: Session, report: StudyReport, subjects) -> None:
    report.subjects.clear()
    db.flush()
    for subject in subjects:
        report.subjects.append(
            StudyReportSubject(subject_name=subject.subject_name, minutes=subject.minutes)
        )


def _subject_payload(payload) -> list[dict]:
    return [subject.model_dump() for subject in payload.subjects]


def create_report(
    db: Session,
    *,
    student: User,
    payload,
    request=None,
) -> StudyReport:
    if student.role != Role.STUDENT:
        raise ForbiddenError("Only students can submit study reports.")
    today = _today(db)
    if payload.report_date > today:
        raise ValidationError("A report cannot be submitted for a future date.", code="future_report")
    if payload.report_date < today - timedelta(days=MAX_BACKFILL_DAYS):
        raise ValidationError("Reports older than one year cannot be submitted.", code="report_too_old")
    _assert_before_deadline(db, payload.report_date, actor=student, action="create")
    if report_repo.get_for_student_date(db, student.id, payload.report_date):
        raise ConflictError(
            "A report already exists for this date. Edit the existing report instead.",
            code="duplicate_report",
        )

    profile = db.get(StudentProfile, student.id)
    report = StudyReport(
        student_id=student.id,
        consultant_id=profile.consultant_id if profile else None,
        report_date=payload.report_date,
        study_minutes=payload.study_minutes,
        multiple_choice_count=payload.multiple_choice_count,
        descriptive_count=payload.descriptive_count,
        notes=(payload.notes.strip() if payload.notes else None),
        submitted_at=utcnow(),
    )
    for subject in payload.subjects:
        report.subjects.append(
            StudyReportSubject(subject_name=subject.subject_name, minutes=subject.minutes)
        )
    db.add(report)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise ConflictError("A report already exists for this date.", code="duplicate_report")

    if report.consultant_id:
        notification_service.notify(
            db,
            user_id=report.consultant_id,
            notification_type=notification_service.NotificationType.STUDY_REPORT_SUBMITTED,
            title="گزارش مطالعه ثبت شد",
            body=f"{student.full_name} گزارش مطالعهٔ {report.report_date.isoformat()} را ثبت کرد.",
            data={"report_id": str(report.id), "student_id": str(student.id)},
        )
        missing_details = []
        if not report.subjects:
            missing_details.append("جزئیات درس‌ها")
        if not (report.notes and report.notes.strip()):
            missing_details.append("یادداشت/توضیح")
        if missing_details:
            notification_service.notify(
                db,
                user_id=report.consultant_id,
                notification_type=notification_service.NotificationType.MISSING_REPORT_REMINDER,
                title="جزئیات گزارش ناقص است",
                body=(
                    f"{student.full_name} گزارش {report.report_date.isoformat()} را بدون "
                    + " و ".join(missing_details)
                    + " ثبت کرده است. بهتر است پیگیری کنید."
                ),
                data={
                    "report_id": str(report.id),
                    "student_id": str(student.id),
                    "missing_details": missing_details,
                    "kind": "report_missing_details",
                },
            )
            notification_service.notify(
                db,
                user_id=student.id,
                notification_type=notification_service.NotificationType.MISSING_REPORT_REMINDER,
                title="جزئیات گزارش را کامل کنید",
                body=(
                    f"گزارش {report.report_date.isoformat()} ثبت شد، اما "
                    + " و ".join(missing_details)
                    + " ندارد. با تکمیل جزئیات، مشاور می‌تواند دقیق‌تر راهنمایی کند."
                ),
                data={
                    "report_id": str(report.id),
                    "student_id": str(student.id),
                    "missing_details": missing_details,
                    "kind": "report_missing_details",
                },
            )
    record_audit(
        db,
        actor=student,
        action="study_report.created",
        entity_type="study_report",
        entity_id=report.id,
        details={"report_date": report.report_date.isoformat()},
        request=request,
    )
    db.commit()
    return report_repo.get_report(db, report.id) or report


def _assert_editable(db: Session, report: StudyReport, actor: User) -> None:
    if actor.role != Role.STUDENT or report.student_id != actor.id:
        raise ForbiddenError("Only the student who submitted a report can edit it.")
    # Business rule: normal students cannot submit/modify after the 03:00 AM
    # next-day deadline (reporting timezone). Backend is source of truth.
    _assert_before_deadline(db, report.report_date, actor=actor, action="update")
    today = _today(db)
    same_day_only = bool(settings_service.get_value(db, "report_edit_same_day_only"))
    if same_day_only and report.report_date != today:
        raise ConflictError(
            "Reports can only be edited on the day they were submitted.",
            code="edit_window_closed",
        )
    if not same_day_only and report.report_date < today - timedelta(days=NON_SAME_DAY_EDIT_DAYS):
        raise ConflictError(
            f"Reports can only be edited within {NON_SAME_DAY_EDIT_DAYS} days.",
            code="edit_window_closed",
        )


def update_report(
    db: Session,
    *,
    report: StudyReport,
    actor: User,
    payload,
    request=None,
) -> StudyReport:
    _assert_editable(db, report, actor)
    if payload.report_date != report.report_date:
        raise ValidationError("The report date cannot be changed. Submit a separate report.")
    report.study_minutes = payload.study_minutes
    report.multiple_choice_count = payload.multiple_choice_count
    report.descriptive_count = payload.descriptive_count
    report.notes = payload.notes.strip() if payload.notes else None
    _replace_subjects(db, report, payload.subjects)
    record_audit(
        db,
        actor=actor,
        action="study_report.updated",
        entity_type="study_report",
        entity_id=report.id,
        request=request,
    )
    db.commit()
    return report_repo.get_report(db, report.id) or report


def set_consultant_notes(
    db: Session,
    *,
    report: StudyReport,
    actor: User,
    notes: str | None,
    request=None,
) -> StudyReport:
    if actor.role == Role.CONSULTANT and report.consultant_id != actor.id:
        raise ForbiddenError("This report belongs to another consultant's student.")
    if actor.role not in (Role.CONSULTANT, Role.ADMIN):
        raise ForbiddenError("Only consultants can add private notes.")
    report.consultant_private_notes = notes.strip() if notes else None
    record_audit(
        db,
        actor=actor,
        action="study_report.private_notes_updated",
        entity_type="study_report",
        entity_id=report.id,
        request=request,
    )
    db.commit()
    return report


def get_report_or_404(db: Session, report_id: uuid.UUID) -> StudyReport:
    report = report_repo.get_report(db, report_id)
    if report is None:
        raise NotFoundError("Study report not found.")
    return report


def can_staff_access_student(actor: User, student_id: uuid.UUID, db: Session) -> bool:
    if actor.role == Role.ADMIN:
        return True
    if actor.role != Role.CONSULTANT:
        return False
    profile = db.get(StudentProfile, student_id)
    return profile is not None and profile.consultant_id == actor.id
