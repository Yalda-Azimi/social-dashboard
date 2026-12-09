# Parent Contact Management

## Request fields
- parent, optional linked student, consultant (assigned), category, description, contact phone, preferred contact time/note.
- Added: `priority` (`normal`/`high`), `follow_up_at`, `internal_notes` (nullable, migration added).

## Workflow
Statuses: `new`, `acknowledged`, `in_progress`, `contact_completed`, `cancelled`.
- Backend enforces valid transitions (`contact_service.py`).
- Completion requires outcome notes.
- Parent is notified on status updates.

## Consultant actions (mobile)
- View request queue with status filters.
- Open phone dialer via `tel:` link (manual call only; no automatic dialing).
- Update status / record outcome notes.
- High-priority requests are visually indicated.

## API
- `POST /api/v1/contact-requests` (parent)
- `GET /api/v1/contact-requests` (role-filtered; consultants see own)
- `PATCH /api/v1/contact-requests/{id}` (consultant/admin) supports status/outcome/internal notes/follow-up/priority.
