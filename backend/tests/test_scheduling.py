from __future__ import annotations

from datetime import datetime, time, timedelta

from sqlalchemy import select

from app.core.time import combine_local, ensure_utc, local_date, now_utc
from app.models import Appointment, AppointmentStatus, AvailabilityWindow, BlockedPeriod
from app.services import scheduling_service
from tests.conftest import auth_headers


def _next_slot(client, email="student@test.edu", days=10):
    headers, _ = auth_headers(client, email)
    start = local_date(now_utc(), "Asia/Tehran") + timedelta(days=1)
    res = client.get(
        "/api/v1/availability/slots",
        headers=headers,
        params={"from_date": start.isoformat(), "to_date": (start + timedelta(days=days)).isoformat()},
    )
    assert res.status_code == 200, res.text
    slots = res.json()["slots"]
    assert slots, "expected generated availability slots"
    return headers, slots


def test_slot_generation_respects_duration_interval_and_blocked_periods(client, seed):
    headers, _ = auth_headers(client, "consultant@test.edu")
    from app.core.database import SessionLocal

    target = local_date(now_utc(), "Asia/Tehran") + timedelta(days=4)
    db = SessionLocal()
    try:
        db.query(AvailabilityWindow).filter(
            AvailabilityWindow.consultant_id == seed["consultant"].id
        ).delete()
        db.add(
            AvailabilityWindow(
                consultant_id=seed["consultant"].id,
                weekday=target.weekday(),
                start_time=time(9, 0),
                end_time=time(11, 0),
                appointment_duration_minutes=45,
                interval_minutes=30,
                timezone="Asia/Tehran",
            )
        )
        blocked_start = combine_local(target, time(10, 15), "Asia/Tehran")
        db.add(
            BlockedPeriod(
                consultant_id=seed["consultant"].id,
                starts_at=blocked_start,
                ends_at=blocked_start + timedelta(minutes=45),
                reason="Team meeting",
            )
        )
        db.commit()
    finally:
        db.close()

    res = client.get(
        "/api/v1/availability/slots",
        headers=headers,
        params={"from_date": target.isoformat(), "to_date": target.isoformat()},
    )
    assert res.status_code == 200, res.text
    slots = res.json()["slots"]
    # 09:00 and 09:30 fit; 10:00 overlaps the blocked period.
    starts = [slot["local_start"] for slot in slots]
    assert starts == [f"{target.isoformat()}T09:00", f"{target.isoformat()}T09:30"], starts
    assert all(slot["duration_minutes"] == 45 for slot in slots)

    # The consultant's own override yields a deterministic service-level view too.
    db = SessionLocal()
    try:
        service_slots = scheduling_service.generate_slots(
            db, seed["consultant"].id, target, target, now=now_utc() - timedelta(days=1)
        )
        assert len(service_slots) == 2
        assert [s.duration_minutes for s in service_slots] == [45, 45]
    finally:
        db.close()


def test_student_booking_collision_is_rejected(client, seed):
    headers, slots = _next_slot(client)
    starts_at = slots[0]["starts_at"]
    first = client.post(
        "/api/v1/appointments/book",
        headers=headers,
        json={"starts_at": starts_at, "reason": "First booking"},
    )
    assert first.status_code == 201, first.text
    appointment = first.json()
    assert appointment["status"] == "pending"

    headers2, _ = auth_headers(client, "student2@test.edu")
    second = client.post(
        "/api/v1/appointments/book",
        headers=headers2,
        json={"starts_at": starts_at, "reason": "Collision"},
    )
    assert second.status_code == 409, second.text
    body = second.json()
    assert body["error"]["code"] == "slot_unavailable"
    assert "alternatives" in body["error"]["details"]


