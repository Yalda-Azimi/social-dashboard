"""Study report and analytics schemas."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import Field, field_validator, model_validator

from app.schemas.common import APIModel, UserBrief


class SubjectCreate(APIModel):
    subject_name: str = Field(min_length=1, max_length=80)
    minutes: int = Field(ge=0, le=1440)

    @field_validator("subject_name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Subject name cannot be empty.")
        return cleaned


class StudyReportCreate(APIModel):
    report_date: date
    study_minutes: int = Field(ge=0, le=1440)
    multiple_choice_count: int = Field(default=0, ge=0, le=100000)
    descriptive_count: int = Field(default=0, ge=0, le=100000)
    notes: str | None = Field(default=None, max_length=4000)
    subjects: list[SubjectCreate] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def validate_subjects(self) -> "StudyReportCreate":
        names = [subject.subject_name.casefold() for subject in self.subjects]
        if len(names) != len(set(names)):
            raise ValueError("Subject names must be unique within a report.")
        subject_total = sum(subject.minutes for subject in self.subjects)
        if subject_total > self.study_minutes:
            raise ValueError("Subject durations cannot exceed total study duration.")
        return self


class StudyReportUpdate(StudyReportCreate):
    pass


class StudyReportSubjectOut(APIModel):
    subject_name: str
    minutes: int


class StudyReportOut(APIModel):
    id: uuid.UUID
    student: UserBrief
    report_date: date
    study_minutes: int
    multiple_choice_count: int
    descriptive_count: int
    notes: str | None = None
    consultant_private_notes: str | None = None
    subjects: list[StudyReportSubjectOut] = []
    submitted_at: datetime
    created_at: datetime
    updated_at: datetime
    can_edit: bool = False
    is_private_notes_visible: bool = True


class ParentVisibleReportOut(APIModel):
    id: uuid.UUID
    student: UserBrief
    report_date: date
    study_minutes: int | None = None
    multiple_choice_count: int | None = None
    descriptive_count: int | None = None
    notes: str | None = None
    subjects: list[StudyReportSubjectOut] = []
    submitted_at: datetime
    details_visibility: dict[str, bool]


class StudyReportListResponse(APIModel):
    items: list[StudyReportOut]
    total: int


class PrivateNotesUpdate(APIModel):
    notes: str | None = Field(default=None, max_length=4000)


class ParentReportListResponse(APIModel):
    items: list[ParentVisibleReportOut]
    total: int


class ReportStatusRow(APIModel):
    student: UserBrief
    grade_level: str | None = None
    status: Literal["submitted", "missing"]
    report_id: uuid.UUID | None = None
    submitted_at: datetime | None = None
    study_minutes: int | None = None
    multiple_choice_count: int | None = None
    descriptive_count: int | None = None


class DailyReportDashboard(APIModel):
    report_date: date
    timezone: str
    total_students: int
    submitted_count: int
    missing_count: int
    rows: list[ReportStatusRow]


class WeeklyDayOut(APIModel):
    date: date
    weekday: int
    status: Literal["submitted", "missing", "upcoming"]
    report_id: uuid.UUID | None = None
    study_minutes: int | None = None
    multiple_choice_count: int | None = None
    descriptive_count: int | None = None
    submitted_at: datetime | None = None


class WeeklySummaryOut(APIModel):
    # ``None`` means "hidden by parent-visibility settings", never zero.
    study_minutes: int | None = None
    multiple_choice_count: int | None = None
    descriptive_count: int | None = None
    submitted_count: int
    missing_count: int
    expected_count: int
    average_minutes_per_submitted_day: float | None = None


class WeeklyStudentRow(APIModel):
    student: UserBrief
    grade_level: str | None = None
    days: list[WeeklyDayOut]
    summary: WeeklySummaryOut


class WeeklyMatrixOut(APIModel):
    week_start: date
    week_end: date
    timezone: str
    week_start_day: int
    days: list[date]
    rows: list[WeeklyStudentRow]
    totals: WeeklySummaryOut


class TrendPoint(APIModel):
    date: date
    study_minutes: int | None = None
    multiple_choice_count: int | None = None
    descriptive_count: int | None = None
    has_report: bool


class StudentWeeklyOut(APIModel):
    student: UserBrief
    week_start: date
    week_end: date
    timezone: str
    week_start_day: int
    days: list[WeeklyDayOut]
    summary: WeeklySummaryOut
    trend: list[TrendPoint]
    missing_report_dates: list[date]


class StudentDashboardStats(APIModel):
    today: date
    timezone: str
    today_report_submitted: bool
    today_report: StudyReportOut | None = None
    week_start: date
    week_end: date
    weekly_minutes: int
    weekly_tests: int
    weekly_descriptive: int
    weekly_submitted_count: int
    weekly_missing_count: int
    recent_reports: list[StudyReportOut] = []
    streak_days: int = 0


class ParentAcademicOverview(APIModel):
    student: UserBrief
    today: date
    timezone: str
    today_report_submitted: bool
    week_start: date
    week_end: date
    weekly_summary: WeeklySummaryOut
    days: list[WeeklyDayOut]
    recent_reports: list[ParentVisibleReportOut]
    trend: list[TrendPoint]
    upcoming_appointment: dict | None = None
    details_visibility: dict[str, bool]
