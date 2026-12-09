"""ORM → API payload serializers that enforce visibility rules."""
from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import ensure_utc, now_utc
from app.models import (
    ACTIVE_APPOINTMENT_STATUSES,
    Appointment,
    AppointmentChangeRequest,
    AppointmentStatus,
    ChangeRequestStatus,
    ParentContactRequest,
    Role,
    StudyReport,
    User,
)
from app.repositories import scheduling as scheduling_repo
from app.repositories import users as user_repo
from app.services import settings_service


def user_brief(user: User | None) -> dict | None:
    if user is None:
        return None
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role.value,
        "phone": user.phone,
    }


def change_request_payload(
    db: Session,
    change: AppointmentChangeRequest,
    *,
    include_appointment: bool = False,
) -> dict:
    payload = {
        "id": change.id,
        "appointment_id": change.appointment_id,
        "requested_by": change.requested_by,
        "requested_by_name": change.requester.full_name if change.requester else None,
        "status": change.status,
        "previous_status": change.previous_status,
        "preferred_starts_at": change.preferred_starts_at,
        "student_note": change.student_note,
        "consultant_note": change.consultant_note,
        "created_at": change.created_at,
        "resolved_at": change.resolved_at,
        "new_appointment_id": change.new_appointment_id,
        "appointment": None,
    }
    if include_appointment and change.appointment is not None:
        payload["appointment"] = appointment_payload(
            db, change.appointment, viewer=None, include_change=False
        )
    return payload


def _can_student_act(db: Session, appointment: Appointment) -> bool:
    cutoff = int(settings_service.get_value(db, "student_cancel_cutoff_hours") or 0)
    return (
        appointment.status in (AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED)
        and ensure_utc(appointment.starts_at) - now_utc() >= timedelta(hours=cutoff)
    )


def appointment_payload(
    db: Session,
    appointment: Appointment,
    *,
    viewer: User | None,
    include_change: bool = True,
) -> dict:
    pending = (
        scheduling_repo.pending_change_request_for(db, appointment.id)
        if include_change
        else None
    )
    can_cancel = False
    can_change = False
    if viewer is not None:
        is_manager = viewer.role == Role.ADMIN or (
            viewer.role == Role.CONSULTANT and appointment.consultant_id == viewer.id
        )
        is_owner_student = viewer.role == Role.STUDENT and appointment.student_id == viewer.id
        active = appointment.status in ACTIVE_APPOINTMENT_STATUSES
        if is_manager:
            can_cancel = active
        elif is_owner_student:
            can_cancel = active and _can_student_act(db, appointment)
            can_change = (
                active
                and pending is None
                and bool(settings_service.get_value(db, "allow_student_reschedule"))
                and _can_student_act(db, appointment)
            )
    return {
        "id": appointment.id,
        "consultant": user_brief(appointment.consultant),
        "student": user_brief(appointment.student),
        "starts_at": appointment.starts_at,
        "ends_at": appointment.ends_at,
        "duration_minutes": appointment.duration_minutes,
        "status": appointment.status,
        "reason": appointment.reason,
        "consultant_notes": appointment.consultant_notes
        if viewer is not None
        and (viewer.role in (Role.CONSULTANT, Role.ADMIN))
        else None,
        "source": appointment.source,
        "created_at": appointment.created_at,
        "updated_at": appointment.updated_at,
        "cancelled_at": appointment.cancelled_at,
        "cancellation_reason": appointment.cancellation_reason,
        "pending_change_request": change_request_payload(db, pending)
        if pending is not None
        else None,
        "can_cancel": can_cancel,
        "can_request_change": can_change,
    }


def appointment_detail_payload(db: Session, appointment: Appointment, viewer: User) -> dict:
    payload = appointment_payload(db, appointment, viewer=viewer)
    actor_ids = {event.actor_id for event in appointment.events if event.actor_id}
    actor_names: dict = {}
    if actor_ids:
        rows = db.execute(select(User.id, User.full_name).where(User.id.in_(actor_ids))).all()
        actor_names = {row[0]: row[1] for row in rows}
    payload["events"] = [
        {
            "id": event.id,
            "event_type": event.event_type.value,
            "actor_id": event.actor_id,
            "actor_name": actor_names.get(event.actor_id),
            "details": event.details,
            "created_at": event.created_at,
        }
        for event in sorted(appointment.events, key=lambda item: item.created_at)
    ]
    return payload


