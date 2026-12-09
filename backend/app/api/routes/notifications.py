"""Persistent in-app notification endpoints."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_consultant_or_admin
from app.core.errors import NotFoundError
from app.core.time import local_date, now_utc
from app.models import NotificationType, Role, User
from app.repositories import notifications as notification_repo
from app.repositories import reports as report_repo
from app.repositories import users as user_repo
from app.schemas.common import Message
from app.schemas.communication import NotificationListResponse, UnreadCount
from app.services import notification_service, serializers, settings_service

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=NotificationListResponse, summary="List notifications")
def list_notifications(
    unread_only: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    notification_type: NotificationType | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items, total, unread = notification_repo.list_for_user(
        db, user.id, unread_only=unread_only, page=page, page_size=page_size
    )
    if notification_type:
        items = [item for item in items if item.type == notification_type]
    return {
        "items": [serializers.notification_payload(item) for item in items],
        "total": total,
        "unread_count": unread,
    }


@router.get("/unread-count", response_model=UnreadCount, summary="Unread notification count")
def unread_count(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"unread_count": notification_repo.unread_count(db, user.id)}


@router.post("/{notification_id}/read", response_model=Message, summary="Mark one notification read")
def mark_read(
    notification_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notification = notification_service.mark_read(db, user, notification_id)
    if notification is None:
        raise NotFoundError("Notification not found.")
    return {"message": "Marked as read."}


@router.post("/read-all", response_model=Message, summary="Mark all notifications read")
def mark_all_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    count = notification_service.mark_all_read(db, user)
    return {"message": f"Marked {count} notifications as read."}


@router.post(
    "/remind-missing-reports",
    response_model=Message,
    summary="Remind assigned students who missed today's report",
)
def remind_missing_reports(
    user: User = Depends(require_consultant_or_admin),
    db: Session = Depends(get_db),
):
    tz = settings_service.reporting_timezone(db)
    today = local_date(now_utc(), tz)
    if user.role == Role.ADMIN:
        students = user_repo.all_students(db)
    else:
        students = [s for s in user_repo.list_students_for_consultant(db, user.id) if s.is_active]
    student_ids = [s.id for s in students]
    reports = report_repo.reports_on_date(db, today, student_ids)
    submitted = {r.student_id for r in reports}
    missing = [s for s in students if s.id not in submitted]
    sent = 0
    for student in missing:
        notification = notification_service.notify(
            db,
            user_id=student.id,
            notification_type=NotificationType.MISSING_REPORT_REMINDER,
            title="یادآوری ثبت گزارش امروز",
            body=(
                f"سلام {student.full_name}، گزارش مطالعهٔ امروز ({today.isoformat()}) هنوز ثبت نشده است. "
                "لطفاً گزارش امروز را ثبت کنید تا مشاور بتواند بهتر راهنمایی‌تان کند."
            ),
            data={"report_date": today.isoformat(), "student_id": str(student.id), "kind": "daily_missing_report"},
        )
        if notification:
            sent += 1
    db.commit()
    return {"message": f"Sent {sent} reminders for {len(missing)} missing students."}
