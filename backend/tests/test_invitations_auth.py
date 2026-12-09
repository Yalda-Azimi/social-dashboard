from __future__ import annotations

from datetime import timedelta

from app.core.time import local_date, now_utc
from app.models import ConsultantProfile, User
from tests.conftest import auth_headers, login


def _today():
    return local_date(now_utc(), "Asia/Tehran")


def _create_invitation(client, headers, **overrides):
    payload = {"type": "student_enrollment", "expires_in_days": 7}
    payload.update(overrides)
    res = client.post("/api/v1/invitations", headers=headers, json=payload)
    assert res.status_code == 201, res.text
    return res.json()


def test_student_invitation_activation_is_single_use(client, seed):
    consultant_headers, _ = auth_headers(client, "consultant@test.edu")
    invitation = _create_invitation(
        client, consultant_headers, full_name="New Student", grade_level="10"
    )
    assert invitation["code"]
    assert invitation["status"] == "active"
    # The plaintext secret must never appear in the list payload.
    listed = client.get("/api/v1/invitations", headers=consultant_headers)
    assert listed.status_code == 200
    assert all("code" not in item for item in listed.json()["items"])

    activation = client.post(
        "/api/v1/auth/activate",
        json={
            "code": invitation["code"],
            "username": "new.student",
            "full_name": "New Student",
            "password": "Newpass123!",
            "locale": "en",
        },
    )
    assert activation.status_code == 201, activation.text
    body = activation.json()
    assert body["user"]["role"] == "student"
    assert body["user"]["username"] == "new.student"
    assert len(body["recovery_codes"]) == 8

    login_res = client.post(
        "/api/v1/auth/login",
        json={"username": "new.student", "password": "Newpass123!"},
    )
    assert login_res.status_code == 200, login_res.text

    replay = client.post(
        "/api/v1/auth/activate",
        json={
            "code": invitation["code"],
            "username": "another.student",
            "full_name": "Another Student",
            "password": "Newpass123!",
        },
    )
    assert replay.status_code == 422, replay.text
    assert replay.json()["error"]["code"] == "invalid_invitation"


def test_revoked_invitation_cannot_be_used(client, seed):
    consultant_headers, _ = auth_headers(client, "consultant@test.edu")
    invitation = _create_invitation(client, consultant_headers, full_name="Revoked Student")
    revoke = client.post(
        f"/api/v1/invitations/{invitation['id']}/revoke", headers=consultant_headers
    )
    assert revoke.status_code == 200, revoke.text
    assert revoke.json()["status"] == "revoked"

    activation = client.post(
        "/api/v1/auth/activate",
        json={
            "code": invitation["code"],
            "username": "revoked.student",
            "full_name": "Revoked Student",
            "password": "Newpass123!",
        },
    )
    assert activation.status_code == 422, activation.text
    assert activation.json()["error"]["code"] == "invalid_invitation"


def test_parent_link_invitation_links_existing_parent(client, seed):
    consultant_headers, _ = auth_headers(client, "consultant@test.edu")
    invitation = _create_invitation(
        client,
        consultant_headers,
        type="parent_link",
        student_id=str(seed["student2"].id),
    )
    parent_headers, _ = auth_headers(client, "parent@test.edu")
    linked = client.post(
        "/api/v1/parents/link",
        headers=parent_headers,
        json={"code": invitation["code"], "relationship_label": "Father"},
    )
    assert linked.status_code == 200, linked.text
    assert linked.json()["student_id"] == str(seed["student2"].id)

    children = client.get("/api/v1/parents/children", headers=parent_headers)
    assert children.status_code == 200
    ids = {child["id"] for child in children.json()}
    assert str(seed["student2"].id) in ids

    # A student cannot redeem a parent-link invitation.
    student_headers, _ = auth_headers(client, "student@test.edu")
    forbidden = client.post(
        "/api/v1/parents/link",
        headers=student_headers,
        json={"code": invitation["code"], "relationship_label": "Sibling"},
    )
    assert forbidden.status_code == 403


