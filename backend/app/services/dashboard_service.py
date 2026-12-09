"""Compose role-specific dashboards from real database records."""
from __future__ import annotations

import uuid
from datetime import date, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ForbiddenError
from app.core.time import combine_local, date_range, local_date, now_utc
from app.models import (
    Appointment,
    AppointmentStatus,
    ConsultantProfile,
    ContactRequestStatus,
    ParentStudentLink,
    Role,
    StudentProfile,
    StudyReport,
    User,
)
from app.repositories import contacts as contact_repo
from app.repositories import notifications as notification_repo
from app.repositories import reports as report_repo
from app.repositories import scheduling as scheduling_repo
from app.repositories import users as user_repo
from app.services import admin_service, analytics_service, serializers, settings_service


def _active_students(db: Session, consultant_id: uuid.UUID) -> list[User]:
    return [
        student
        for student in user_repo.list_students_for_consultant(db, consultant_id)
        if student.is_active
    ]


def consultant_dashboard(db: Session, consultant: User) -> dict:
    from app.services import deadline_service

    profile = db.get(ConsultantProfile, consultant.id)
    tz = profile.timezone if profile else settings_service.reporting_timezone(db)
    report_tz = settings_service.reporting_timezone(db)
    today = local_date(now_utc(), report_tz)
    local_day = local_date(now_utc(), tz)
    day_start = combine_local(local_day, time(0, 0), tz)
    day_end = day_start + timedelta(days=1)

    students = _active_students(db, consultant.id)
    student_ids = [student.id for student in students]
    today_appointments, _ = scheduling_repo.list_appointments(
        db,
        consultant_id=consultant.id,
        start=day_start,
        end=day_end,
        page=1,
        page_size=100,
    )
    today_appointments = [
        appointment
        for appointment in today_appointments
        if appointment.status != AppointmentStatus.CANCELLED
    ]
    upcoming = scheduling_repo.upcoming_for_consultant(db, consultant.id, now_utc(), limit=8)
    pending_changes = scheduling_repo.pending_change_requests(db, consultant.id)
    report_rows = analytics_service.daily_status(db, students, today)
    recent_contacts = contact_repo.recent_for_consultant(db, consultant.id, limit=5)
    contact_counts = contact_repo.counts_by_status(db, consultant_id=consultant.id)
    weekly = analytics_service.weekly_matrix(db, students)
    today_submitted = report_repo.count_on_date(db, today, student_ids)

    missing_rows = [row for row in report_rows if row.get("status") == "missing"]
    pending_contacts = contact_repo.list_requests(
        db, consultant_id=consultant.id, status=None, page=1, page_size=50
    )[0]
    new_contact_requests = [c for c in pending_contacts if c.status == ContactRequestStatus.NEW]

    return {
        "today": today,
        "timezone": tz,
        "consultant_name": consultant.full_name,
        "consultant_title": profile.title if profile else "مشاور تحصیلی",
        "total_students": len(students),
        "today_appointments_count": len(today_appointments),
        "upcoming_appointments_count": len(
            scheduling_repo.upcoming_for_consultant(db, consultant.id, now_utc(), limit=100)
        ),
        "pending_change_requests_count": len(pending_changes),
        "today_submitted_reports": today_submitted,
        "today_missing_reports": max(0, len(students) - today_submitted),
        "new_contact_requests": contact_counts.get(ContactRequestStatus.NEW.value, 0),
        "report_deadline": {
            "report_date": today.isoformat(),
            "deadline_at": deadline_service.deadline_for_report(db, today).isoformat(),
            "timezone": report_tz,
            "is_open": deadline_service.is_submission_open(db, today),
        },
        "today_appointments": [
            serializers.appointment_payload(db, appointment, viewer=consultant)
            for appointment in today_appointments
        ],
        "upcoming_appointments": [
            serializers.appointment_payload(db, appointment, viewer=consultant)
            for appointment in upcoming
        ],
        "pending_appointment_changes": [
            serializers.change_request_payload(db, change, include_appointment=True)
            for change in pending_changes
        ],
        "report_status": report_rows,
        "missing_reports": missing_rows,
        "recent_contact_requests": [
            serializers.contact_request_payload(contact) for contact in recent_contacts
        ],
        "new_contact_request_items": [
            serializers.contact_request_payload(contact) for contact in new_contact_requests[:8]
        ],
        "weekly": weekly,
    }


def _student_stats(db: Session, student: User) -> dict:
    tz = settings_service.reporting_timezone(db)
    today = local_date(now_utc(), tz)
    today_report = report_repo.get_for_student_date(db, student.id, today)
    weekly = analytics_service.student_weekly(db, student)
    recent_reports, _ = report_repo.reports_for_student(db, student.id, limit=5)
    reports, _ = report_repo.reports_for_student(
        db, student.id, start=today - timedelta(days=60), limit=120
    )
    submitted_dates = {report.report_date for report in reports}
    streak = 0
    cursor = today
    while cursor in submitted_dates:
        streak += 1
        cursor -= timedelta(days=1)
    summary = weekly["summary"]
    return {
        "today": today,
        "timezone": tz,
        "today_report_submitted": today_report is not None,
        "today_report": serializers.study_report_payload(db, today_report, viewer=student)
        if today_report
        else None,
        "week_start": weekly["week_start"],
        "week_end": weekly["week_end"],
        "weekly_minutes": summary["study_minutes"],
        "weekly_tests": summary["multiple_choice_count"],
        "weekly_descriptive": summary["descriptive_count"],
        "weekly_submitted_count": summary["submitted_count"],
        "weekly_missing_count": summary["missing_count"],
        "recent_reports": [
            serializers.study_report_payload(db, report, viewer=student)
            for report in recent_reports
        ],
        "streak_days": streak,
    }, weekly


