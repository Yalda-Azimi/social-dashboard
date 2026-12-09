# Project Status

## Implemented in this pass
- Phase 0 audit: `docs/CONSULTANT_PANEL_AUDIT.md`.
- Fixed test determinism for scheduling fixture (cutoff/lead settings).
- Backend report deadline enforcement (03:00 next-day Asia/Tehran, configurable) for student create/update.
- Missing-report deadline service + idempotent scheduler/catch-up + notifications/audit record.
- Consultant dashboard backend enriched with real metrics, missing-report list, deadline metadata, new contact requests.
- Consultant identity aligned to **Dr. Asef Zare / دکتر آصف زارع** in seed data and dashboard.
- Parent contact request model/API extended with priority/follow-up/internal notes (Alembic migration added).
- Mobile: consultant dashboard upgraded, new Availability management screen (weekly windows/copy/preview/blocked periods), contacts call action + status filters, i18n additions.
- Mobile API timeout message includes configured base URL hint context.

## Tests/checks run
- `backend`: `29 passed` (pytest in `.venv`) after fixes; added deadline test.
- `mobile`: `flutter analyze` clean; `flutter test` passed.

## Remaining / recommended next work
- Expose explicit audited admin/consultant manual report override endpoint/UI (backend guard exists; no dedicated override endpoint yet).
- Add richer appointment availability exceptions (date-specific exceptions) and drag/drop calendar UI.
- Add notification deep-links and unread badge in app shell.
- Add DB migration run in deployment pipeline (`alembic upgrade head`) and install APScheduler in production env if not present.
- Add integration tests for deadline scheduler job and contact priority/follow-up fields.
- Run on a real Android device with LAN `API_BASE_URL` to verify physical-device connectivity.
