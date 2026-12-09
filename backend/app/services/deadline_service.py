"""Report-deadline enforcement helpers and missing-report detection.

Business rule (default): a daily study report for reporting day D can be
submitted/edited until 03:00:00 Asia/Tehran on day D+1. At the deadline the
previous day's window closes and missing-report notifications are generated.

The scheduler calls ``run_deadline_cycle``; it is idempotent and safe to run
after downtime (catch-up).
"""
from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import ensure_utc, get_zone, local_date, now_utc
from app.models import (
    AuditLog,
    Notification,
    NotificationType,
    Role,
    StudentProfile,
    StudyReport,
    User,
)
from app.services import notification_service, settings_service
from app.services.audit_service import record_audit

logger = logging.getLogger("edubridge.deadline")

# How many past days to consider during startup catch-up.
CATCHUP_DAYS = 14
LAST_PROCESSED_KEY = "missing_report_job_last_processed_report_date"


def _reporting_tz(db: Session) -> str:
    return settings_service.reporting_timezone(db)


def _deadline_hour_minute(db: Session) -> tuple[int, int]:
    hour = int(settings_service.get_value(db, "report_submission_deadline_hour") or 3)
    minute = int(settings_service.get_value(db, "report_submission_deadline_minute") or 0)
    return max(0, min(23, hour)), max(0, min(59, minute))


def deadline_for_report(db: Session, report_date: date) -> datetime:
    from app.core.time import combine_local

    tz = _reporting_tz(db)
    hour, minute = _deadline_hour_minute(db)
    return combine_local(report_date + timedelta(days=1), time(hour, minute), tz)


def is_submission_open(db: Session, report_date: date, *, now: datetime | None = None) -> bool:
    current = ensure_utc(now or now_utc())
    return current < ensure_utc(deadline_for_report(db, report_date))


def _active_students(db: Session) -> list[User]:
    return list(
        db.scalars(
            select(User)
            .where(User.role == Role.STUDENT, User.is_active.is_(True))
            .order_by(User.full_name)
        )
    )


def _already_notified(db: Session, *, consultant_id, student_id, report_date: date) -> bool:
    # Dedupe by scanning recent notifications for this consultant.
    # Data contains report_date + student_id markers.
    rows = db.scalars(
        select(Notification).where(
            Notification.user_id == consultant_id,
            Notification.type == NotificationType.MISSING_REPORT_REMINDER,
        )
    ).all()
    target = report_date.isoformat()
    sid = str(student_id)
    for n in rows:
        data = n.data or {}
        if str(data.get("student_id")) == sid and str(data.get("report_date")) == target and data.get("kind") == "missing_report":
            return True
    return False


