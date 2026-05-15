# The Fiber Dad — CRM Module Design (Phase 2)

**Date:** 2026-05-15
**Sub-project:** 2 of 4 — CRM (replaces stub, builds on Phase 1 shell)
**Status:** Approved, ready for implementation planning

---

## Overview

Full CRM module replacing the Phase 1 stub. Manages the complete contact lifecycle — leads arrive from TikTok, Facebook, phone calls, website, and referrals; move through a pipeline (New → Quoted → Booked → Done); and graduate to long-term clients with full job and note history. Built on existing Contact/Job/Note SQLModels with FastAPI routes and HTMX partial updates for a fast, no-reload experience.

---

## What Was Learned in Brainstorming

| Question | Answer | Design impact |
|---|---|---|
| How do leads come in? | Mix — phone, social DMs, website | Source field required on quick-add form |
| Biggest pain point? | Pipeline visibility + losing history | Pipeline tabs + full timeline on detail page |
| Inline stage changes? | Both — quick from list AND full edit on detail | Stage badge dropdown in list + stage selector on detail |

---

## Architecture

### Files Created/Modified

```
crm/
├── models.py          UNCHANGED — Contact, Job, Note already correct
├── routes.py          REPLACE stub — full route set (see below)
└── service.py         CREATE — SQLModel CRUD layer

templates/
├── crm.html           REPLACE stub — contact list with pipeline tabs
├── crm_detail.html    CREATE — contact detail with jobs + timeline
└── partials/
    ├── contact_row.html     CREATE — single contact row (HTMX swap target)
    ├── contact_list.html    CREATE — full list body (HTMX swap on filter)
    ├── stage_badge.html     CREATE — stage badge after inline update
    ├── note_item.html       CREATE — single timeline note item
    └── job_item.html        CREATE — single job row

static/style.css       EXTEND — pipeline tabs, timeline, detail layout

tests/
└── test_crm.py        CREATE — route and service tests
```

### Request Flow

```
Browser click (stage badge ▾)
  → HTMX PATCH /crm/contact/7/stage {stage: "quoted"}
  → crm/routes.py → crm/service.py → SQLite
  → returns partials/stage_badge.html fragment
  → HTMX swaps badge in-place, no page reload
```

### Note on lead_generator.py

The existing `lead_generator.py` is a Tkinter GUI for B2B lead discovery via OpenWeb Ninja API — it is not a CRM tool and will not be wrapped. `crm/service.py` is written fresh as a clean SQLModel CRUD layer. A future enhancement could import CSV exports from the lead generator, but that is out of scope for Phase 2.

---

## Routes

| Method | Path | HTMX target | Description |
|---|---|---|---|
| GET | `/crm/` | full page | Contact list with pipeline tabs |
| GET | `/crm/?stage=new&q=john` | `#contact-list` | Filtered list (tab click or search) |
| GET | `/crm/contact/new` | `#add-contact-panel` | Slide-in add form |
| POST | `/crm/contacts` | `#contact-list` | Save new contact, return updated list |
| GET | `/crm/contact/{id}` | full page | Contact detail page |
| PATCH | `/crm/contact/{id}` | `#contact-info` | Edit contact info |
| PATCH | `/crm/contact/{id}/stage` | `#stage-badge-{id}` | Inline stage update |
| DELETE | `/crm/contact/{id}` | redirect to `/crm/` | Delete contact, redirect to list |
| POST | `/crm/contact/{id}/notes` | `#timeline` | Add note, return updated timeline |
| POST | `/crm/contact/{id}/jobs` | `#jobs-section` | Add job, return updated jobs list |
| PATCH | `/crm/contact/{id}/jobs/{job_id}` | `#job-{job_id}` | Update job status |

---

## Service Layer (crm/service.py)

Pure CRUD functions — no business logic beyond what the DB needs. Each function takes a `Session` argument for testability.

