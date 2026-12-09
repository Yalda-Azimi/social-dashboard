"""Idempotent local-development seeding with demo accounts."""
from __future__ import annotations

from datetime import date, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.core.time import combine_local, local_date, now_utc
from app.models import (
    Appointment,
    AppointmentEvent,
    AppointmentEventType,
    AppointmentStatus,
    AvailabilityWindow,
    ConsultantProfile,
    ContactCategory,
    ContactRequestStatus,
    Institute,
    NotificationType,
    ParentContactRequest,
    ParentProfile,
    ParentStudentLink,
    PlatformSetting,
    Role,
    StudentProfile,
    StudyReport,
    StudyReportSubject,
    User,
    utcnow,
)
from app.repositories import scheduling as scheduling_repo
from app.services import (
    analytics_service,
    notification_service,
    scheduling_service,
    settings_service,
)

DEMO_PASSWORD_ENV = "DEMO_PASSWORD"
DEMO_ACCOUNTS = [
    ("admin@demo.edu", "مریم کاظمی", Role.ADMIN),
    ("consultant@demo.edu", "Dr. Asef Zare / دکتر آصف زارع", Role.CONSULTANT),
    ("student@demo.edu", "آرمان رضایی", Role.STUDENT),
    ("student2@demo.edu", "سارا رضایی", Role.STUDENT),
    ("parent@demo.edu", "ندا رضایی", Role.PARENT),
]


def _user(
    db: Session,
    institute: Institute,
    *,
    email: str,
    full_name: str,
    role: Role,
    password_hash: str,
    phone: str | None = None,
    username: str | None = None,
) -> User:
    user = User(
        institute_id=institute.id,
        username=username or email.split("@")[0].lower(),
        email=email,
        full_name=full_name,
        role=role,
        password_hash=password_hash,
        is_active=True,
        locale="fa",
        phone=phone,
    )
    db.add(user)
    db.flush()
    notification_service.get_or_create_preferences(db, user.id)
    return user


