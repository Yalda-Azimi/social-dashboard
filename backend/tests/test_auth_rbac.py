from __future__ import annotations

from app.models import Role
from tests.conftest import auth_headers, login


def test_login_returns_tokens_and_current_user(client, seed):
    data = login(client, "student@test.edu")
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == "student@test.edu"
    assert data["user"]["role"] == "student"
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["full_name"] == "Student"


def test_invalid_credentials_and_inactive_account_are_rejected(client, seed):
    assert client.post(
        "/api/v1/auth/login", json={"email": "student@test.edu", "password": "wrong"}
    ).status_code == 401

    from app.core.database import SessionLocal
    from app.models import User

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "student2@test.edu").one()
        user.is_active = False
        db.commit()
    finally:
        db.close()
    res = client.post(
        "/api/v1/auth/login", json={"email": "student2@test.edu", "password": "Passw0rd!"}
    )
    assert res.status_code == 401


def test_refresh_rotation_invalidates_old_token_and_logout(client, seed):
    data = login(client, "student@test.edu")
    refreshed = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": data["refresh_token"]}
    )
    assert refreshed.status_code == 200, refreshed.text
    new_pair = refreshed.json()
    assert new_pair["refresh_token"] != data["refresh_token"]

    reused = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": data["refresh_token"]}
    )
    assert reused.status_code == 401

    logged_out = client.post(
        "/api/v1/auth/logout", json={"refresh_token": new_pair["refresh_token"]}
    )
    assert logged_out.status_code == 200
    after_logout = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": new_pair["refresh_token"]}
    )
    assert after_logout.status_code == 401


def test_rbac_blocks_wrong_roles(client, seed):
    student_headers, _ = auth_headers(client, "student@test.edu")
    parent_headers, _ = auth_headers(client, "parent@test.edu")
    consultant_headers, _ = auth_headers(client, "consultant@test.edu")
    admin_headers, _ = auth_headers(client, "admin@test.edu")

    assert client.get("/api/v1/admin/users", headers=student_headers).status_code == 403
    assert client.get("/api/v1/admin/users", headers=consultant_headers).status_code == 403
    assert client.get("/api/v1/admin/users", headers=admin_headers).status_code == 200
    assert client.post(
        "/api/v1/study-reports",
        headers=consultant_headers,
        json={"report_date": "2026-01-01", "study_minutes": 1},
    ).status_code == 403
    assert client.get("/api/v1/dashboard/consultant", headers=parent_headers).status_code == 403
    assert client.get("/api/v1/analytics/weekly-matrix", headers=student_headers).status_code == 403


def test_parent_can_only_access_linked_children(client, seed):
    parent_headers, _ = auth_headers(client, "parent@test.edu")
    linked = seed["student"].id
    unlinked = seed["student2"].id

    assert client.get(f"/api/v1/parents/children/{linked}/reports", headers=parent_headers).status_code == 200
    forbidden = client.get(
        f"/api/v1/parents/children/{unlinked}/reports", headers=parent_headers
    )
    assert forbidden.status_code == 403
    forbidden_slots = client.get(
        "/api/v1/availability/slots", headers=parent_headers, params={"student_id": unlinked}
    )
    assert forbidden_slots.status_code == 403


def test_consultant_cannot_read_another_consultants_student(client, seed):
    from app.core.database import SessionLocal
    from app.models import ConsultantProfile, StudentProfile, User
    from app.services import notification_service
    from app.core.security import hash_password

    db = SessionLocal()
    try:
        other = User(
            institute_id=seed["institute"].id,
            username="other",
            email="other@test.edu",
            full_name="Other Consultant",
            role=Role.CONSULTANT,
            password_hash=hash_password("Passw0rd!"),
            is_active=True,
        )
        db.add(other)
        db.flush()
        notification_service.get_or_create_preferences(db, other.id)
        db.add(ConsultantProfile(user_id=other.id, timezone="Asia/Tehran"))
        db.commit()
    finally:
        db.close()

    headers, _ = auth_headers(client, "other@test.edu")
    res = client.get(
        f"/api/v1/study-reports/student/{seed['student'].id}", headers=headers
    )
    assert res.status_code == 403


def test_change_password_requires_current_password_and_rotates_sessions(client, seed):
    headers, data = auth_headers(client, "student@test.edu")
    wrong = client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"current_password": "nope", "new_password": "NewPass123"},
    )
    assert wrong.status_code == 401

    changed = client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"current_password": "Passw0rd!", "new_password": "NewPass123"},
    )
    assert changed.status_code == 200, changed.text
    old_refresh = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": data["refresh_token"]}
    )
    assert old_refresh.status_code == 401
    assert login(client, "student@test.edu", "NewPass123")["user"]["email"] == "student@test.edu"
