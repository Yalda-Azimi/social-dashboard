from __future__ import annotations

from tests.conftest import auth_headers, login


def test_parent_contact_request_workflow_and_notifications(client, seed):
    parent_headers, _ = auth_headers(client, "parent@test.edu")
    created = client.post(
        "/api/v1/contact-requests",
        headers=parent_headers,
        json={
            "category": "academic_progress",
            "student_id": str(seed["student"].id),
            "description": "I would like to discuss the study plan and exam preparation.",
            "contact_phone": "+98 912 000 0004",
        },
    )
    assert created.status_code == 201, created.text
    contact = created.json()
    assert contact["status"] == "new"
    assert contact["student"]["id"] == str(seed["student"].id)

    consultant_headers, _ = auth_headers(client, "consultant@test.edu")
    listed = client.get("/api/v1/contact-requests", headers=consultant_headers)
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    acknowledged = client.patch(
        f"/api/v1/contact-requests/{contact['id']}",
        headers=consultant_headers,
        json={"status": "acknowledged"},
    )
    assert acknowledged.status_code == 200, acknowledged.text
    assert acknowledged.json()["acknowledged_at"] is not None

    premature = client.patch(
        f"/api/v1/contact-requests/{contact['id']}",
        headers=consultant_headers,
        json={"status": "contact_completed"},
    )
    assert premature.status_code == 422

    completed = client.patch(
        f"/api/v1/contact-requests/{contact['id']}",
        headers=consultant_headers,
        json={
            "status": "contact_completed",
            "outcome_notes": "Called the parent and updated the weekly plan.",
        },
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["status"] == "contact_completed"
    assert completed.json()["contact_completed_at"] is not None

    parent_notifications = client.get("/api/v1/notifications", headers=parent_headers)
    assert parent_notifications.status_code == 200
    assert parent_notifications.json()["total"] >= 2

    unread = parent_notifications.json()["unread_count"]
    assert unread >= 1
    first_id = parent_notifications.json()["items"][0]["id"]
    assert client.post(
        f"/api/v1/notifications/{first_id}/read", headers=parent_headers
    ).status_code == 200
    assert client.post("/api/v1/notifications/read-all", headers=parent_headers).status_code == 200
    assert client.get(
        "/api/v1/notifications/unread-count", headers=parent_headers
    ).json()["unread_count"] == 0


def test_parent_cannot_modify_or_view_another_parents_contact_request(client, seed):
    parent_headers, _ = auth_headers(client, "parent@test.edu")
    created = client.post(
        "/api/v1/contact-requests",
        headers=parent_headers,
        json={
            "category": "general_consultation",
            "description": "A question about scheduling and upcoming sessions.",
            "contact_phone": "+98 912 111 1111",
        },
    )
    assert created.status_code == 201, created.text
    forbidden_patch = client.patch(
        f"/api/v1/contact-requests/{created.json()['id']}",
        headers=parent_headers,
        json={"status": "acknowledged"},
    )
    assert forbidden_patch.status_code == 403

    student_headers, _ = auth_headers(client, "student@test.edu")
    assert client.get(
        f"/api/v1/contact-requests/{created.json()['id']}", headers=student_headers
    ).status_code == 403


def test_admin_user_management_and_link_candidates(client, seed):
    admin_headers, _ = auth_headers(client, "admin@test.edu")
    created = client.post(
        "/api/v1/admin/users",
        headers=admin_headers,
        json={
            "email": "newstudent@test.edu",
            "full_name": "New Student",
            "password": "Start1234!",
            "role": "student",
            "consultant_id": str(seed["consultant"].id),
            "grade_level": "Grade 11",
        },
    )
    assert created.status_code == 201, created.text
    new_user = created.json()
    assert new_user["role"] == "student"
    assert new_user["is_active"] is True

    updated = client.patch(
        f"/api/v1/admin/users/{new_user['id']}",
        headers=admin_headers,
        json={"is_active": False, "full_name": "Disabled Student"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["is_active"] is False
    assert updated.json()["full_name"] == "Disabled Student"

    assert client.post(
        "/api/v1/auth/login",
        json={"email": "newstudent@test.edu", "password": "Start1234!"},
    ).status_code == 401

    stats = client.get("/api/v1/admin/stats", headers=admin_headers)
    assert stats.status_code == 200
    assert stats.json()["total_users"] >= 5

    links = client.get("/api/v1/admin/parent-links", headers=admin_headers)
    assert links.status_code == 200
    assert len(links.json()) == 1

    candidates = client.get("/api/v1/admin/link-candidates", headers=admin_headers)
    assert candidates.status_code == 200
    assert any(item["id"] == str(seed["parent"].id) for item in candidates.json()["parents"])


def test_admin_can_create_and_remove_parent_link(client, seed):
    admin_headers, _ = auth_headers(client, "admin@test.edu")
    created = client.post(
        "/api/v1/admin/parent-links",
        headers=admin_headers,
        json={
            "parent_id": str(seed["parent"].id),
            "student_id": str(seed["student2"].id),
            "relationship_label": "Guardian",
            "is_primary": False,
        },
    )
    assert created.status_code == 201, created.text
    link_id = created.json()["id"]
    assert created.json()["student_id"] == str(seed["student2"].id)
    assert created.json()["student_name"] == "Student Two"

    parent_headers, _ = auth_headers(client, "parent@test.edu")
    children = client.get("/api/v1/parents/children", headers=parent_headers)
    assert children.status_code == 200
    assert len(children.json()) == 2

    removed = client.delete(f"/api/v1/admin/parent-links/{link_id}", headers=admin_headers)
    assert removed.status_code == 200
    children_after = client.get("/api/v1/parents/children", headers=parent_headers)
    assert len(children_after.json()) == 1


def test_settings_require_admin_and_validate_timezone(client, seed):
    consultant_headers, _ = auth_headers(client, "consultant@test.edu")
    assert client.get("/api/v1/settings", headers=consultant_headers).status_code == 403
    admin_headers, _ = auth_headers(client, "admin@test.edu")
    assert client.get("/api/v1/settings", headers=admin_headers).status_code == 200
    invalid = client.patch(
        "/api/v1/settings",
        headers=admin_headers,
        json={"reporting_timezone": "Mars/Olympus"},
    )
    assert invalid.status_code == 422
    valid = client.patch(
        "/api/v1/settings",
        headers=admin_headers,
        json={"reporting_timezone": "UTC", "week_start_day": 0},
    )
    assert valid.status_code == 200, valid.text
    assert valid.json()["reporting_timezone"] == "UTC"


def test_notification_preferences_update(client, seed):
    headers, _ = auth_headers(client, "student@test.edu")
    current = client.get("/api/v1/users/me/notification-preferences", headers=headers)
    assert current.status_code == 200
    payload = current.json()
    payload["report_updates"] = False
    updated = client.patch(
        "/api/v1/users/me/notification-preferences", headers=headers, json=payload
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["report_updates"] is False
