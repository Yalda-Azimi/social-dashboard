"""Study analytics and weekly reporting endpoints."""
from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_consultant_or_admin, require_student
from app.core.errors import ForbiddenError, ValidationError
from app.models import Role, User
from app.schemas.study import (
    DailyReportDashboard,
    StudentWeeklyOut,
    WeeklyMatrixOut,
)
from app.services import access_service, analytics_service

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get(
    "/me/weekly",
    response_model=StudentWeeklyOut,
    summary="Weekly study statistics for the current student",
)
def my_weekly(
    week_of: date | None = None,
    week_start: date | None = None,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return analytics_service.student_weekly(
        db, user, week_of=week_of, week_start_date=week_start
    )


@router.get(
    "/students/{student_id}/weekly",
    response_model=StudentWeeklyOut,
    summary="Weekly study statistics for a student",
)
def student_weekly(
    student_id: uuid.UUID,
    week_of: date | None = None,
    week_start: date | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    student = access_service.assert_student_access(db, user, student_id)
    return analytics_service.student_weekly(
        db, student, week_of=week_of, week_start_date=week_start
    )


@router.get(
    "/weekly-matrix",
    response_model=WeeklyMatrixOut,
    summary="Weekly report matrix for all accessible students",
)
def weekly_matrix(
    week_of: date | None = None,
    week_start: date | None = None,
    consultant_id: uuid.UUID | None = None,
    user: User = Depends(require_consultant_or_admin),
    db: Session = Depends(get_db),
):
    if user.role == Role.CONSULTANT:
        students = access_service.accessible_students(db, user)
    else:
        students = access_service.accessible_students(db, user, consultant_id=consultant_id)
    return analytics_service.weekly_matrix(
        db, students, week_of=week_of, week_start_date=week_start
    )


@router.get(
    "/daily-status",
    response_model=DailyReportDashboard,
    summary="Daily submission status for all accessible students",
)
def daily_status(
    report_date: date | None = None,
    consultant_id: uuid.UUID | None = None,
    user: User = Depends(require_consultant_or_admin),
    db: Session = Depends(get_db),
):
    students = access_service.accessible_students(
        db, user, consultant_id=consultant_id if user.role == Role.ADMIN else None
    )
    if user.role == Role.CONSULTANT:
        students = [student for student in students if student.is_active]
    from app.core.time import local_date, now_utc
    from app.services import settings_service

    target = report_date or local_date(
        now_utc(), settings_service.reporting_timezone(db)
    )
    rows = analytics_service.daily_status(db, students, target)
    submitted = sum(1 for row in rows if row["status"] == "submitted")
    return {
        "report_date": target,
        "timezone": settings_service.reporting_timezone(db),
        "total_students": len(rows),
        "submitted_count": submitted,
        "missing_count": len(rows) - submitted,
        "rows": rows,
    }


@router.get(
    "/students/{student_id}/overview",
    response_model=dict,
    summary="Parent-facing academic overview (visibility filtered)",
)
def student_overview(
    student_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role not in (Role.PARENT, Role.CONSULTANT, Role.ADMIN):
        raise ForbiddenError("This overview is only available to parents and staff.")
    student = access_service.assert_student_access(db, user, student_id)
    return analytics_service.parent_overview(
        db, student, apply_visibility=user.role == Role.PARENT
    )
