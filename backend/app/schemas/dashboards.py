"""Role dashboard aggregation schemas."""
from __future__ import annotations

import uuid
from datetime import date, datetime

from app.schemas.communication import ContactRequestOut, NotificationOut
from app.schemas.common import APIModel, UserBrief
from app.schemas.scheduling import AppointmentOut, ChangeRequestOut
from app.schemas.study import (
    ParentAcademicOverview,
    ParentVisibleReportOut,
    ReportStatusRow,
    StudentDashboardStats,
    StudentWeeklyOut,
    TrendPoint,
    WeeklyMatrixOut,
)
from app.schemas.users import AdminStats, ChildSummary


class ConsultantDashboardOut(APIModel):
    today: date
    timezone: str
    consultant_name: str | None = None
    consultant_title: str | None = None
    total_students: int
    today_appointments_count: int
    upcoming_appointments_count: int
    pending_change_requests_count: int
    today_submitted_reports: int
    today_missing_reports: int
    new_contact_requests: int
    report_deadline: dict | None = None
    today_appointments: list[AppointmentOut]
    upcoming_appointments: list[AppointmentOut]
    pending_appointment_changes: list[ChangeRequestOut]
    report_status: list[ReportStatusRow]
    missing_reports: list[ReportStatusRow] = []
    recent_contact_requests: list[ContactRequestOut]
    new_contact_request_items: list[ContactRequestOut] = []
    weekly: WeeklyMatrixOut


class StudentDashboardOut(APIModel):
    stats: StudentDashboardStats
    next_appointment: AppointmentOut | None = None
    upcoming_appointments: list[AppointmentOut] = []
    unread_notifications: int = 0
    recent_notifications: list[NotificationOut] = []
    weekly: StudentWeeklyOut | None = None


class ParentDashboardOut(APIModel):
    children: list[ChildSummary]
    selected_student: UserBrief | None = None
    academic_overview: ParentAcademicOverview | None = None
    upcoming_appointment: AppointmentOut | None = None
    contact_requests: list[ContactRequestOut] = []
    open_requests_count: int = 0
    unread_notifications: int = 0
    recent_reports: list[ParentVisibleReportOut] = []
    trend: list[TrendPoint] = []


class AuditEntryOut(APIModel):
    id: uuid.UUID
    actor_id: uuid.UUID | None = None
    actor_name: str | None = None
    action: str
    entity_type: str | None = None
    entity_id: str | None = None
    details: dict | None = None
    created_at: datetime


class AdminDashboardOut(APIModel):
    stats: AdminStats
    users_by_role: dict[str, int]
    active_by_role: dict[str, int]
    recent_users: list[dict] = []
    recent_audit: list[AuditEntryOut] = []
    appointments_last_7_days: list[dict] = []
    reports_last_7_days: list[dict] = []
