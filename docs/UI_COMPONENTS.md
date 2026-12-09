# UI Components / Design Notes

## Direction
- Calm education-management aesthetic (teal/sand/ink palette), RTL-ready, Persian/English.
- Reusable primitives in `mobile/lib/ui/widgets.dart`: `PageFrame`, `MetricCard`, `StatusChip`, `EmptyState`, `ErrorView`, `SectionHeader`, `InfoLine`.

## Consultant panel additions
- Dashboard: operational hero, metrics, deadline card, quick actions, today's timeline, pending changes, missing reports, recent contact requests.
- Availability page: weekday cards, window editor dialog, copy-day action, slot preview, blocked-period manager.
- Contact cards: status filters, priority indicator, native call action.

## UX/performance
- No fake loaders; real API-backed FutureBuilders with retry.
- Pull-to-refresh on major screens.
- Subtle transitions/Material motion only; no heavy animation loops.

## Config
- Mobile API base URL: `--dart-define=API_BASE_URL=http://<host>:8000/api/v1` (Android emulator default uses `10.0.2.2`).
