# The Fiber Dad — Calendar Widget Design (Phase 5)

**Date:** 2026-05-16
**Sub-project:** 5 — Calendar widget on home dashboard + Google Calendar sync
**Status:** Approved, ready for implementation planning

---

## Overview

Add a "This Week" 7-day calendar strip to the existing home dashboard, below the 4 stat cards. Shows scheduled social posts, CRM follow-up dates, and job appointments from the dashboard database — plus real Google Calendar events via a new read-only OAuth connection. Color-coded pills per event type. Clicking a pill links back to its source.

---

## What Gets Shown

| Color | Event type | Source |
|---|---|---|
| Purple | Scheduled social post | `Post` table, `status="scheduled"`, `scheduled_at` in current week |
| Red | CRM follow-up due | `Contact` table, `status="lead"`, `next_followup` in current week |
| Green | Job appointment | `Job` table, `status="booked"`, `scheduled_date` in current week |
| Blue | Google Calendar event | Google Calendar API, primary calendar, current week |

Today's column is highlighted. Each pill shows a short label (contact name, post title, event summary). Clicking a pill navigates to: `/crm/contact/{id}` for follow-ups, `/social/` for posts, `/crm/contact/{job.contact_id}` for jobs, or the Google Calendar event URL for GCal events.

---

## Architecture

### New Files

```
calendar/
├── __init__.py    CREATE — empty
├── routes.py      CREATE — GET /calendar/week (HTMX partial endpoint)
└── service.py     CREATE — query DB events + Google Calendar API for current week

templates/partials/
└── week_strip.html  CREATE — 7-day strip HTML partial

main.py            MODIFY — include calendar router
templates/dashboard.html  MODIFY — add HTMX placeholder for week strip
```

### Data Flow

```
Browser loads /
  → dashboard.html renders immediately with 4 stat cards
  → <div hx-get="/calendar/week" hx-trigger="load"> fires async
  → GET /calendar/week → calendar/service.py
      → query DB for this week's posts/follow-ups/jobs
      → call Google Calendar API (if token exists) for this week's events
  → return week_strip.html partial
  → HTMX swaps strip into page
```

---

## Google Calendar OAuth

### New auth routes (add to social/auth.py)

```
GET /auth/connect/google_calendar   → redirect to Google OAuth with calendar.readonly scope
GET /auth/callback/google_calendar  → exchange code, store PlatformToken(platform="google_calendar")
POST /auth/disconnect/google_calendar → delete token
```

Scope: `https://www.googleapis.com/auth/calendar.readonly`

Reuses existing `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `BASE_URL` from config. Callback URL: `https://dashboard.thefiberdad.com/auth/callback/google_calendar`. **Required before connecting:** add this URI to the existing Google Cloud project's OAuth credentials at console.cloud.google.com → APIs & Services → Credentials → edit the existing OAuth client → add the redirect URI.

Stored as `PlatformToken(platform="google_calendar")` — same table as Facebook/YouTube/LinkedIn tokens. `page_name` set to the Google account email.

### Settings page

Add a 4th platform card to `templates/settings_connections.html` for "Google Calendar" — same connect/disconnect pattern as other platforms.

---

## Service Layer (calendar/service.py)

```python
def get_week_events(session, google_token=None) -> dict[str, list[dict]]:
    """Returns {date_str: [event_dict, ...]} for current Mon–Sun week."""
```

Each event dict has: `type` ("post"/"followup"/"job"/"gcal"), `label` (short display text), `url` (link target), `color` ("purple"/"red"/"green"/"blue").

DB queries:
- Posts: `status="scheduled"` AND `scheduled_at` between Monday 00:00 and Sunday 23:59
- Contacts: `status="lead"` AND `next_followup` between Monday and Sunday
- Jobs: `status="booked"` AND `scheduled_date` between Monday and Sunday

Google Calendar query (if token provided):
- Use `google-api-python-client` to fetch events from `primary` calendar for the week
- Map each event to `{type: "gcal", label: event["summary"][:30], url: event["htmlLink"], color: "blue"}`

---

## UI

### week_strip.html partial

7-column grid (Mon–Sun). Each cell:
- Day name + date number (today highlighted with blue background)
- Up to 3 pills visible, overflow shown as "+N more"
- Pills are `<a>` tags linking to source

### dashboard.html change

Add after the `.stats-grid` section:

```html
<div id="week-strip-container"
     hx-get="/calendar/week"
     hx-trigger="load"
     hx-swap="innerHTML">
  <div style="color:#94a3b8;font-size:11px;text-align:center;padding:12px">
    Loading calendar...
  </div>
</div>
```

---

## CSS Additions

New classes before `@media` block:
- `.week-strip` — 7-column CSS grid
- `.week-day` — single day column
- `.week-day.today` — blue background highlight
- `.week-day-label` — Mon/Tue etc.
- `.week-day-num` — date number
- `.cal-pill` — colored event pill (small, rounded, truncated text)
- `.cal-pill.post`, `.cal-pill.followup`, `.cal-pill.job`, `.cal-pill.gcal` — colors

---

## Out of Scope

- Creating/editing Google Calendar events from the dashboard
- Other Google Calendars besides primary
- Week navigation (always shows current week)
- Mobile-specific layout (existing responsive CSS handles it)
- Push notifications for upcoming events