def test_admin_password_reset_invitation_rotates_password(client, seed):
    admin_headers, _ = auth_headers(client, "admin@test.edu")
    created = client.post(
        f"/api/v1/admin/users/{seed['student'].id}/reset-invitation",
        headers=admin_headers,
    )
    assert created.status_code in (200, 201), created.text
    code = created.json()["code"]

    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"code": code, "new_password": "Resetpass123!"},
    )
    assert reset.status_code == 200, reset.text

    old_login = client.post(
        "/api/v1/auth/login",
        json={"username": "student", "password": "Passw0rd!"},
    )
    assert old_login.status_code == 401
    new_login = client.post(
        "/api/v1/auth/login",
        json={"username": "student", "password": "Resetpass123!"},
    )
    assert new_login.status_code == 200, new_login.text

    replay = client.post(
        "/api/v1/auth/reset-password",
        json={"code": code, "new_password": "Resetpass456!"},
    )
    assert replay.status_code == 422


def test_recovery_code_resets_password_once(client, seed):
    consultant_headers, _ = auth_headers(client, "consultant@test.edu")
    invitation = _create_invitation(client, consultant_headers, full_name="Recovery Student")
    activation = client.post(
        "/api/v1/auth/activate",
        json={
            "code": invitation["code"],
            "username": "recover.student",
            "full_name": "Recovery Student",
            "password": "Newpass123!",
            "locale": "en",
        },
    )
    assert activation.status_code == 201, activation.text
    code = activation.json()["recovery_codes"][0]

    recovered = client.post(
        "/api/v1/auth/recover",
        json={
            "username": "recover.student",
            "recovery_code": code,
            "new_password": "Recovered123!",
        },
    )
    assert recovered.status_code == 200, recovered.text

    # The same recovery code must not work twice.
    replay = client.post(
        "/api/v1/auth/recover",
        json={
            "username": "recover.student",
            "recovery_code": code,
            "new_password": "Recovered456!",
        },
    )
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "invalid_recovery"


def test_session_listing_and_revocation(client, seed):
    headers, data = auth_headers(client, "student@test.edu")
    sessions = client.get("/api/v1/auth/sessions", headers=headers)
    assert sessions.status_code == 200
    items = sessions.json()["items"]
    assert items and any(item["current"] for item in items)
    current = next(item for item in items if item["current"])

    revoked = client.delete(
        f"/api/v1/auth/sessions/{current['id']}", headers=headers
    )
    assert revoked.status_code == 200

    refreshed = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": data["refresh_token"]}
    )
    assert refreshed.status_code == 401


def test_parent_visibility_masks_metrics(client, seed):
    student_headers, _ = auth_headers(client, "student@test.edu")
    today = _today()
    created = client.post(
        "/api/v1/study-reports",
        headers=student_headers,
        json={
            "report_date": today.isoformat(),
            "study_minutes": 120,
            "multiple_choice_count": 40,
            "descriptive_count": 5,
            "notes": "Student private note",
            "subjects": [{"subject_name": "Math", "minutes": 60}],
        },
    )
    assert created.status_code == 201, created.text

    consultant = seed["consultant"]
    profile = consultant.consultant_profile or ConsultantProfile(user_id=consultant.id)
    profile.parent_can_view_study_minutes = False
    profile.parent_can_view_test_counts = False
    profile.parent_can_view_notes = False
    profile.parent_can_view_subjects = False
    profile.parent_can_view_appointments = False
    seed["consultant"].consultant_profile = profile
    from app.core.database import SessionLocal

    db = SessionLocal()
    try:
        db.merge(profile)
        db.commit()
    finally:
        db.close()

    parent_headers, _ = auth_headers(client, "parent@test.edu")
    reports = client.get(
        f"/api/v1/parents/children/{seed['student'].id}/reports",
        headers=parent_headers,
    )
    assert reports.status_code == 200, reports.text
    item = reports.json()["items"][0]
    assert item["study_minutes"] is None
    assert item["multiple_choice_count"] is None
    assert item["descriptive_count"] is None
    assert item["notes"] is None
    assert item["subjects"] == []
    assert item["details_visibility"]["study_minutes"] is False
    assert item["details_visibility"]["test_counts"] is False

    weekly = client.get(
        f"/api/v1/parents/children/{seed['student'].id}/weekly",
        headers=parent_headers,
    )
    assert weekly.status_code == 200, weekly.text
    body = weekly.json()
    assert body["summary"]["study_minutes"] is None
    assert body["summary"]["multiple_choice_count"] is None
    assert all(day["study_minutes"] is None for day in body["days"])
