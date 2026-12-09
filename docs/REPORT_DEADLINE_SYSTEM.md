# Daily Study Report Deadline System

## Rule
- Reporting timezone: `Asia/Tehran` (configurable via `reporting_timezone`).
- A report for reporting day `D` may be submitted/edited until `D+1 03:00:00` local reporting time.
- After the deadline, normal student submission/edit is rejected by backend (`report_deadline_passed`).

## Backend enforcement
- Implemented in `backend/app/services/report_service.py` (`_deadline_for_report`, `_assert_before_deadline`).
- Applied to student create and update flows.
- Existing same-day edit rule remains (configurable) but deadline is also enforced.
- Student status endpoint: `GET /api/v1/study-reports/me/status?report_date=YYYY-MM-DD`.

## Missing-report detection
- `backend/app/services/deadline_service.py` computes missing reports after deadline.
- Idempotent: dedupes notifications by student+report_date+kind and records audit row `report_deadline.processed`.
- Startup catch-up processes recent due days (safe after downtime).
- Scheduler: `backend/app/services/scheduler_service.py` uses APScheduler cron at configured deadline hour/minute; fallback asyncio loop when APScheduler unavailable.

## Notifications
- Consultant receives `MISSING_REPORT_REMINDER` notification containing student name and report date.
- Student receives a reminder/closure notification (deduped).
- Manual "Remind missing" endpoint remains for consultant/admin.

## Manual override / audit
- Normal student API cannot bypass deadline.
- Staff/admin corrections should be handled via audited administrative flows (audit logging infrastructure present). Future UI can expose explicit audited override action.
