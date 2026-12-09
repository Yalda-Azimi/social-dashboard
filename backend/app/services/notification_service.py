"""Extensible notification service.

The MVP persists in-app notifications.  Delivery channels (push/email/SMS) are
intentionally separate from creation, so they can be added without touching
business services.
"""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AppointmentStatus,
    Notification,
    NotificationPreference,
    NotificationType,
    User,
    utcnow,
)

_APPOINTMENT_TYPES = {
    NotificationType.APPOINTMENT_CREATED,
    NotificationType.APPOINTMENT_CONFIRMED,
    NotificationType.APPOINTMENT_CANCELLED,
    NotificationType.APPOINTMENT_CHANGE_REQUESTED,
    NotificationType.APPOINTMENT_RESCHEDULED,
}
_REPORT_TYPES = {
    NotificationType.STUDY_REPORT_SUBMITTED,
    NotificationType.MISSING_REPORT_REMINDER,
}
_CONTACT_TYPES = {
    NotificationType.PARENT_CONTACT_REQUEST,
    NotificationType.CONTACT_REQUEST_UPDATE,
}


def get_or_create_preferences(db: Session, user_id: uuid.UUID) -> NotificationPreference:
    preference = db.scalar(
        select(NotificationPreference).where(NotificationPreference.user_id == user_id)
    )
    if preference is None:
        preference = NotificationPreference(user_id=user_id)
        db.add(preference)
        db.flush()
    return preference


def _allowed(preference: NotificationPreference, notification_type: NotificationType) -> bool:
    if not preference.in_app_enabled:
        return False
    if notification_type in _APPOINTMENT_TYPES:
        return preference.appointment_updates
    if notification_type in _REPORT_TYPES:
        return preference.report_updates
    if notification_type in _CONTACT_TYPES:
        return preference.parent_requests
    return True


def notify(
    db: Session,
    *,
    user_id: uuid.UUID,
    notification_type: NotificationType,
    title: str,
    body: str,
    data: dict | None = None,
) -> Notification | None:
    preference = get_or_create_preferences(db, user_id)
    if not _allowed(preference, notification_type):
        return None
    notification = Notification(
        user_id=user_id,
        type=notification_type,
        title=title,
        body=body,
        data=data or {},
    )
    db.add(notification)
    db.flush()
    return notification


def notify_many(
    db: Session,
    user_ids: list[uuid.UUID],
    *,
    notification_type: NotificationType,
    title: str,
    body: str,
    data: dict | None = None,
) -> list[Notification]:
    items = []
    for user_id in set(user_ids):
        notification = notify(
            db,
            user_id=user_id,
            notification_type=notification_type,
            title=title,
            body=body,
            data=data,
        )
        if notification:
            items.append(notification)
    return items


def notify_parents_of_student(
    db: Session,
    student_id: uuid.UUID,
    *,
    notification_type: NotificationType,
    title: str,
    body: str,
    data: dict | None = None,
) -> None:
    from app.models import ParentStudentLink

    parent_ids = db.scalars(
        select(ParentStudentLink.parent_id).where(ParentStudentLink.student_id == student_id)
    ).all()
    notify_many(
        db,
        list(parent_ids),
        notification_type=notification_type,
        title=title,
        body=body,
        data=data,
    )


def mark_read(db: Session, user: User, notification_id: uuid.UUID) -> Notification | None:
    notification = db.get(Notification, notification_id)
    if notification is None or notification.user_id != user.id:
        return None
    if not notification.is_read:
        notification.is_read = True
        notification.read_at = utcnow()
        db.commit()
    return notification


def mark_all_read(db: Session, user: User) -> int:
    items = db.scalars(
        select(Notification).where(Notification.user_id == user.id, Notification.is_read.is_(False))
    ).all()
    now = utcnow()
    for item in items:
        item.is_read = True
        item.read_at = now
    db.commit()
    return len(items)


def reminder_candidates(db: Session, student_ids: list[uuid.UUID]) -> None:
    """Placeholder hook for a future scheduled reminder worker.

    The interface exists so a cron/queue can generate missing-report reminders
    without changing the notification model.  The MVP exposes submission status
    directly in the dashboards.
    """
    return None


__all__ = [
    "AppointmentStatus",
    "get_or_create_preferences",
    "mark_all_read",
    "mark_read",
    "notify",
    "notify_many",
    "notify_parents_of_student",
    "reminder_candidates",
]