def test_consultant_confirmation_and_status_transitions(client, seed):
    headers, slots = _next_slot(client)
    created = client.post(
        "/api/v1/appointments/book",
        headers=headers,
        json={"starts_at": slots[0]["starts_at"], "reason": "Status test"},
    )
    assert created.status_code == 201, created.text
    appointment_id = created.json()["id"]

    consultant_headers, _ = auth_headers(client, "consultant@test.edu")
    confirmed = client.patch(
        f"/api/v1/appointments/{appointment_id}/status",
        headers=consultant_headers,
        json={"status": "confirmed", "consultant_notes": "See you then."},
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "confirmed"
    assert confirmed.json()["consultant_notes"] == "See you then."

    completed = client.patch(
        f"/api/v1/appointments/{appointment_id}/status",
        headers=consultant_headers,
        json={"status": "completed"},
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"


def test_booking_blocked_and_outside_availability_is_rejected(client, seed):
    headers, _ = auth_headers(client, "student@test.edu")
    target = local_date(now_utc(), "Asia/Tehran") + timedelta(days=3)
    outside = combine_local(target, time(18, 0), "Asia/Tehran")
    res = client.post(
        "/api/v1/appointments/book",
        headers=headers,
        json={"starts_at": outside.isoformat(), "reason": "Outside hours"},
    )
    assert res.status_code == 409, res.text
    assert res.json()["error"]["code"] == "slot_unavailable"


def test_booking_requires_timezone_aware_datetime(client, seed):
    headers, _ = auth_headers(client, "student@test.edu")
    res = client.post(
        "/api/v1/appointments/book",
        headers=headers,
        json={"starts_at": "2030-01-01T09:00:00"},
    )
    assert res.status_code == 422


def test_change_request_approval_creates_replacement_and_releases_old_slot(client, seed):
    headers, slots = _next_slot(client)
    created = client.post(
        "/api/v1/appointments/book",
        headers=headers,
        json={"starts_at": slots[0]["starts_at"], "reason": "Change test"},
    )
    assert created.status_code == 201, created.text
    appointment_id = created.json()["id"]

    consultant_headers, _ = auth_headers(client, "consultant@test.edu")
    assert client.patch(
        f"/api/v1/appointments/{appointment_id}/status",
        headers=consultant_headers,
        json={"status": "confirmed"},
    ).status_code == 200

    options = client.get(
        f"/api/v1/appointments/{appointment_id}/change-options",
        headers=headers,
        params={"days": 20},
    )
    assert options.status_code == 200, options.text
    replacement = options.json()["options"][0]
    assert replacement["starts_at"] != slots[0]["starts_at"]

    requested = client.post(
        f"/api/v1/appointments/{appointment_id}/change-request",
        headers=headers,
        json={"preferred_starts_at": replacement["starts_at"], "note": "Conflict"},
    )
    assert requested.status_code == 201, requested.text
    change_id = requested.json()["id"]
    assert requested.json()["status"] == "pending"

    approved = client.post(
        f"/api/v1/appointment-changes/{change_id}/approve",
        headers=consultant_headers,
        json={"consultant_note": "Moved."},
    )
    assert approved.status_code == 200, approved.text
    body = approved.json()
    assert body["status"] == "confirmed"
    assert body["starts_at"] == replacement["starts_at"]
    assert body["id"] != appointment_id

    from app.core.database import SessionLocal

    db = SessionLocal()
    try:
        old = db.get(Appointment, __import__("uuid").UUID(appointment_id))
        assert old.status == AppointmentStatus.CANCELLED
        assert old.cancellation_reason == "Rescheduled to a new appointment."
        assert old.change_requests[0].status.value == "approved"
    finally:
        db.close()

    # The old slot is immediately bookable again (partial unique index excludes cancellations).
    again = client.post(
        "/api/v1/appointments/book",
        headers=headers,
        json={"starts_at": slots[0]["starts_at"], "reason": "Reuse old slot"},
    )
    assert again.status_code == 201, again.text


def test_change_request_rejection_restores_original_status(client, seed):
    headers, slots = _next_slot(client)
    created = client.post(
        "/api/v1/appointments/book",
        headers=headers,
        json={"starts_at": slots[0]["starts_at"], "reason": "Reject test"},
    )
    appointment_id = created.json()["id"]
    consultant_headers, _ = auth_headers(client, "consultant@test.edu")
    client.patch(
        f"/api/v1/appointments/{appointment_id}/status",
        headers=consultant_headers,
        json={"status": "confirmed"},
    )
    options = client.get(
        f"/api/v1/appointments/{appointment_id}/change-options", headers=headers
    ).json()["options"]
    change = client.post(
        f"/api/v1/appointments/{appointment_id}/change-request",
        headers=headers,
        json={"preferred_starts_at": options[0]["starts_at"]},
    )
    assert change.status_code == 201, change.text

    rejected = client.post(
        f"/api/v1/appointment-changes/{change.json()['id']}/reject",
        headers=consultant_headers,
        json={"consultant_note": "Cannot move."},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "rejected"

    detail = client.get(
        f"/api/v1/appointments/{appointment_id}", headers=headers
    )
    assert detail.status_code == 200
    assert detail.json()["status"] == "confirmed"
    assert detail.json()["pending_change_request"] is None


def test_duplicate_pending_change_request_is_rejected(client, seed):
    headers, slots = _next_slot(client)
    created = client.post(
        "/api/v1/appointments/book",
        headers=headers,
        json={"starts_at": slots[0]["starts_at"]},
    )
    appointment_id = created.json()["id"]
    options = client.get(
        f"/api/v1/appointments/{appointment_id}/change-options", headers=headers
    ).json()["options"]
    first = client.post(
        f"/api/v1/appointments/{appointment_id}/change-request",
        headers=headers,
        json={"preferred_starts_at": options[0]["starts_at"]},
    )
    assert first.status_code == 201, first.text
    second = client.post(
        f"/api/v1/appointments/{appointment_id}/change-request",
        headers=headers,
        json={"preferred_starts_at": options[1]["starts_at"]},
    )
    assert second.status_code == 409
