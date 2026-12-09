"""Platform settings with typed defaults and consultant-level overrides."""
from __future__ import annotations

import uuid
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings as app_settings
from app.core.errors import ValidationError
from app.models import ConsultantProfile, PlatformSetting, User, utcnow
from app.services.audit_service import record_audit

DEFAULT_SETTINGS: dict[str, object] = {
    "platform_name": "EduBridge",
    "reporting_timezone": "Asia/Tehran",
    "week_start_day": 6,  # Saturday, Python weekday convention
    "parent_can_view_notes": False,
    "parent_can_view_subjects": True,
    "parent_can_view_study_minutes": True,
    "parent_can_view_test_counts": True,
    "parent_can_view_appointments": True,
    "report_edit_same_day_only": True,
    "report_submission_deadline_hour": 3,
    "report_submission_deadline_minute": 0,
    "minimum_booking_lead_minutes": 30,
    "student_cancel_cutoff_hours": 12,
    "allow_student_reschedule": True,
}

SETTING_DESCRIPTIONS = {
    "platform_name": "Name displayed in the application shell.",
    "reporting_timezone": "IANA timezone used for report dates and weekly boundaries.",
    "week_start_day": "First day of the reporting week (0=Monday … 6=Sunday).",
    "parent_can_view_notes": "Default parent visibility for student notes.",
    "parent_can_view_subjects": "Default parent visibility for subject breakdowns.",
    "parent_can_view_study_minutes": "Default parent visibility for study duration.",
    "parent_can_view_test_counts": "Default parent visibility for test and descriptive-question counts.",
    "parent_can_view_appointments": "Default parent visibility for appointment details.",
    "report_edit_same_day_only": "Students may edit a report only on its report date.",
    "report_submission_deadline_hour": "Hour (0-23) in reporting timezone when the previous day's report closes.",
    "report_submission_deadline_minute": "Minute (0-59) in reporting timezone when the previous day's report closes.",
    "minimum_booking_lead_minutes": "Minimum notice before booking an appointment.",
    "student_cancel_cutoff_hours": "How close to the start a student may cancel.",
    "allow_student_reschedule": "Whether students may request appointment changes.",
}


def _raw_settings(db: Session) -> dict[str, object]:
    rows = db.scalars(select(PlatformSetting)).all()
    return {row.key: row.value for row in rows}


def get_all(db: Session) -> dict[str, object]:
    merged = dict(DEFAULT_SETTINGS)
    merged.update(_raw_settings(db))
    return merged


def get_value(db: Session, key: str):
    return get_all(db).get(key, DEFAULT_SETTINGS.get(key))


def reporting_timezone(db: Session) -> str:
    value = str(get_value(db, "reporting_timezone") or "Asia/Tehran")
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        return "Asia/Tehran"
    return value


def week_start_day(db: Session) -> int:
    try:
        return max(0, min(6, int(get_value(db, "week_start_day"))))
    except (TypeError, ValueError):
        return 6


def effective_parent_visibility(db: Session, consultant_id: uuid.UUID | None) -> dict[str, bool]:
    settings = get_all(db)
    notes = bool(settings["parent_can_view_notes"])
    subjects = bool(settings["parent_can_view_subjects"])
    study_minutes = bool(settings["parent_can_view_study_minutes"])
    test_counts = bool(settings["parent_can_view_test_counts"])
    appointments = bool(settings["parent_can_view_appointments"])
    if consultant_id:
        profile = db.get(ConsultantProfile, consultant_id)
        if profile is not None:
            if profile.parent_can_view_notes is not None:
                notes = profile.parent_can_view_notes
            if profile.parent_can_view_subjects is not None:
                subjects = profile.parent_can_view_subjects
            if profile.parent_can_view_study_minutes is not None:
                study_minutes = profile.parent_can_view_study_minutes
            if profile.parent_can_view_test_counts is not None:
                test_counts = profile.parent_can_view_test_counts
            if profile.parent_can_view_appointments is not None:
                appointments = profile.parent_can_view_appointments
    return {
        "notes": notes,
        "subjects": subjects,
        "study_minutes": study_minutes,
        "test_counts": test_counts,
        "appointments": appointments,
        "contact_info": True,
        "weekly": True,
        "submission_status": True,
    }


def update_settings(
    db: Session,
    updates: dict[str, object],
    *,
    actor: User,
    request=None,
) -> dict[str, object]:
    if not updates:
        return get_all(db)
    if "reporting_timezone" in updates and updates["reporting_timezone"]:
        try:
            ZoneInfo(str(updates["reporting_timezone"]))
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValidationError("Unknown reporting timezone.") from exc
    for key, value in updates.items():
        if key not in DEFAULT_SETTINGS:
            continue
        row = db.get(PlatformSetting, key)
        if row is None:
            row = PlatformSetting(
                key=key,
                value=value,
                description=SETTING_DESCRIPTIONS.get(key),
                updated_by=actor.id,
            )
            db.add(row)
        else:
            row.value = value
            row.updated_by = actor.id
            row.updated_at = utcnow()
    record_audit(
        db,
        actor=actor,
        action="settings.updated",
        entity_type="platform_settings",
        details={"keys": list(updates.keys())},
        request=request,
    )
    db.commit()
    return get_all(db)


def ai_status() -> dict[str, object]:
    return {
        "enabled": app_settings.ai_enabled,
        "provider": app_settings.ai_provider,
        "configured": bool(app_settings.ai_api_key)
        if app_settings.ai_provider == "openai_compatible"
        else True,
        "message": (
            "Optional AI assistance is enabled."
            if app_settings.ai_enabled
            else "AI assistance is disabled; rule-based summaries remain available."
        ),
    }
