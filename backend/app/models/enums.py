"""Domain enumerations shared by models, schemas and services."""
from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    CONSULTANT = "consultant"
    STUDENT = "student"
    PARENT = "parent"
    ADMIN = "admin"


class AppointmentStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CHANGE_REQUESTED = "change_requested"
    CANCELLED = "cancelled"
    COMPLETED = "completed"
    NO_SHOW = "no_show"


ACTIVE_APPOINTMENT_STATUSES = (
    AppointmentStatus.PENDING,
    AppointmentStatus.CONFIRMED,
    AppointmentStatus.CHANGE_REQUESTED,
)


class ChangeRequestStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class ContactCategory(StrEnum):
    ACADEMIC_PROGRESS = "academic_progress"
    STUDY_HABITS = "study_habits"
    APPOINTMENT_ISSUE = "appointment_issue"
    GENERAL_CONSULTATION = "general_consultation"
    OTHER = "other"


class ContactRequestStatus(StrEnum):
    NEW = "new"
    ACKNOWLEDGED = "acknowledged"
    IN_PROGRESS = "in_progress"
    CONTACT_COMPLETED = "contact_completed"
    CANCELLED = "cancelled"


class NotificationType(StrEnum):
    APPOINTMENT_CREATED = "appointment_created"
    APPOINTMENT_CONFIRMED = "appointment_confirmed"
    APPOINTMENT_CANCELLED = "appointment_cancelled"
    APPOINTMENT_CHANGE_REQUESTED = "appointment_change_requested"
    APPOINTMENT_RESCHEDULED = "appointment_rescheduled"
    STUDY_REPORT_SUBMITTED = "study_report_submitted"
    MISSING_REPORT_REMINDER = "missing_report_reminder"
    PARENT_CONTACT_REQUEST = "parent_contact_request"
    CONTACT_REQUEST_UPDATE = "contact_request_update"
    ACCOUNT_CREATED = "account_created"
    SYSTEM = "system"


class InvitationType(StrEnum):
    STUDENT_ENROLLMENT = "student_enrollment"
    PARENT_ENROLLMENT = "parent_enrollment"
    PARENT_LINK = "parent_link"
    PASSWORD_RESET = "password_reset"


class AppointmentEventType(StrEnum):
    CREATED = "created"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    RESCHEDULED = "rescheduled"
    COMPLETED = "completed"
    NO_SHOW = "no_show"
    CHANGE_REQUESTED = "change_requested"
    CHANGE_APPROVED = "change_approved"
    CHANGE_REJECTED = "change_rejected"
