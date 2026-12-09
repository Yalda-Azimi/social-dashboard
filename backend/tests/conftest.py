from __future__ import annotations

import os
import uuid
from datetime import date, time, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("JWT_SECRET", "test-secret-please-change")
os.environ.setdefault("SEED_DEMO_DATA", "false")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")

from app.core.config import get_settings

get_settings.cache_clear()

from app.core import database  # noqa: E402
from app.core.database import Base, get_db  # noqa: E402
from app.core.rate_limit import limiter  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.core.time import combine_local  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (  # noqa: E402
    AvailabilityWindow,
    ConsultantProfile,
    Institute,
    ParentProfile,
    ParentStudentLink,
    Role,
    StudentProfile,
    User,
)
from app.services import notification_service, settings_service  # noqa: E402


@pytest.fixture()
def db_engine(tmp_path):
    engine = create_engine(
        f"sqlite+pysqlite:///{tmp_path / 'test.db'}",
        connect_args={"check_same_thread": False},
    )
    # SQLite foreign keys
    from sqlalchemy import event

    @event.listens_for(engine, "connect")
    def _fk(dbapi_connection, _):
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    old_engine = database.engine
    old_session_local = database.SessionLocal
    database.engine = engine
    database.SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
        database.engine = old_engine
        database.SessionLocal = old_session_local


@pytest.fixture()
def db(db_engine):
    session = database.SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db_engine):
    limiter._events.clear()
    get_settings.cache_clear()

    def override_get_db():
        session = database.SessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def create_user(db: Session, *, email: str, full_name: str, role: Role, password: str = "Passw0rd!", institute_id=None) -> User:
    inst = db.get(Institute, institute_id) if institute_id else db.query(Institute).first()
    if inst is None:
        inst = Institute(name="Test Institute", slug=f"inst-{uuid.uuid4().hex[:6]}", timezone="Asia/Tehran")
        db.add(inst)
        db.flush()
    user = User(
        institute_id=inst.id,
        username=email.split("@")[0].lower(),
        email=email.lower(),
        full_name=full_name,
        role=role,
        password_hash=hash_password(password),
        is_active=True,
        locale="en",
    )
    db.add(user)
    db.flush()
    notification_service.get_or_create_preferences(db, user.id)
    return user


@pytest.fixture()
def seed(db):
    institute = Institute(name="Demo Institute", slug="demo", timezone="Asia/Tehran")
    db.add(institute)
    db.flush()
    admin = create_user(db, email="admin@test.edu", full_name="Admin", role=Role.ADMIN, institute_id=institute.id)
    consultant = create_user(db, email="consultant@test.edu", full_name="Consultant", role=Role.CONSULTANT, institute_id=institute.id)
    student = create_user(db, email="student@test.edu", full_name="Student", role=Role.STUDENT, institute_id=institute.id)
    student2 = create_user(db, email="student2@test.edu", full_name="Student Two", role=Role.STUDENT, institute_id=institute.id)
    parent = create_user(db, email="parent@test.edu", full_name="Parent", role=Role.PARENT, institute_id=institute.id)
    consultant.consultant_profile = ConsultantProfile(
        user_id=consultant.id,
        timezone="Asia/Tehran",
        appointment_duration_minutes=30,
        interval_minutes=30,
        minimum_booking_lead_minutes=0,
    )
    student.student_profile = StudentProfile(user_id=student.id, consultant_id=consultant.id, grade_level="12")
    student2.student_profile = StudentProfile(user_id=student2.id, consultant_id=consultant.id, grade_level="11")
    parent.parent_profile = ParentProfile(user_id=parent.id)
    db.add(ParentStudentLink(parent_id=parent.id, student_id=student.id, relationship_label="Mother", is_primary=True))
    # Availability Mon-Sun 09:00-12:00 for 60 days around now
    for weekday in range(7):
        db.add(
            AvailabilityWindow(
                consultant_id=consultant.id,
                weekday=weekday,
                start_time=time(9, 0),
                end_time=time(12, 0),
                appointment_duration_minutes=30,
                interval_minutes=30,
                timezone="Asia/Tehran",
                is_active=True,
            )
        )
    # Keep tests deterministic regardless of wall-clock time.
    from app.models import PlatformSetting
    db.add(PlatformSetting(key="student_cancel_cutoff_hours", value=0))
    db.add(PlatformSetting(key="minimum_booking_lead_minutes", value=0))
    db.commit()
    for obj in [admin, consultant, student, student2, parent]:
        db.refresh(obj)
    return {
        "admin": admin,
        "consultant": consultant,
        "student": student,
        "student2": student2,
        "parent": parent,
        "institute": institute,
    }


def login(client: TestClient, email: str, password: str = "Passw0rd!"):
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()


def auth_headers(client: TestClient, email: str, password: str = "Passw0rd!"):
    data = login(client, email, password)
    return {"Authorization": f"Bearer {data['access_token']}"}, data
