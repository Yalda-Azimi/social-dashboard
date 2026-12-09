"""Parent portal: linked children and permitted academic information."""
from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_parent
from app.models import Role, StudentProfile, User
from app.repositories import reports as report_repo
from app.repositories import users as user_repo
from app.schemas.study import ParentReportListResponse, StudentWeeklyOut
from app.schemas.users import ChildSummary
from app.services import access_service, analytics_service, serializers, settings_service

router = APIRouter(prefix="/parents", tags=["Parents"])


@router.get("/children", response_model=list[ChildSummary], summary="List linked children")
def list_children(user: User = Depends(require_parent), db: Session = Depends(get_db)):
    return [
        serializers.child_summary_payload(child, link)
        for child, link in user_repo.children_of_parent(db, user.id)
    ]


@router.get(
    "/children/{child_id}/reports",
    response_model=ParentReportListResponse,
    summary="List permitted study reports for a linked child",
)
def child_reports(
    child_id: uuid.UUID,
    start: date | None = None,
    end: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    user: User = Depends(require_parent),
    db: Session = Depends(get_db),
):
    student = access_service.assert_student_access(db, user, child_id)
    profile = db.get(StudentProfile, child_id)
    visibility = settings_service.effective_parent_visibility(
        db, profile.consultant_id if profile else None
    )
    items, total = report_repo.reports_for_student(
        db, child_id, start=start, end=end, limit=page_size, offset=(page - 1) * page_size
    )
    return {
        "items": [
            serializers.parent_report_payload(db, item, visibility=visibility)
            for item in items
        ],
        "total": total,
    }


@router.get(
    "/children/{child_id}/weekly",
    response_model=StudentWeeklyOut,
    summary="Weekly study statistics for a linked child",
)
def child_weekly(
    child_id: uuid.UUID,
    week_of: date | None = None,
    week_start: date | None = None,
    user: User = Depends(require_parent),
    db: Session = Depends(get_db),
):
    student = access_service.assert_student_access(db, user, child_id)
    profile = db.get(StudentProfile, child_id)
    visibility = settings_service.effective_parent_visibility(
        db, profile.consultant_id if profile else None
    )
    weekly = analytics_service.student_weekly(
        db, student, week_of=week_of, week_start_date=week_start
    )
    return analytics_service.mask_weekly_visibility(weekly, visibility)
