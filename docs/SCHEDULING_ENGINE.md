# Scheduling Engine

## Source of truth
Backend (`backend/app/services/scheduling_service.py`) is the source of truth for availability, slot generation, booking, changes, and cancellation.

## Availability model
- `availability_windows`: consultant-owned recurring windows (`weekday`) or specific-date windows.
- Fields: `start_time`, `end_time`, `appointment_duration_minutes`, `interval_minutes`, `timezone`, `is_active`, optional effective date range.
- Multiple windows per weekday are supported.
- Blocked periods (`blocked_periods`) remove generated slots and prevent manual booking.

## Slot generation
- `generate_slots()` computes slots in consultant timezone.
- Slot step = `duration + interval` (independently configurable; default 20 + 20 in seed/UI guidance).
- Excludes: inactive windows, out-of-effective-range windows, blocked periods, overlapping active appointments (`pending/confirmed`).
- Past slots and slots inside minimum booking lead are excluded.

## Booking safety
- Consultant row is locked (`FOR UPDATE`) during create/manual-create/change-approval flows.
- Overlaps checked before insert.
- DB partial unique index on active appointments (`uq_appointments_active_consultant_slot`) prevents race duplicates.
- Manual consultant bookings also validate consultant-student assignment.

## Change/cancel rules
- Student can request change/cancel only for own appointment.
- Cutoff enforced by `student_cancel_cutoff_hours` (default 12, configurable).
- Change request stores preferred alternative; approval creates a replacement appointment and marks old one rescheduled (history preserved).
- Status transitions validated; terminal states protected.

## Timezone
- Stored timestamps are UTC-aware.
- Availability generation uses consultant/IANA timezone (`Asia/Tehran` default).
- APIs reject naive datetimes.

## Mobile UI
- Student: slot picker grouped by date, booking confirmation details, cancel, request change.
- Consultant: `/availability` screen manages weekly windows (add/copy/delete/toggle), preview generated slots, and blocked periods.
