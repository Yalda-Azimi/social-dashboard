"""Weekly reporting analytics.

Missing reports are represented as ``None`` values with an explicit status —
never coerced to zero study minutes.
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.core.time import date_range, local_date, now_utc, week_bounds
from app.models import StudyReport, User
from app.repositories import reports as report_repo
from app.services import serializers, settings_service


def week_context(
    db: Session,
    *,
    week_of: date | None = None,
    week_start_date: date | None = None,
) -> dict:
    tz = settings_service.reporting_timezone(db)
    wsd = settings_service.week_start_day(db)
    today = local_date(now_utc(), tz)
    if week_start_date is not None:
        start = week_start_date
    else:
        start = week_bounds(week_of or today, wsd)[0]
    end = start + timedelta(days=6)
    return {
        "week_start": start,
        "week_end": end,
        "timezone": tz,
        "week_start_day": wsd,
        "today": today,
        "days": date_range(start, end),
    }


def _days_payload(
    start: date,
    end: date,
    today: date,
    reports_by_date: dict[date, StudyReport],
) -> list[dict]:
    days = []
    for day in date_range(start, end):
        report = reports_by_date.get(day)
        if report is not None:
            status = "submitted"
        elif day > today:
            status = "upcoming"
        else:
            status = "missing"
        days.append(
            {
                "date": day,
                "weekday": day.weekday(),
                "status": status,
                "report_id": report.id if report else None,
                "study_minutes": report.study_minutes if report else None,
                "multiple_choice_count": report.multiple_choice_count if report else None,
                "descriptive_count": report.descriptive_count if report else None,
                "submitted_at": report.submitted_at if report else None,
            }
        )
    return days


def _summary(days: list[dict]) -> dict:
    submitted = [day for day in days if day["status"] == "submitted"]
    missing = [day for day in days if day["status"] == "missing"]
    study_minutes = sum(day["study_minutes"] or 0 for day in submitted)
    return {
        "study_minutes": study_minutes,
        "multiple_choice_count": sum(day["multiple_choice_count"] or 0 for day in submitted),
        "descriptive_count": sum(day["descriptive_count"] or 0 for day in submitted),
        "submitted_count": len(submitted),
        "missing_count": len(missing),
        "expected_count": len(submitted) + len(missing),
        "average_minutes_per_submitted_day": (
            round(study_minutes / len(submitted), 1) if submitted else None
        ),
    }


def _reports_map(reports: list[StudyReport]) -> dict[date, StudyReport]:
    return {report.report_date: report for report in reports}


def mask_weekly_visibility(payload: dict, visibility: dict[str, bool]) -> dict:
    """Blank metrics a parent is not allowed to see.

    Submission status, counts of submitted/missing days and report existence stay
    visible; only the metrics toggled off by the consultant are removed.
    """
    show_minutes = bool(visibility.get("study_minutes", True))
    show_tests = bool(visibility.get("test_counts", True))
    if not show_minutes:
        for day in payload.get("days", []):
            day["study_minutes"] = None
        summary = payload.get("summary")
        if summary is not None:
            summary["study_minutes"] = None
            summary["average_minutes_per_submitted_day"] = None
        for point in payload.get("trend", []):
            point["study_minutes"] = None
    if not show_tests:
        for day in payload.get("days", []):
            day["multiple_choice_count"] = None
            day["descriptive_count"] = None
        summary = payload.get("summary")
        if summary is not None:
            summary["multiple_choice_count"] = None
            summary["descriptive_count"] = None
        for point in payload.get("trend", []):
            point["multiple_choice_count"] = None
            point["descriptive_count"] = None
    return payload


def student_weekly(
    db: Session,
    student: User,
    *,
    week_of: date | None = None,
    week_start_date: date | None = None,
) -> dict:
    context = week_context(db, week_of=week_of, week_start_date=week_start_date)
    reports = report_repo.reports_between(
        db, [student.id], context["week_start"], context["week_end"]
    )
    reports_by_date = _reports_map(reports)
    days = _days_payload(
        context["week_start"], context["week_end"], context["today"], reports_by_date
    )
    return {
        "student": serializers.user_brief(student),
        "week_start": context["week_start"],
        "week_end": context["week_end"],
        "timezone": context["timezone"],
        "week_start_day": context["week_start_day"],
        "days": days,
        "summary": _summary(days),
        "trend": [
            {
                "date": day["date"],
                "study_minutes": day["study_minutes"],
                "multiple_choice_count": day["multiple_choice_count"],
                "descriptive_count": day["descriptive_count"],
                "has_report": day["status"] == "submitted",
            }
            for day in days
        ],
        "missing_report_dates": [
            day["date"] for day in days if day["status"] == "missing"
        ],
    }


def weekly_matrix(
    db: Session,
    students: list[User],
    *,
    week_of: date | None = None,
    week_start_date: date | None = None,
) -> dict:
    context = week_context(db, week_of=week_of, week_start_date=week_start_date)
    student_ids = [student.id for student in students]
    reports = report_repo.reports_between(
        db, student_ids, context["week_start"], context["week_end"]
    )
    by_student: dict[uuid.UUID, list[StudyReport]] = {student_id: [] for student_id in student_ids}
    for report in reports:
        by_student.setdefault(report.student_id, []).append(report)

    rows = []
    all_days: list[dict] = []
    for student in students:
        days = _days_payload(
            context["week_start"],
            context["week_end"],
            context["today"],
            _reports_map(by_student.get(student.id, [])),
        )
        all_days.extend(days)
        rows.append(
            {
                "student": serializers.user_brief(student),
                "grade_level": student.student_profile.grade_level
                if student.student_profile
                else None,
                "days": days,
                "summary": _summary(days),
            }
        )

    totals = _summary(all_days)
    totals["expected_count"] = sum(row["summary"]["expected_count"] for row in rows)
    return {
        "week_start": context["week_start"],
        "week_end": context["week_end"],
        "timezone": context["timezone"],
        "week_start_day": context["week_start_day"],
        "days": context["days"],
        "rows": rows,
        "totals": totals,
    }


def daily_status(db: Session, students: list[User], report_date: date) -> list[dict]:
    student_ids = [student.id for student in students]
    reports = report_repo.reports_on_date(db, report_date, student_ids)
    by_student = {report.student_id: report for report in reports}
    rows = []
    for student in students:
        report = by_student.get(student.id)
        rows.append(
            {
                "student": serializers.user_brief(student),
                "grade_level": student.student_profile.grade_level
                if student.student_profile
                else None,
                "status": "submitted" if report else "missing",
                "report_id": report.id if report else None,
                "submitted_at": report.submitted_at if report else None,
                "study_minutes": report.study_minutes if report else None,
                "multiple_choice_count": report.multiple_choice_count if report else None,
                "descriptive_count": report.descriptive_count if report else None,
            }
        )
    return sorted(rows, key=lambda row: (row["status"] != "submitted", row["student"]["full_name"]))


def parent_overview(
    db: Session,
    student: User,
    *,
    week_of: date | None = None,
    week_start_date: date | None = None,
    recent_limit: int = 5,
    apply_visibility: bool = True,
) -> dict:
    from app.models import StudentProfile

    profile = db.get(StudentProfile, student.id)
    consultant_id = profile.consultant_id if profile else None
    visibility = settings_service.effective_parent_visibility(db, consultant_id)
    weekly = student_weekly(
        db, student, week_of=week_of, week_start_date=week_start_date
    )
    if apply_visibility:
        mask_weekly_visibility(weekly, visibility)
    context = week_context(db)
    today = context["today"]
    reports, _ = report_repo.reports_for_student(
        db, student.id, limit=recent_limit
    )
    return {
        "student": serializers.user_brief(student),
        "today": today,
        "timezone": weekly["timezone"],
        "today_report_submitted": any(
            day["date"] == today and day["status"] == "submitted"
            for day in weekly["days"]
        ),
        "week_start": weekly["week_start"],
        "week_end": weekly["week_end"],
        "weekly_summary": weekly["summary"],
        "days": weekly["days"],
        "recent_reports": [
            serializers.parent_report_payload(db, report, visibility=visibility)
            for report in reports
        ],
        "trend": weekly["trend"],
        "upcoming_appointment": None,
        "details_visibility": visibility,
    }
