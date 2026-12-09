# Consultant Panel (Dr. Asef Zare / دکتر آصف زارع)

## Identity
- The consultant panel is labeled for **Dr. Asef Zare (دکتر آصف زارع)**.
- No personal medical credentials/contact/university details are fabricated; only the provided name is displayed.

## Dashboard (real backend data)
`GET /api/v1/dashboard/consultant` provides:
- total students
- today's appointments count + timeline
- upcoming appointments
- pending change requests
- today's submitted/missing report counts + missing student list
- report deadline (03:00 next day, Asia/Tehran default)
- new parent contact requests
- weekly matrix/report status

## Main flows
- **Appointments**: review today's/upcoming, confirm/complete/no-show/cancel, review change requests.
- **Availability**: weekly recurring windows (Sat–Fri), multiple windows/day, copy day, active toggle, preview slots, blocked periods.
- **Reports**: see daily submitted/missing status, review per-student reports and notes.
- **Parent contacts**: review new requests, call via device dialer, update status and outcome.
- **Students**: view assigned students and open report history.

## Access control
- Consultant endpoints are protected by role and ownership checks (`require_consultant`, `access_service`).
- Students/parents only access their own linked data.
