"""Aggregate API router."""
from __future__ import annotations

from fastapi import APIRouter

from app.api.routes import (
    admin,
    analytics,
    appointment_changes,
    appointments,
    auth,
    availability,
    chat,
    contact_requests,
    dashboards,
    invitations,
    notifications,
    parents,
    settings_ai,
    students,
    study_reports,
    users,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(students.router)
api_router.include_router(parents.router)
api_router.include_router(invitations.router)
api_router.include_router(invitations.parent_router)
api_router.include_router(availability.router)
api_router.include_router(appointments.router)
api_router.include_router(appointment_changes.router)
api_router.include_router(study_reports.router)
api_router.include_router(analytics.router)
api_router.include_router(contact_requests.router)
api_router.include_router(notifications.router)
api_router.include_router(dashboards.router)
api_router.include_router(chat.router)
api_router.include_router(settings_ai.settings_router)
api_router.include_router(settings_ai.ai_router)
api_router.include_router(admin.router)
