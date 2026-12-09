"""Model registry — importing this module registers every ORM class."""
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from app.models.communication import (
    Notification,
    NotificationPreference,
    ParentContactRequest,
    RefreshToken,
)
from app.models.auth import Invitation, RecoveryCode
from app.models.enums import (
    ACTIVE_APPOINTMENT_STATUSES,
    AppointmentEventType,
    AppointmentStatus,
    ChangeRequestStatus,
    ContactCategory,
    ContactRequestStatus,
    InvitationType,
    NotificationType,
    Role,
)
from app.models.platform import AuditLog, PlatformSetting
from app.models.profiles import (
    ConsultantProfile,
    ParentProfile,
    ParentStudentLink,
    StudentProfile,
)
from app.models.scheduling import (
    Appointment,
    AppointmentChangeRequest,
    AppointmentEvent,
    AvailabilityWindow,
    BlockedPeriod,
)
from app.models.study import StudyReport, StudyReportSubject
from app.models.user import Institute, User
from app.models.chat import Conversation, Message

__all__ = [
    "Conversation",
    "Message",
    "ACTIVE_APPOINTMENT_STATUSES",
    "Appointment",
    "AppointmentChangeRequest",
    "AppointmentEvent",
    "AppointmentEventType",
    "AppointmentStatus",
    "AuditLog",
    "AvailabilityWindow",
    "BlockedPeriod",
    "ChangeRequestStatus",
    "ConsultantProfile",
    "ContactCategory",
    "ContactRequestStatus",
    "Institute",
    "Invitation",
    "InvitationType",
    "Notification",
    "NotificationPreference",
    "NotificationType",
    "ParentContactRequest",
    "ParentProfile",
    "ParentStudentLink",
    "PlatformSetting",
    "RecoveryCode",
    "RefreshToken",
    "Role",
    "StudentProfile",
    "StudyReport",
    "StudyReportSubject",
    "TimestampMixin",
    "UUIDPrimaryKeyMixin",
    "User",
    "utcnow",
]
