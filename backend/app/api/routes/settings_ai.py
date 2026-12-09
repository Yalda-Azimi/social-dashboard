"""Platform settings, public configuration and optional AI assistance."""
from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import settings as app_settings
from app.core.database import get_db
from app.core.deps import get_current_user, require_admin, require_staff
from app.core.errors import ForbiddenError, NotFoundError
from app.models import Role, StudyReport, User
from app.schemas.ai import AIAvailabilityOut, AISummaryOut, WeeklySummaryRequest
from app.schemas.settings import SettingsOut, SettingsUpdate
from app.services import access_service, ai_service, settings_service

settings_router = APIRouter(prefix="/settings", tags=["Settings"])


def _settings_payload(db: Session) -> dict:
    values = settings_service.get_all(db)
    availability = settings_service.ai_status()
    return {
        **values,
        "ai_enabled": availability["enabled"],
        "ai_provider": availability["provider"],
        "environment": app_settings.environment,
    }


@settings_router.get("", response_model=SettingsOut, summary="Get platform settings")
def get_settings(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return _settings_payload(db)


@settings_router.patch("", response_model=SettingsOut, summary="Update platform settings")
def update_settings(
    payload: SettingsUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    settings_service.update_settings(
        db, payload.model_dump(exclude_unset=True), actor=admin
    )
    return _settings_payload(db)


@settings_router.get("/public", response_model=SettingsOut, summary="Client-facing configuration")
def public_settings(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _settings_payload(db)


ai_router = APIRouter(prefix="/ai", tags=["AI assistance"])


@ai_router.get("/availability", response_model=AIAvailabilityOut, summary="AI module status")
def availability(user: User = Depends(get_current_user)):
    return settings_service.ai_status()


def _summary_payload(
    *,
    source_type: str,
    source_id: uuid.UUID,
    result: dict,
) -> dict:
    from app.core.time import now_utc

    return {
        "source_type": source_type,
        "source_id": source_id,
        "provider": result["provider"],
        "is_ai_generated": result["is_ai_generated"],
        "disclaimer": result["disclaimer"],
        "summary": result["summary"],
        "highlights": result.get("highlights", []),
        "suggestions": result.get("suggestions", []),
        "generated_at": now_utc(),
        "context": result.get("context", {}),
    }


@ai_router.post(
    "/study-reports/{report_id}/summary",
    response_model=AISummaryOut,
    summary="Advisory summary of a daily study report",
)
def summarize_report(
    report_id: uuid.UUID,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
):
    report = db.get(StudyReport, report_id)
    if report is None:
        raise NotFoundError("Study report not found.")
    access_service.assert_student_access(db, user, report.student_id)
    result = ai_service.summarize_report(report)
    return _summary_payload(source_type="study_report", source_id=report.id, result=result)


@ai_router.post(
    "/students/{student_id}/weekly-summary",
    response_model=AISummaryOut,
    summary="Advisory weekly summary for a student",
)
def summarize_week(
    student_id: uuid.UUID,
    payload: WeeklySummaryRequest,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
):
    student = access_service.assert_student_access(db, user, student_id)
    result = ai_service.summarize_week(
        db,
        student,
        week_start=payload.week_start,
        include_suggestions=payload.include_suggestions,
    )
    return _summary_payload(
        source_type="weekly_student", source_id=student.id, result=result
    )
