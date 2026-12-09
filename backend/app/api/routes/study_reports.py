"""Daily study reports."""
from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, status as http_status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_consultant_or_admin, require_student
from app.core.errors import ForbiddenError
from app.core.rate_limit import rate_limit
from app.models import Role, User
from app.repositories import reports as report_repo
from app.schemas.study import (
    PrivateNotesUpdate,
    StudyReportCreate,
    StudyReportListResponse,
    StudyReportOut,
    StudyReportUpdate,
)
from app.services import access_service, deadline_service, report_service, serializers

router = APIRouter(prefix="/study-reports", tags=["Study reports"])


def _report_or_404(db: Session, report_id: uuid.UUID):
    return report_service.get_report_or_404(db, report_id)


def _assert_report_access(db: Session, report, user: User) -> None:
    if user.role == Role.ADMIN:
        return
    if user.role == Role.CONSULTANT and report.consultant_id == user.id:
        return
    if user.role == Role.STUDENT and report.student_id == user.id:
        return
    raise ForbiddenError("You do not have access to this study report.")


@router.post(
    "",
    response_model=StudyReportOut,
    status_code=http_status.HTTP_201_CREATED,
    summary="Submit today's study report",
    dependencies=[Depends(rate_limit("report_submit", 20))],
)
def submit_report(
    payload: StudyReportCreate,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    report = report_service.create_report(db, student=user, payload=payload)
    return serializers.study_report_payload(db, report, viewer=user)


@router.get(
    "/me/status",
    summary="Current student's reporting deadline/status metadata",
)
def my_report_status(
    report_date: date | None = None,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    day = report_date or report_service._today(db)
    status = report_service.reporting_day_status(db, day)
    return {
        "report_date": status["report_date"].isoformat(),
        "deadline_at": status["deadline_at"].isoformat(),
        "timezone": status["timezone"],
        "is_open": status["is_open"],
    }


@router.get(
    "/me",
    response_model=StudyReportListResponse,
    summary="List the current student's reports",
)
def my_reports(
    start: date | None = None,
    end: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    items, total = report_repo.reports_for_student(
        db, user.id, start=start, end=end, limit=page_size, offset=(page - 1) * page_size
    )
    return {
        "items": [serializers.study_report_payload(db, item, viewer=user) for item in items],
        "total": total,
    }


@router.get(
    "/student/{student_id}",
    response_model=StudyReportListResponse,
    summary="List a student's reports (consultant/admin)",
)
def student_reports(
    student_id: uuid.UUID,
    start: date | None = None,
    end: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    user: User = Depends(require_consultant_or_admin),
    db: Session = Depends(get_db),
):
    access_service.assert_student_access(db, user, student_id)
    items, total = report_repo.reports_for_student(
        db, student_id, start=start, end=end, limit=page_size, offset=(page - 1) * page_size
    )
    return {
        "items": [serializers.study_report_payload(db, item, viewer=user) for item in items],
        "total": total,
    }


@router.get("/{report_id}", response_model=StudyReportOut, summary="Get a study report")
def get_report(
    report_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = _report_or_404(db, report_id)
    _assert_report_access(db, report, user)
    return serializers.study_report_payload(db, report, viewer=user)


@router.put("/{report_id}", response_model=StudyReportOut, summary="Edit a study report")
def update_report(
    report_id: uuid.UUID,
    payload: StudyReportUpdate,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    report = _report_or_404(db, report_id)
    updated = report_service.update_report(db, report=report, actor=user, payload=payload)
    return serializers.study_report_payload(db, updated, viewer=user)


@router.patch(
    "/{report_id}/private-notes",
    response_model=StudyReportOut,
    summary="Add consultant-private notes to a report",
)
def update_private_notes(
    report_id: uuid.UUID,
    payload: PrivateNotesUpdate,
    user: User = Depends(require_consultant_or_admin),
    db: Session = Depends(get_db),
):
    report = _report_or_404(db, report_id)
    updated = report_service.set_consultant_notes(
        db, report=report, actor=user, notes=payload.notes
    )
    return serializers.study_report_payload(db, updated, viewer=user)