def study_report_payload(
    db: Session,
    report: StudyReport,
    *,
    viewer: User,
    can_edit: bool | None = None,
) -> dict:
    same_day_only = bool(settings_service.get_value(db, "report_edit_same_day_only"))
    if can_edit is None:
        if viewer.role == Role.STUDENT and report.student_id == viewer.id:
            if same_day_only:
                from app.core.time import local_date

                tz = settings_service.reporting_timezone(db)
                can_edit = report.report_date == local_date(now_utc(), tz)
            else:
                can_edit = report.report_date >= local_date(now_utc(), settings_service.reporting_timezone(db)) - timedelta(days=7)
        else:
            can_edit = False
    is_owner = report.student_id == viewer.id
    is_staff = viewer.role in (Role.CONSULTANT, Role.ADMIN)
    return {
        "id": report.id,
        "student": user_brief(report.student),
        "report_date": report.report_date,
        "study_minutes": report.study_minutes,
        "multiple_choice_count": report.multiple_choice_count,
        "descriptive_count": report.descriptive_count,
        "notes": report.notes if (is_owner or is_staff) else None,
        "consultant_private_notes": report.consultant_private_notes if is_staff else None,
        "subjects": [
            {"subject_name": subject.subject_name, "minutes": subject.minutes}
            for subject in report.subjects
        ],
        "submitted_at": report.submitted_at,
        "created_at": report.created_at,
        "updated_at": report.updated_at,
        "can_edit": bool(can_edit),
        "is_private_notes_visible": is_staff,
    }


def parent_report_payload(
    db: Session,
    report: StudyReport,
    *,
    visibility: dict[str, bool],
) -> dict:
    show_minutes = bool(visibility.get("study_minutes", True))
    show_tests = bool(visibility.get("test_counts", True))
    return {
        "id": report.id,
        "student": user_brief(report.student),
        "report_date": report.report_date,
        "study_minutes": report.study_minutes if show_minutes else None,
        "multiple_choice_count": report.multiple_choice_count if show_tests else None,
        "descriptive_count": report.descriptive_count if show_tests else None,
        "notes": report.notes if visibility.get("notes") else None,
        "subjects": (
            [
                {"subject_name": subject.subject_name, "minutes": subject.minutes}
                for subject in report.subjects
            ]
            if visibility.get("subjects")
            else []
        ),
        "submitted_at": report.submitted_at,
        "details_visibility": {
            "notes": bool(visibility.get("notes")),
            "subjects": bool(visibility.get("subjects")),
            "study_minutes": show_minutes,
            "test_counts": show_tests,
            "consultant_private_notes": False,
        },
    }


def contact_request_payload(
    request: ParentContactRequest, *, include_internal: bool = True
) -> dict:
    return {
        "id": request.id,
        "parent": user_brief(request.parent),
        "student": user_brief(request.student),
        "consultant": user_brief(request.consultant),
        "category": request.category,
        "description": request.description,
        "contact_phone": request.contact_phone,
        "preferred_contact_at": request.preferred_contact_at,
        "preferred_time_note": request.preferred_time_note,
        "priority": getattr(request, "priority", "normal") or "normal",
        "follow_up_at": getattr(request, "follow_up_at", None),
        "internal_notes": getattr(request, "internal_notes", None)
        if include_internal
        else None,
        "status": request.status,
        "outcome_notes": request.outcome_notes,
        "acknowledged_at": request.acknowledged_at,
        "contact_completed_at": request.contact_completed_at,
        "cancelled_at": request.cancelled_at,
        "created_at": request.created_at,
        "updated_at": request.updated_at,
    }


def notification_payload(notification) -> dict:
    return {
        "id": notification.id,
        "type": notification.type,
        "title": notification.title,
        "body": notification.body,
        "data": notification.data,
        "is_read": notification.is_read,
        "read_at": notification.read_at,
        "created_at": notification.created_at,
    }


def admin_user_payload(db: Session, user: User) -> dict:
    consultant_id = None
    grade_level = None
    if user.student_profile is not None:
        consultant_id = user.student_profile.consultant_id
        grade_level = user.student_profile.grade_level
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "full_name": user.full_name,
        "phone": user.phone,
        "role": user.role,
        "is_active": user.is_active,
        "locale": user.locale,
        "created_at": user.created_at,
        "last_login_at": user.last_login_at,
        "consultant_id": consultant_id,
        "grade_level": grade_level,
        "children_count": len(user_repo.parents_of_student(db, user.id))
        if user.role == Role.STUDENT
        else len(user_repo.children_of_parent(db, user.id))
        if user.role == Role.PARENT
        else 0,
    }


def child_summary_payload(user: User, link) -> dict:
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "username": user.username,
        "grade_level": user.student_profile.grade_level if user.student_profile else None,
        "school": user.student_profile.school if user.student_profile else None,
        "relationship_label": link.relationship_label if link else None,
        "is_primary": link.is_primary if link else True,
    }


def parent_link_payload(link) -> dict:
    return {
        "id": link.id,
        "parent_id": link.parent_id,
        "parent_name": link.parent.full_name if link.parent else "",
        "parent_email": link.parent.email if link.parent else "",
        "student_id": link.student_id,
        "student_name": link.student.full_name if link.student else "",
        "relationship_label": link.relationship_label,
        "is_primary": link.is_primary,
        "created_at": link.created_at,
    }