def process_missing_reports_for_date(db: Session, report_date: date, *, actor: User | None = None) -> dict:
    """Create missing-report notifications for report_date. Idempotent."""
    tz = _reporting_tz(db)
    now = ensure_utc(now_utc())
    deadline = deadline_for_report(db, report_date)
    if now < ensure_utc(deadline):
        return {"processed": False, "reason": "deadline_not_reached", "report_date": report_date.isoformat()}

    # Idempotency marker.
    last = settings_service.get_value(db, LAST_PROCESSED_KEY)
    # We still allow per-date dedupe even if marker moved ahead.
    students = _active_students(db)
    missing = []
    notified = 0
    for student in students:
        report = db.scalar(
            select(StudyReport.id).where(
                StudyReport.student_id == student.id,
                StudyReport.report_date == report_date,
            )
        )
        if report is not None:
            continue
        profile = db.get(StudentProfile, student.id)
        consultant_id = profile.consultant_id if profile else None
        missing.append({
            "student_id": str(student.id),
            "student_name": student.full_name,
            "consultant_id": str(consultant_id) if consultant_id else None,
            "report_date": report_date.isoformat(),
            "deadline_at": deadline.isoformat(),
        })
        if consultant_id is None:
            continue
        if _already_notified(db, consultant_id=consultant_id, student_id=student.id, report_date=report_date):
            continue
        notification_service.notify(
            db,
            user_id=consultant_id,
            notification_type=NotificationType.MISSING_REPORT_REMINDER,
            title="گزارش کار ارسال نشده",
            body=(
                f"دانش‌آموز {student.full_name} گزارش کار روز {report_date.isoformat()} را تا پایان مهلت ارسال نکرده است."
            ),
            data={
                "kind": "missing_report",
                "student_id": str(student.id),
                "student_name": student.full_name,
                "report_date": report_date.isoformat(),
                "deadline_at": deadline.isoformat(),
                "timezone": tz,
            },
        )
        # Also notify the student (helpful, non-sensitive).
        if not _already_notified(db, consultant_id=student.id, student_id=student.id, report_date=report_date):
            notification_service.notify(
                db,
                user_id=student.id,
                notification_type=NotificationType.MISSING_REPORT_REMINDER,
                title="مهلت ارسال گزارش کار گذشت",
                body=(
                    f"گزارش کار روز {report_date.isoformat()} تا مهلت مقرر ارسال نشد. در صورت نیاز با مشاور هماهنگ کنید."
                ),
                data={
                    "kind": "missing_report_student",
                    "student_id": str(student.id),
                    "report_date": report_date.isoformat(),
                    "deadline_at": deadline.isoformat(),
                    "timezone": tz,
                },
            )
        notified += 1

    # Record execution (audit) - one per run/date.
    existing_run = db.scalar(
        select(AuditLog.id).where(
            AuditLog.action == "report_deadline.processed",
            AuditLog.entity_type == "report_deadline",
            AuditLog.entity_id == report_date.isoformat(),
        )
    )
    if existing_run is None:
        record_audit(
            db,
            actor=actor,
            action="report_deadline.processed",
            entity_type="report_deadline",
            entity_id=report_date.isoformat(),
            details={
                "report_date": report_date.isoformat(),
                "deadline_at": deadline.isoformat(),
                "timezone": tz,
                "missing_count": len(missing),
                "notifications_created": notified,
            },
        )

    # Advance marker forward only.
    try:
        last_date = date.fromisoformat(str(last)) if last else None
    except Exception:
        last_date = None
    if last_date is None or report_date > last_date:
        from app.models import PlatformSetting, utcnow
        row = db.get(PlatformSetting, LAST_PROCESSED_KEY)
        if row is None:
            row = PlatformSetting(key=LAST_PROCESSED_KEY, value=report_date.isoformat(), description="Last missing-report deadline date processed.")
            db.add(row)
        else:
            row.value = report_date.isoformat()
            row.updated_at = utcnow()
    db.commit()
    logger.info("Missing-report deadline processed for %s: missing=%s notified=%s", report_date, len(missing), notified)
    return {
        "processed": True,
        "report_date": report_date.isoformat(),
        "deadline_at": deadline.isoformat(),
        "missing_count": len(missing),
        "notifications_created": notified,
        "missing": missing,
    }


def run_deadline_cycle(db: Session, *, now: datetime | None = None) -> list[dict]:
    """Process all due report dates (catch-up)."""
    current = now or now_utc()
    tz = _reporting_tz(db)
    today_local = local_date(current, tz)
    # The report day whose deadline may have passed is yesterday (deadline today 03:00),
    # but also catch up older days.
    results = []
    for delta in range(CATCHUP_DAYS, 0, -1):
        report_date = today_local - timedelta(days=delta)
        # only process if deadline passed
        deadline = deadline_for_report(db, report_date)
        if ensure_utc(current) < ensure_utc(deadline):
            continue
        # skip if already fully processed marker is past this date AND audit exists
        last = settings_service.get_value(db, LAST_PROCESSED_KEY)
        try:
            last_date = date.fromisoformat(str(last)) if last else None
        except Exception:
            last_date = None
        audit_exists = db.scalar(
            select(AuditLog.id).where(
                AuditLog.action == "report_deadline.processed",
                AuditLog.entity_type == "report_deadline",
                AuditLog.entity_id == report_date.isoformat(),
            )
        )
        if audit_exists is not None and last_date is not None and last_date >= report_date:
            continue
        results.append(process_missing_reports_for_date(db, report_date))
    return results


def next_deadline_after(db: Session, *, now: datetime | None = None) -> datetime:
    """Next 03:00 (configured) in reporting timezone after now."""
    from app.core.time import combine_local

    current = now or now_utc()
    tz = _reporting_tz(db)
    hour, minute = _deadline_hour_minute(db)
    local_now = ensure_utc(current).astimezone(get_zone(tz))
    candidate_day = local_now.date()
    candidate = combine_local(candidate_day, time(hour, minute), tz)
    if ensure_utc(candidate) <= ensure_utc(current):
        candidate = combine_local(candidate_day + timedelta(days=1), time(hour, minute), tz)
    return candidate