def student_dashboard(db: Session, student: User) -> dict:
    stats, weekly = _student_stats(db, student)
    next_appointment = scheduling_repo.upcoming_for_student(db, student.id, now_utc(), limit=5)
    recent_notifications = notification_repo.recent_for_user(db, student.id, limit=5)
    return {
        "stats": stats,
        "next_appointment": serializers.appointment_payload(db, next_appointment[0], viewer=student)
        if next_appointment
        else None,
        "upcoming_appointments": [
            serializers.appointment_payload(db, appointment, viewer=student)
            for appointment in next_appointment
        ],
        "unread_notifications": notification_repo.unread_count(db, student.id),
        "recent_notifications": [
            serializers.notification_payload(notification)
            for notification in recent_notifications
        ],
        "weekly": weekly,
    }


def parent_dashboard(
    db: Session, parent: User, *, student_id: uuid.UUID | None = None
) -> dict:
    children = user_repo.children_of_parent(db, parent.id)
    if not children:
        return {
            "children": [],
            "selected_student": None,
            "academic_overview": None,
            "upcoming_appointment": None,
            "contact_requests": [
                serializers.contact_request_payload(item, include_internal=False)
                for item in contact_repo.list_requests(
                    db, parent_id=parent.id, page_size=5
                )[0]
            ],
            "open_requests_count": 0,
            "unread_notifications": notification_repo.unread_count(db, parent.id),
            "recent_reports": [],
            "trend": [],
        }
    selected_id = student_id or children[0][0].id
    selected = next((item for item in children if item[0].id == selected_id), None)
    if selected is None:
        raise ForbiddenError("This student is not linked to your account.")
    student, _link = selected

    overview = analytics_service.parent_overview(db, student)
    show_appointments = bool(
        overview.get("details_visibility", {}).get("appointments", True)
    )
    upcoming = (
        scheduling_repo.upcoming_for_student(db, student.id, now_utc(), limit=1)
        if show_appointments
        else []
    )
    contact_items, _ = contact_repo.list_requests(
        db, parent_id=parent.id, page_size=5
    )
    counts = contact_repo.counts_by_status(db, parent_id=parent.id)
    open_count = (
        counts.get(ContactRequestStatus.NEW.value, 0)
        + counts.get(ContactRequestStatus.ACKNOWLEDGED.value, 0)
        + counts.get(ContactRequestStatus.IN_PROGRESS.value, 0)
    )
    return {
        "children": [
            serializers.child_summary_payload(child, link) for child, link in children
        ],
        "selected_student": serializers.user_brief(student),
        "academic_overview": overview,
        "upcoming_appointment": serializers.appointment_payload(db, upcoming[0], viewer=parent)
        if upcoming
        else None,
        "contact_requests": [
            serializers.contact_request_payload(item, include_internal=False)
            for item in contact_items
        ],
        "open_requests_count": open_count,
        "unread_notifications": notification_repo.unread_count(db, parent.id),
        "recent_reports": overview["recent_reports"],
        "trend": overview["trend"],
    }


def admin_dashboard(db: Session, admin: User) -> dict:
    stats = admin_service.statistics(db)
    counts = contact_repo.counts_by_status(db)
    stats["new_contact_requests"] = counts.get(ContactRequestStatus.NEW.value, 0)
    recent_users, _ = user_repo.list_users(db, page=1, page_size=6)
    audits = admin_service.audit_entries(db, limit=10)
    tz = settings_service.reporting_timezone(db)
    today = local_date(now_utc(), tz)
    days = date_range(today - timedelta(days=6), today)
    appointment_rows = db.execute(
        select(func.date(Appointment.starts_at), func.count(Appointment.id))
        .where(Appointment.starts_at >= combine_local(days[0], time(0, 0), tz))
        .group_by(func.date(Appointment.starts_at))
    ).all()
    appointment_map = {str(row[0]): row[1] for row in appointment_rows}
    report_rows = db.execute(
        select(StudyReport.report_date, func.count(StudyReport.id))
        .where(StudyReport.report_date >= days[0])
        .group_by(StudyReport.report_date)
    ).all()
    report_map = {str(row[0]): row[1] for row in report_rows}
    users_by_role = {
        role.value: user_repo.count_by_role(db, role) for role in Role
    }
    active_by_role = {
        role.value: user_repo.count_by_role(db, role, active=True) for role in Role
    }
    return {
        "stats": stats,
        "users_by_role": users_by_role,
        "active_by_role": active_by_role,
        "recent_users": [serializers.admin_user_payload(db, user) for user in recent_users],
        "recent_audit": [
            {
                "id": entry.id,
                "actor_id": entry.actor_id,
                "actor_name": entry.actor.full_name if entry.actor else None,
                "action": entry.action,
                "entity_type": entry.entity_type,
                "entity_id": entry.entity_id,
                "details": entry.details,
                "created_at": entry.created_at,
            }
            for entry in audits
        ],
        "appointments_last_7_days": [
            {"date": day.isoformat(), "count": appointment_map.get(day.isoformat(), 0)}
            for day in days
        ],
        "reports_last_7_days": [
            {"date": day.isoformat(), "count": report_map.get(day.isoformat(), 0)}
            for day in days
        ],
    }
