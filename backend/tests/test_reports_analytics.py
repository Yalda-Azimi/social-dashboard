from __future__ import annotations

from datetime import timedelta

from app.core.time import local_date, now_utc, week_bounds
from tests.conftest import auth_headers


def _today():
    return local_date(now_utc(), "Asia/Tehran")


def _report_payload(report_date, *, minutes=90, notes=None, subjects=None):
    return {
        "report_date": report_date.isoformat(),
        "study_minutes": minutes,
        "multiple_choice_count": 20,
        "descriptive_count": 4,
        "notes": notes,
        "subjects": subjects or [{"subject_name": "Math", "minutes": min(40, minutes)}],
    }


def test_student_can_submit_and_edit_same_day_report(client, seed):
    headers, _ = auth_headers(client, "student@test.edu")
    today = _today()
    created = client.post(
        "/api/v1/study-reports",
        headers=headers,
        json=_report_payload(today, notes="Daily work"),
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["can_edit"] is True
    assert body["notes"] == "Daily work"
    report_id = body["id"]

    updated = client.put(
        f"/api/v1/study-reports/{report_id}",
        headers=headers,
        json=_report_payload(today, minutes=120, notes="Updated work"),
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["study_minutes"] == 120
    assert updated.json()["notes"] == "Updated work"

    duplicate = client.post(
        "/api/v1/study-reports", headers=headers, json=_report_payload(today)
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "duplicate_report"


def test_backdated_report_cannot_be_edited_under_same_day_rule(client, seed, monkeypatch):
    headers, _ = auth_headers(client, "student2@test.edu")
    from datetime import datetime
    from zoneinfo import ZoneInfo
    import app.services.report_service as report_service

    tz = ZoneInfo("Asia/Tehran")
    yesterday = _today() - timedelta(days=1)
    # Submit while still within deadline (yesterday's deadline is today 03:00 Tehran).
    monkeypatch.setattr(report_service, "now_utc", lambda: datetime(yesterday.year, yesterday.month, yesterday.day, 20, 0, tzinfo=tz).astimezone(ZoneInfo("UTC")))
    created = client.post(
        "/api/v1/study-reports", headers=headers, json=_report_payload(yesterday)
    )
    assert created.status_code == 201, created.text
    # Move to next day after deadline/same-day window; editing should be blocked.
    today = _today()
    monkeypatch.setattr(report_service, "now_utc", lambda: datetime(today.year, today.month, today.day, 12, 0, tzinfo=tz).astimezone(ZoneInfo("UTC")))
    assert created.json()["can_edit"] is False
    edited = client.put(
        f"/api/v1/study-reports/{created.json()['id']}",
        headers=headers,
        json=_report_payload(yesterday, minutes=150),
    )
    assert edited.status_code == 409
    assert edited.json()["error"]["code"] in ("edit_window_closed", "report_deadline_passed")


def test_future_and_subject_over_total_reports_are_rejected(client, seed):
    headers, _ = auth_headers(client, "student@test.edu")
    future = client.post(
        "/api/v1/study-reports",
        headers=headers,
        json=_report_payload(_today() + timedelta(days=1)),
    )
    assert future.status_code == 422
    assert future.json()["error"]["code"] == "future_report"

    invalid = client.post(
        "/api/v1/study-reports",
        headers=headers,
        json=_report_payload(
            _today(), minutes=30, subjects=[{"subject_name": "Math", "minutes": 45}]
        ),
    )
    assert invalid.status_code == 422


def test_parent_sees_only_permitted_report_details(client, seed):
    student_headers, _ = auth_headers(client, "student@test.edu")
    today = _today()
    report = client.post(
        "/api/v1/study-reports",
        headers=student_headers,
        json=_report_payload(today, notes="Student note", subjects=[{"subject_name": "Physics", "minutes": 30}]),
    )
    assert report.status_code == 201, report.text
    report_id = report.json()["id"]

    consultant_headers, _ = auth_headers(client, "consultant@test.edu")
    private = client.patch(
        f"/api/v1/study-reports/{report_id}/private-notes",
        headers=consultant_headers,
        json={"notes": "Private consultant note"},
    )
    assert private.status_code == 200, private.text
    assert private.json()["consultant_private_notes"] == "Private consultant note"

    parent_headers, _ = auth_headers(client, "parent@test.edu")
    parent_view = client.get(
        f"/api/v1/parents/children/{seed['student'].id}/reports", headers=parent_headers
    )
    assert parent_view.status_code == 200, parent_view.text
    item = parent_view.json()["items"][0]
    assert item["notes"] is None
    assert item["subjects"] == [{"subject_name": "Physics", "minutes": 30}]
    assert "consultant_private_notes" not in item
    assert item["details_visibility"]["notes"] is False
    assert item["details_visibility"]["subjects"] is True
    assert item["details_visibility"]["consultant_private_notes"] is False

    admin_headers, _ = auth_headers(client, "admin@test.edu")
    toggled = client.patch(
        "/api/v1/settings", headers=admin_headers, json={"parent_can_view_notes": True}
    )
    assert toggled.status_code == 200, toggled.text
    parent_view2 = client.get(
        f"/api/v1/parents/children/{seed['student'].id}/reports", headers=parent_headers
    )
    assert parent_view2.json()["items"][0]["notes"] == "Student note"
    assert parent_view2.json()["items"][0]["details_visibility"]["notes"] is True



def test_report_submission_deadline_3am_next_day(client, seed, monkeypatch):
    headers, _ = auth_headers(client, "student@test.edu")
    from datetime import datetime
    from zoneinfo import ZoneInfo
    import app.services.report_service as report_service

    tz = ZoneInfo("Asia/Tehran")
    today = _today()
    yesterday = today - timedelta(days=1)

    # Before deadline (02:59 Tehran next day for yesterday report) => allowed.
    monkeypatch.setattr(
        report_service,
        "now_utc",
        lambda: datetime(today.year, today.month, today.day, 2, 59, tzinfo=tz).astimezone(ZoneInfo("UTC")),
    )
    created = client.post("/api/v1/study-reports", headers=headers, json=_report_payload(yesterday, notes="Late but allowed"))
    assert created.status_code == 201, created.text

    # After deadline (03:00 Tehran) => rejected.
    monkeypatch.setattr(
        report_service,
        "now_utc",
        lambda: datetime(today.year, today.month, today.day, 3, 0, tzinfo=tz).astimezone(ZoneInfo("UTC")),
    )
    blocked = client.post("/api/v1/study-reports", headers=headers, json=_report_payload(today - timedelta(days=2)))
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["error"]["code"] == "report_deadline_passed"

def test_weekly_matrix_distinguishes_missing_from_zero(client, seed, monkeypatch):
    student_headers, _ = auth_headers(client, "student@test.edu")
    from datetime import datetime
    from zoneinfo import ZoneInfo
    import app.services.report_service as report_service

    tz = ZoneInfo("Asia/Tehran")
    today = _today()
    current_start, _ = week_bounds(today, 6)
    prior_start = current_start - timedelta(days=7)
    zero_date = prior_start
    missing_date = prior_start + timedelta(days=1)

    # Submit historical report while deadline is still open for that report date.
    monkeypatch.setattr(
        report_service,
        "now_utc",
        lambda: datetime(zero_date.year, zero_date.month, zero_date.day, 20, 0, tzinfo=tz).astimezone(ZoneInfo("UTC")),
    )
    created = client.post(
        "/api/v1/study-reports",
        headers=student_headers,
        json=_report_payload(zero_date, minutes=0, subjects=[]),
    )
    assert created.status_code == 201, created.text
    # Return to present for analytics queries.
    monkeypatch.setattr(
        report_service,
        "now_utc",
        lambda: datetime(today.year, today.month, today.day, 12, 0, tzinfo=tz).astimezone(ZoneInfo("UTC")),
    )

    weekly = client.get(
        "/api/v1/analytics/me/weekly",
        headers=student_headers,
        params={"week_start": prior_start.isoformat()},
    )
    assert weekly.status_code == 200, weekly.text
    days = {day["date"]: day for day in weekly.json()["days"]}
    assert days[zero_date.isoformat()]["status"] == "submitted"
    assert days[zero_date.isoformat()]["study_minutes"] == 0
    assert days[missing_date.isoformat()]["status"] == "missing"
    assert days[missing_date.isoformat()]["study_minutes"] is None
    assert weekly.json()["summary"]["study_minutes"] == 0
    assert weekly.json()["summary"]["submitted_count"] == 1
    assert weekly.json()["summary"]["missing_count"] >= 1
    assert weekly.json()["summary"]["average_minutes_per_submitted_day"] == 0.0


def test_consultant_analytics_matrix_and_daily_status(client, seed):
    headers, _ = auth_headers(client, "consultant@test.edu")
    matrix = client.get("/api/v1/analytics/weekly-matrix", headers=headers)
    assert matrix.status_code == 200, matrix.text
    ids = {row["student"]["id"] for row in matrix.json()["rows"]}
    assert {str(seed["student"].id), str(seed["student2"].id)} <= ids

    daily = client.get(
        "/api/v1/analytics/daily-status",
        headers=headers,
        params={"report_date": _today().isoformat()},
    )
    assert daily.status_code == 200, daily.text
    assert daily.json()["total_students"] == 2
    assert daily.json()["submitted_count"] + daily.json()["missing_count"] == 2


def test_student_cannot_read_another_students_report(client, seed):
    headers, _ = auth_headers(client, "student@test.edu")
    created = client.post(
        "/api/v1/study-reports",
        headers=headers,
        json=_report_payload(_today()),
    )
    assert created.status_code == 201
    other_headers, _ = auth_headers(client, "student2@test.edu")
    res = client.get(f"/api/v1/study-reports/{created.json()['id']}", headers=other_headers)
    assert res.status_code == 403


def test_ai_summary_falls_back_without_mutating_data(client, seed):
    headers, _ = auth_headers(client, "student@test.edu")
    created = client.post(
        "/api/v1/study-reports",
        headers=headers,
        json=_report_payload(_today(), notes="Stable data"),
    )
    assert created.status_code == 201
    report_id = created.json()["id"]

    consultant_headers, _ = auth_headers(client, "consultant@test.edu")
    summary = client.post(
        f"/api/v1/ai/study-reports/{report_id}/summary", headers=consultant_headers
    )
    assert summary.status_code == 200, summary.text
    body = summary.json()
    assert body["provider"] == "deterministic"
    assert body["is_ai_generated"] is False
    assert "Stable data" not in body["summary"]  # notes are not sent to the summarizer
    assert body["suggestions"]

    after = client.get(f"/api/v1/study-reports/{report_id}", headers=headers)
    assert after.status_code == 200
    assert after.json()["notes"] == "Stable data"
    assert after.json()["study_minutes"] == 90

    availability = client.get("/api/v1/ai/availability", headers=headers)
    assert availability.status_code == 200
    assert availability.json()["enabled"] is True
