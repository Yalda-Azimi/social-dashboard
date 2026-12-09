# Consultant Panel Audit (Phase 0)

Date: 2026-12-06  
Scope: existing EduBridge MVP (`mobile/` Flutter + `backend/` FastAPI/SQLAlchemy) with focus on the Consultant Panel.

## Method
- Inspected Flutter app structure, routing, session/state, API client, consultant-facing screens, and theme/widgets.
- Inspected FastAPI routes/services/models/schemas for auth/RBAC, scheduling, reports, contacts, notifications, dashboards.
- Ran static/runtime checks:
  - `mobile`: `flutter analyze` (pass), `flutter test` (pass).
  - `backend`: `./.venv/bin/python -m pytest -q` initially **3 failed / 26 passed** (scheduling change-request tests failed due to default 12h cutoff when tests run late in local day; fixture did not pin cutoff/lead settings). Fixed test fixture to pin deterministic scheduling settings; re-run pending after code changes.

## Critical / High Issues

| Severity | Issue | Affected files | Root cause | Solution |
|---|---|---|---|---|
| High | Daily report deadline rule not implemented (required: submit until 03:00 AM next day, Asia/Tehran; reject after). | `backend/app/services/report_service.py`, `backend/app/api/routes/study_reports.py`, `backend/app/schemas/study.py`, settings | Only same-day edit rule existed; creation allowed any past date up to 1 year and no 03:00 cutoff. No timezone-aware deadline enforcement. | Enforce deadline in backend (`report_date + 1 day 03:00` in reporting timezone). Reject late normal submissions with clear code. Add configurable `report_submission_deadline_hour` (default 3). Keep admin/consultant override path explicit/audited (not for normal student API). |
| High | No automatic missing-report detection at deadline; no scheduled job. | `backend/app/services/*`, `backend/app/main.py`, no scheduler module | Only manual dashboard comparison; `reminder_candidates` placeholder. No APScheduler/background worker. | Add idempotent scheduled job (APScheduler in-process) that runs at 03:00 Asia/Tehran, computes missing reports for previous reporting day, creates deduped notifications + audit/job record. Run catch-up on startup. |
| High | Consultant identity not aligned to required name. | `backend/app/services/seed_service.py`, dashboard UI | Seed/demo consultant was "دکتر لیلا حداد". Dashboard hero used generic copy. | Set consultant seed/profile to `Dr. Asef Zare` / `دکتر آصف زارع` (display name only; no fabricated bio/credentials). Show name prominently in dashboard/profile. |
| High | No weekly availability management UI (multiple windows per day, copy day, preview, block date/range, toggle). | `mobile/lib/ui/appointments_page.dart`, router/shell, no availability screen | Backend supported windows/blocked periods but Flutter exposed only slot booking and appointment list. | Add consultant Availability/Schedule screen with weekly editor, multiple windows, copy-to-day, preview generated slots, block periods, active toggle/delete. |
| High | Consultant dashboard missing required operational overview (missing-report list, pending changes, contact requests, quick actions, today's timeline with real data). | `mobile/lib/ui/dashboard_page.dart`, `backend/app/services/dashboard_service.py` | Dashboard showed limited stats and generic hero; missing report/contacts/change-request focus. | Extend dashboard payload and UI with real-data cards, today's timeline, missing reports, pending changes, new parent requests, quick actions. |
| Medium | Report management lacked daily/weekly consultant view with missing/submitted matrix and per-student drill-down. | `mobile/lib/ui/reports_page.dart`, analytics endpoints | Student/parent report list existed; consultant had only student dropdown list. | Add consultant report dashboard: daily status (green/red), weekly matrix, student detail, missing-report section, filters/search. |
| Medium | Parent contact request management missing key consultant workflow actions (native dialer, priority/follow-up fields, prominent new-request handling). | `mobile/lib/ui/contacts_page.dart`, `backend/app/models/communication.py`, schemas/services | Only status/outcome existed; no tel: launch; no priority/follow-up metadata. | Add `tel:` launch via `url_launcher` (manual). Add priority/follow-up fields where safe (nullable/migrated) or expose in UI metadata; show phone action and status workflow. Record actions in audit/notes. |
| Medium | Appointment booking UI uses "book session" but lacks clear slot states/confirmation details for student; consultant cannot manage availability from app. | `mobile/lib/ui/appointments_page.dart` | Minimal slot picker dialog. | Improve slot picker with date grouping/status, confirmation details, and consultant schedule management entry. |
| Medium | Notifications lack category filter/deep-link richness; duplicate prevention relies on callers. | `backend/app/services/notification_service.py`, `mobile/lib/ui/notifications_page.dart` | Simple list/read-all. | Add filter by type/category and dedupe keys for scheduled missing-report notifications. |
| Medium | Physical-device API timeout confusion (`10.0.2.2` default on Android). | `mobile/lib/core/api.dart` | Emulator default used on real devices; error surfaced as generic timeout. | Improve message to include base URL hint; keep configurable `--dart-define=API_BASE_URL`. (Documented for user.) |
| Low | Some UI strings hardcoded / inconsistent localization; some Persian/English mixing. | various Flutter pages | Incremental MVP. | Centralize new strings in i18n map; avoid new hardcoded strings. |
| Low | No explicit audit/log UI for scheduled deadline jobs. | backend | Not implemented. | Record `AuditLog` / job execution rows for missing-report runs. |

## Security / Data Notes
- RBAC/ownership checks exist in backend services and are generally used by routes (good baseline).
- Backend remains source of truth for scheduling conflicts (row lock + partial unique index) — keep.
- Parent report visibility is enforced server-side (good).
- Any new manual report override must be admin/consultant-only and audited.
- Do not fabricate Dr. Asef Zare personal/medical details; display name only.

## Performance / Quality Notes
- Flutter uses simple `FutureBuilder` reloads (acceptable for MVP) but some screens reload whole payloads.
- Add pagination-aware UI where lists can grow (reports/notifications already have page_size params).
- Avoid adding heavy animation loops; respect subtle transitions.

## Planned Fix Order
1. Fix deterministic test fixture (done) and re-run tests.
2. Implement report deadline (03:00 next day Asia/Tehran) + missing-report scheduler + notifications + audit.
3. Update consultant identity seed/display to Dr. Asef Zare.
4. Extend consultant dashboard backend+UI with real metrics and action panels.
5. Add availability management screen (weekly windows, copy, preview, blocked periods).
6. Upgrade reports/contacts/notifications UX.
7. Add/adjust tests and docs.