```python
# Contacts
get_contacts(session, stage=None, q=None) -> list[Contact]
get_contact(session, contact_id) -> Contact | None
create_contact(session, data: ContactCreate) -> Contact
update_contact(session, contact_id, data: ContactUpdate) -> Contact
update_stage(session, contact_id, stage: str) -> Contact
delete_contact(session, contact_id) -> None

# Jobs
get_jobs(session, contact_id) -> list[Job]
create_job(session, contact_id, data: JobCreate) -> Job
update_job_status(session, job_id, status: str) -> Job

# Notes
get_notes(session, contact_id) -> list[Note]
create_note(session, contact_id, body: str) -> Note
```

Stage changes automatically create a Note with body `"Stage changed to: {stage}"` so the timeline reflects every pipeline move.

---

## UI Design

### Contact List (crm.html)

- **Header**: title + contact counts + search input + "+ Add Contact" button
- **Pipeline tabs**: All · New · Quoted · Booked · Done · Follow-up · Clients — each shows count badge, HTMX-filters list on click
- **Contact table columns**: Name/phone · Service interest · Stage badge (▾ inline dropdown) · Follow-up date (red+⚠️ if overdue) · Source · View button
- **Add Contact panel**: slides in below header via HTMX, fields: name*, phone, email, service interest, source (dropdown), follow-up date. Saves via POST, list refreshes, panel closes.
- **Search**: debounced input (300ms), filters by name/phone/email via HTMX GET

### Contact Detail (crm_detail.html)

**Left column:**
- Contact info card: phone, email, area, service need, follow-up date (inline editable). Edit button reveals inline form.
- Jobs card: list of past/current jobs (service, quote $, status badge, date). "+ Add Job" inline form: service dropdown, quote $, scheduled date.

**Right column — Notes timeline:**
- Quick-note textarea at top: type and "Save Note" → new item prepended to timeline
- Timeline items (newest first): user notes (blue dot) and auto-logged stage changes (amber dot). Each shows timestamp + content.

**Top bar:** Contact name + status/source/added badges + "Move stage" dropdown + Delete button.

### Stage Values & Colors

| Stage | Badge color |
|---|---|
| New | Amber `#fef3c7 / #92400e` |
| Quoted | Blue `#dbeafe / #1e40af` |
| Booked | Green `#d1fae5 / #065f46` |
| Done | Purple `#f3e8ff / #6b21a8` |
| Follow-up | Red `#fee2e2 / #991b1b` |
| Client | Solid green `#f0fdf4 / #166534` |

### Source Values

TikTok · Facebook · YouTube · LinkedIn · Referral · Website · Phone · Other

---

## CSS Additions (static/style.css)

New classes needed — extend existing file, do not replace:
- `.pipeline-tabs` — flex row of stage filter buttons
- `.pipeline-tab.active` — selected tab highlight
- `.stage-badge` + `.stage-{name}` — colored pill per stage
- `.stage-dropdown` — popup on badge click
- `.timeline` — flex column
- `.timeline-item` — dot + connector + content
- `.timeline-item.auto` — amber dot for stage-change events
- `.detail-grid` — two-column layout (1fr 1.6fr)
- `.info-card`, `.jobs-card` — left column panels
- `.notes-card` — right column panel

---

## Testing (tests/test_crm.py)

- `test_get_contacts_empty` — returns empty list
- `test_create_contact` — POST saves and returns contact
- `test_filter_by_stage` — GET ?stage=new returns only new contacts
- `test_search_by_name` — GET ?q=john returns matching contacts
- `test_update_stage` — PATCH stage updates DB and auto-logs note
- `test_add_note` — POST note appears in timeline
- `test_add_job` — POST job linked to contact
- `test_contact_detail_page` — GET /crm/contact/1 returns 200 with name in HTML
- `test_delete_contact` — DELETE removes from DB

---

## Out of Scope (Phase 2)

- Bulk actions (bulk stage change, bulk delete)
- CSV import from lead_generator.py
- Email/SMS sending from detail page
- Contact photo/avatar upload
- Duplicate detection