def _seed_reports(
    db: Session,
    student: User,
    consultant: User,
    *,
    skip_dates: set[date],
    missing_today: bool,
    seed: int,
) -> None:
    tz = settings_service.reporting_timezone(db)
    today = local_date(now_utc(), tz)
    subjects = ["ریاضی", "فیزیک", "انگلیسی"]
    for offset in range(14):
        report_date = today - timedelta(days=offset)
        if report_date in skip_dates:
            continue
        if offset == 0 and missing_today:
            continue
        minutes = 95 + ((offset + seed) % 5) * 20
        report = StudyReport(
            student_id=student.id,
            consultant_id=consultant.id,
            report_date=report_date,
            study_minutes=minutes,
            multiple_choice_count=18 + ((offset + seed) % 4) * 6,
            descriptive_count=2 + (offset + seed) % 4,
            notes=(
                "مرور متمرکز جبر و مکانیک."
                if offset % 3 == 0
                else "تمرین‌های برنامه‌ریزی‌شده تکمیل شد."
                if offset % 3 == 1
                else None
            ),
            submitted_at=combine_local(report_date, time(20, 30), tz),
        )
        split = [minutes // 2, minutes // 3, minutes - minutes // 2 - minutes // 3]
        for index, subject in enumerate(subjects):
            report.subjects.append(
                StudyReportSubject(subject_name=subject, minutes=max(0, split[index]))
            )
        db.add(report)
    db.flush()


def seed_if_empty(db: Session, *, password: str | None = None) -> dict:
    existing = db.scalar(select(User).limit(1))
    if existing is not None:
        return {"seeded": False, "reason": "Database already contains users."}

    demo_password = password or settings.demo_password
    password_hash = hash_password(demo_password)
    institute = Institute(name="مؤسسه ادوبریج", slug="default", timezone="Asia/Tehran")
    db.add(institute)
    db.flush()
    db.add(
        PlatformSetting(
            key="platform_name",
            value="ادوبریج",
            description="Name displayed in the application shell.",
        )
    )

    admin = _user(
        db,
        institute,
        email="admin@demo.edu",
        full_name="مریم کاظمی",
        role=Role.ADMIN,
        password_hash=password_hash,
        phone="+98 912 000 0000",
    )
    consultant = _user(
        db,
        institute,
        email="consultant@demo.edu",
        full_name="Dr. Asef Zare / دکتر آصف زارع",
        role=Role.CONSULTANT,
        password_hash=password_hash,
        phone="+98 912 000 0001",
    )
    consultant.consultant_profile = ConsultantProfile(
        user_id=consultant.id,
        title="مشاور تحصیلی",
        bio=None,
        timezone="Asia/Tehran",
        appointment_duration_minutes=20,
        interval_minutes=20,
        minimum_booking_lead_minutes=15,
    )
    student = _user(
        db,
        institute,
        email="student@demo.edu",
        full_name="آرمان رضایی",
        role=Role.STUDENT,
        password_hash=password_hash,
        phone="+98 912 000 0002",
    )
    student.student_profile = StudentProfile(
        user_id=student.id,
        consultant_id=consultant.id,
        grade_level="پایه دوازدهم",
        school="دبیرستان بین‌المللی تهران",
        enrollment_date=date(2025, 9, 1),
    )
    student2 = _user(
        db,
        institute,
        email="student2@demo.edu",
        full_name="سارا رضایی",
        role=Role.STUDENT,
        password_hash=password_hash,
        phone="+98 912 000 0003",
    )
    student2.student_profile = StudentProfile(
        user_id=student2.id,
        consultant_id=consultant.id,
        grade_level="پایه دهم",
        school="دبیرستان بین‌المللی تهران",
        enrollment_date=date(2025, 9, 1),
    )
    parent = _user(
        db,
        institute,
        email="parent@demo.edu",
        full_name="ندا رضایی",
        role=Role.PARENT,
        password_hash=password_hash,
        phone="+98 912 000 0004",
    )
    parent.parent_profile = ParentProfile(
        user_id=parent.id, occupation="معمار", alternate_phone="+98 21 0000 0000"
    )
    db.add_all(
        [
            ParentStudentLink(
                parent_id=parent.id,
                student_id=student.id,
                relationship_label="مادر",
                is_primary=True,
            ),
            ParentStudentLink(
                parent_id=parent.id,
                student_id=student2.id,
                relationship_label="مادر",
                is_primary=True,
            ),
        ]
    )
    db.flush()

    # Full-week demo availability so the calendar is useful regardless of the day.
    for weekday in range(7):
        db.add(
            AvailabilityWindow(
                consultant_id=consultant.id,
                weekday=weekday,
                start_time=time(9, 0),
                end_time=time(12, 0),
                appointment_duration_minutes=15,
                interval_minutes=20,
                timezone="Asia/Tehran",
            )
        )
        db.add(
            AvailabilityWindow(
                consultant_id=consultant.id,
                weekday=weekday,
                start_time=time(16, 0),
                end_time=time(18, 0),
                appointment_duration_minutes=30,
                interval_minutes=30,
                timezone="Asia/Tehran",
            )
        )
    db.flush()

    tz = settings_service.reporting_timezone(db)
    today = local_date(now_utc(), tz)
    _seed_reports(
        db,
        student,
        consultant,
        skip_dates={today - timedelta(days=4), today - timedelta(days=9)},
        missing_today=False,
        seed=1,
    )
    _seed_reports(
        db,
        student2,
        consultant,
        skip_dates={today - timedelta(days=2), today - timedelta(days=6)},
        missing_today=True,
        seed=3,
    )

    # Past completed appointment and events.
    past_start = combine_local(today - timedelta(days=6), time(9, 0), "Asia/Tehran")
    past = Appointment(
        consultant_id=consultant.id,
        student_id=student.id,
        starts_at=past_start,
        ends_at=past_start + timedelta(minutes=15),
        duration_minutes=15,
        status=AppointmentStatus.COMPLETED,
        reason="مرور پیشرفت هفتگی",
        source="consultant",
        created_by=consultant.id,
    )
    db.add(past)
    db.flush()
    db.add_all(
        [
            AppointmentEvent(
                appointment_id=past.id,
                event_type=AppointmentEventType.CREATED,
                actor_id=consultant.id,
                details={"status": "confirmed"},
                created_at=past_start - timedelta(days=5),
            ),
            AppointmentEvent(
                appointment_id=past.id,
                event_type=AppointmentEventType.COMPLETED,
                actor_id=consultant.id,
                details={},
                created_at=past_start + timedelta(minutes=30),
            ),
        ]
    )
    db.flush()

    # Upcoming appointments generated by the real scheduler.
    upcoming_student = scheduling_service.create_manual_appointment(
        db,
        consultant=consultant,
        student_id=student.id,
        starts_at=scheduling_service.generate_slots(
            db, consultant.id, today, today + timedelta(days=7)
        )[0].starts_at,
        reason="راهبرد انتخاب دانشگاه",
        status=AppointmentStatus.CONFIRMED,
    )
    pending_appointment = scheduling_service.create_manual_appointment(
        db,
        consultant=consultant,
        student_id=student2.id,
        starts_at=scheduling_service.generate_slots(
            db, consultant.id, today, today + timedelta(days=10)
        )[1].starts_at,
        reason="بررسی برنامهٔ مطالعه",
        status=AppointmentStatus.PENDING,
        consultant_notes="نخستین جلسهٔ بررسی پس از ثبت‌نام.",
    )

    # A pending change request for the second student.
    refreshed = scheduling_repo.appointment(db, pending_appointment.id)
    options = scheduling_service.change_options(db, refreshed, days=10)
    if options and refreshed is not None:
        preferred = options[0]
        for opt in options:
            if opt.starts_at > now_utc() + timedelta(hours=24):
                preferred = opt
                break
        try:
            scheduling_service.request_change(
                db,
                student=student2,
                appointment=refreshed,
                preferred_starts_at=preferred.starts_at,
                note="در زمان اصلی آزمون مدرسه دارم.",
            )
        except Exception:
            # Keep seed resilient; change-request sample is optional.
            pass

    # Contact requests: one new, one completed with an outcome.
    new_contact = ParentContactRequest(
        parent_id=parent.id,
        student_id=student.id,
        consultant_id=consultant.id,
        category=ContactCategory.ACADEMIC_PROGRESS,
        description="می‌خواهم دربارهٔ پیشرفت آرمان در ریاضی و آزمون‌های آزمایشی پیش‌رو صحبت کنم.",
        contact_phone=parent.phone or "+98 912 000 0004",
        status=ContactRequestStatus.NEW,
    )
    completed_contact = ParentContactRequest(
        parent_id=parent.id,
        student_id=student2.id,
        consultant_id=consultant.id,
        category=ContactCategory.STUDY_HABITS,
        description="سارا برای ساختن یک برنامهٔ مطالعهٔ منظم در عصر به کمک نیاز دارد.",
        contact_phone=parent.phone or "+98 912 000 0004",
        status=ContactRequestStatus.CONTACT_COMPLETED,
        outcome_notes="دربارهٔ بلوک ۴۵ دقیقه‌ای عصر و مرور هفتگی صحبت شد. پیگیری در هفتهٔ بعد.",
        acknowledged_at=utcnow() - timedelta(days=2),
        contact_completed_at=utcnow() - timedelta(days=1),
    )
    db.add_all([new_contact, completed_contact])
    db.flush()
    notification_service.notify(
        db,
        user_id=consultant.id,
        notification_type=NotificationType.PARENT_CONTACT_REQUEST,
        title="درخواست تماس جدید از والدین",
        body="ندا رضایی درخواست تماس دربارهٔ پیشرفت تحصیلی کرده است.",
        data={"contact_request_id": str(new_contact.id)},
    )
    notification_service.notify(
        db,
        user_id=consultant.id,
        notification_type=NotificationType.MISSING_REPORT_REMINDER,
        title="گزارش روزانه ثبت نشده است",
        body="سارا رضایی گزارش مطالعهٔ امروز را ثبت نکرده است.",
        data={"student_id": str(student2.id)},
    )
    db.commit()

    return {
        "seeded": True,
        "accounts": [
            {
                "username": email.split("@")[0].lower(),
                "email": email,
                "full_name": name,
                "role": role.value,
                "password": demo_password,
            }
            for email, name, role in DEMO_ACCOUNTS
        ],
        "consultant_id": str(consultant.id),
        "admin_id": str(admin.id),
    }


def ensure_seed(db: Session) -> dict:
    if settings.is_production:
        return {"seeded": False, "reason": "Demo seeding is disabled in production."}
    return seed_if_empty(db)
