# Phase 5 — Calendar Widget Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a "This Week" 7-day calendar strip to the home dashboard showing scheduled posts, CRM follow-ups, job appointments, and real Google Calendar events loaded async via HTMX.

**Architecture:** New `calendar/` module with a service layer that queries the DB + optional Google Calendar API. A single `GET /calendar/week` route returns the `week_strip.html` partial. The dashboard's HTMX trigger loads it async after the page renders so stat cards always appear instantly. Google Calendar uses a new OAuth flow stored in the existing `PlatformToken` table with `platform="google_calendar"`.

**Tech Stack:** Python 3.12, FastAPI, HTMX, SQLModel, google-api-python-client (already installed), Jinja2

---

## File Map

```
calendar/
├── __init__.py        CREATE — empty
├── service.py         CREATE — get_week_data() querying DB + Google Calendar API
└── routes.py          CREATE — GET /calendar/week HTMX endpoint

social/auth.py         MODIFY — add 3 Google Calendar OAuth routes + _gcal_flow()
social/service.py      MODIFY — add "google_calendar" to get_all_tokens() dict

templates/
├── dashboard.html          MODIFY — add HTMX week strip placeholder after stats-grid
├── settings_connections.html  MODIFY — add Google Calendar platform card
└── partials/
    └── week_strip.html     CREATE — 7-day grid with color-coded event pills

static/style.css       EXTEND — week strip CSS (before @media block)
main.py                MODIFY — include calendar router

tests/
└── test_calendar.py   CREATE — service unit tests
```

---

## Task 1: Calendar Service

**Files:**
- Create: `calendar/__init__.py`
- Create: `calendar/service.py`
- Create: `tests/test_calendar.py`

- [ ] **Step 1.1: Create calendar/__init__.py**

```bash
touch ~/projects/fiberdad-dashboard/calendar/__init__.py
```

- [ ] **Step 1.2: Write failing tests**

Create `~/projects/fiberdad-dashboard/tests/test_calendar.py`:

```python
import pytest
from datetime import date, timedelta
from sqlmodel import Session

from crm.models import Contact, Job
from social.models import Post


def _monday() -> date:
    today = date.today()
    return today - timedelta(days=today.weekday())


def test_week_data_returns_seven_days(session: Session):
    from calendar import service as cal_svc
    data = cal_svc.get_week_data(session)
    assert len(data["dates"]) == 7
    assert len(data["events"]) == 7


def test_week_starts_on_monday(session: Session):
    from calendar import service as cal_svc
    data = cal_svc.get_week_data(session)
    assert data["dates"][0].weekday() == 0  # Monday


def test_contact_followup_appears_in_strip(session: Session):
    from calendar import service as cal_svc
    monday = _monday()
    contact = Contact(name="Test Person", status="lead", next_followup=monday)
    session.add(contact)
    session.commit()
    data = cal_svc.get_week_data(session)
    day_events = data["events"][monday.isoformat()]
    assert any(e["type"] == "followup" and "Test Person" in e["label"] for e in day_events)


def test_followup_outside_week_excluded(session: Session):
    from calendar import service as cal_svc
    monday = _monday()
    next_week = monday + timedelta(days=7)
    contact = Contact(name="Future Person", status="lead", next_followup=next_week)
    session.add(contact)
    session.commit()
    data = cal_svc.get_week_data(session)
    all_events = [e for events in data["events"].values() for e in events]
    assert not any("Future Person" in e["label"] for e in all_events)


def test_booked_job_appears_in_strip(session: Session):
    from calendar import service as cal_svc
    monday = _monday()
    contact = Contact(name="Job Client", status="client")
    session.add(contact)
    session.commit()
    job = Job(contact_id=contact.id, service="WiFi Install",
              status="booked", scheduled_date=monday)
    session.add(job)
    session.commit()
    data = cal_svc.get_week_data(session)
    day_events = data["events"][monday.isoformat()]
    assert any(e["type"] == "job" for e in day_events)
```

- [ ] **Step 1.3: Run — expect FAIL**

```bash
cd ~/projects/fiberdad-dashboard && source .venv/bin/activate && python3 -m pytest tests/test_calendar.py -v 2>&1 | head -10
```

Expected: `ModuleNotFoundError` — calendar module not defined yet.

- [ ] **Step 1.4: Create calendar/service.py**

```python
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from sqlmodel import Session, select

from crm.models import Contact, Job
from social.models import Post


def _week_dates() -> list[date]:
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    return [monday + timedelta(days=i) for i in range(7)]


def get_week_data(
    session: Session,
    google_token: Optional[str] = None,
    google_refresh: Optional[str] = None,
) -> dict:
    dates = _week_dates()
    monday = dates[0]
    sunday = dates[-1]
    events: dict[str, list[dict]] = {d.isoformat(): [] for d in dates}

    # ── Scheduled posts ───────────────────────────────────────────────────────
    monday_dt = datetime(monday.year, monday.month, monday.day, tzinfo=timezone.utc)
    sunday_dt = datetime(sunday.year, sunday.month, sunday.day, 23, 59, 59, tzinfo=timezone.utc)
    posts = session.exec(
        select(Post).where(
            Post.status == "scheduled",
            Post.scheduled_at >= monday_dt,
            Post.scheduled_at <= sunday_dt,
        )
    ).all()
    for post in posts:
        if post.scheduled_at:
            day = post.scheduled_at.date().isoformat()
            if day in events:
                events[day].append({
                    "type": "post",
                    "label": post.title[:25] if post.title else "Post",
                    "url": "/social/",
                    "color": "purple",
                })

    # ── CRM follow-ups ────────────────────────────────────────────────────────
    contacts = session.exec(
        select(Contact).where(
            Contact.status == "lead",
            Contact.next_followup >= monday,
            Contact.next_followup <= sunday,
        )
    ).all()
    for contact in contacts:
        if contact.next_followup:
            day = contact.next_followup.isoformat()
            if day in events:
                events[day].append({
                    "type": "followup",
                    "label": contact.name[:25],
                    "url": f"/crm/contact/{contact.id}",
                    "color": "red",
                })

    # ── Booked jobs ───────────────────────────────────────────────────────────
    jobs = session.exec(
        select(Job).where(
            Job.status == "booked",
            Job.scheduled_date >= monday,
            Job.scheduled_date <= sunday,
        )
    ).all()
    for job in jobs:
        if job.scheduled_date:
            day = job.scheduled_date.isoformat()
            if day in events:
                events[day].append({
                    "type": "job",
                    "label": job.service[:25] if job.service else "Job",
                    "url": f"/crm/contact/{job.contact_id}",
                    "color": "green",
                })

    # ── Google Calendar ───────────────────────────────────────────────────────
    if google_token:
        try:
            from config import settings
            from google.oauth2.credentials import Credentials
            from googleapiclient.discovery import build

            creds = Credentials(
                token=google_token,
                refresh_token=google_refresh,
                token_uri="https://oauth2.googleapis.com/token",
                client_id=settings.google_client_id,
                client_secret=settings.google_client_secret,
            )
            cal = build("calendar", "v3", credentials=creds)
            gcal_events = cal.events().list(
                calendarId="primary",
                timeMin=monday_dt.isoformat(),
                timeMax=sunday_dt.isoformat(),
                singleEvents=True,
                orderBy="startTime",
                maxResults=50,
            ).execute()
            for event in gcal_events.get("items", []):
                start = event.get("start", {})
                event_date = (start.get("date") or start.get("dateTime", ""))[:10]
                if event_date in events:
                    events[event_date].append({
                        "type": "gcal",
                        "label": event.get("summary", "Event")[:25],
                        "url": event.get("htmlLink", "#"),
                        "color": "blue",
                    })
        except Exception:
            pass  # Never fail dashboard load due to calendar API errors

    return {"dates": dates, "events": events, "today": date.today()}
```

- [ ] **Step 1.5: Update tests/conftest.py — no change needed**

The conftest already imports all models. `calendar/service.py` imports from existing models — no new model file to register.

- [ ] **Step 1.6: Run tests — expect PASS**

```bash
cd ~/projects/fiberdad-dashboard && source .venv/bin/activate && python3 -m pytest tests/test_calendar.py -v 2>&1
```

Expected:
```
PASSED tests/test_calendar.py::test_week_data_returns_seven_days
PASSED tests/test_calendar.py::test_week_starts_on_monday
PASSED tests/test_calendar.py::test_contact_followup_appears_in_strip
PASSED tests/test_calendar.py::test_followup_outside_week_excluded
PASSED tests/test_calendar.py::test_booked_job_appears_in_strip
```

- [ ] **Step 1.7: Run full suite**

```bash
python3 -m pytest -v 2>&1 | tail -5
```

Expected: all pass (46 total — 41 existing + 5 new).

- [ ] **Step 1.8: Commit**

```bash
git add calendar/__init__.py calendar/service.py tests/test_calendar.py
git commit -m "feat: calendar service — week events from DB and Google Calendar API"
```

---

## Task 2: Google Calendar OAuth

**Files:**
- Modify: `social/auth.py` — add `_gcal_flow()` + 3 routes
- Modify: `social/service.py` — add "google_calendar" to `get_all_tokens()`

- [ ] **Step 2.1: Add Google Calendar OAuth to social/auth.py**

Add after the `LINKEDIN_SCOPES` constant:

```python
GCAL_SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]
```

Add after the `_youtube_flow()` function and before `connect_youtube`:

```python
def _gcal_flow() -> Flow:
    client_config = {
        "web": {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [f"{settings.base_url}/auth/callback/google_calendar"],
        }
    }
    return Flow.from_client_config(
        client_config,
        scopes=GCAL_SCOPES,
        redirect_uri=f"{settings.base_url}/auth/callback/google_calendar",
    )


@router.get("/connect/google_calendar")
async def connect_google_calendar():
    if not settings.google_client_id:
        return RedirectResponse("/settings/connections?error=gcal_not_configured")
    state = secrets.token_urlsafe(32)
    _pending_states["google_calendar"] = state
    flow = _gcal_flow()
    auth_url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        state=state,
        prompt="consent",
    )
    return RedirectResponse(auth_url)


@router.get("/callback/google_calendar")
async def callback_google_calendar(
    request: Request,
    session: Session = Depends(get_session),
):
    state = request.query_params.get("state")
    error = request.query_params.get("error")

    if error:
        return RedirectResponse("/settings/connections?error=gcal_denied")
    if state != _pending_states.pop("google_calendar", None):
        return RedirectResponse("/settings/connections?error=gcal_csrf")

    flow = _gcal_flow()
    auth_response = str(request.url).replace("http://", "https://", 1)
    flow.fetch_token(authorization_response=auth_response)
    creds = flow.credentials

    # Get user email
    try:
        from googleapiclient.discovery import build as gbuild
        user_info_service = gbuild("oauth2", "v2", credentials=creds)
        userinfo = user_info_service.userinfo().get().execute()
        email = userinfo.get("email", "Google Calendar")
    except Exception:
        email = "Google Calendar"

    social_service.save_token(
        session,
        platform="google_calendar",
        access_token=social_service.encrypt(creds.token),
        refresh_token=social_service.encrypt(creds.refresh_token) if creds.refresh_token else None,
        expires_at=creds.expiry,
        page_id=email,
        page_name=email,
        scope=" ".join(GCAL_SCOPES),
    )
    return RedirectResponse("/settings/connections")
```

The existing `disconnect` route already handles any platform name, so Google Calendar disconnect works automatically via `POST /auth/disconnect/google_calendar`.

- [ ] **Step 2.2: Update get_all_tokens() in social/service.py**

Find the `get_all_tokens` function and add `"google_calendar": None` to the result dict:

```python
def get_all_tokens(session: Session) -> dict[str, Optional[PlatformToken]]:
    rows = session.exec(select(PlatformToken)).all()
    result: dict[str, Optional[PlatformToken]] = {
        "facebook": None,
        "youtube": None,
        "linkedin": None,
        "google_calendar": None,
    }
    for row in rows:
        result[row.platform] = row
    return result
```

- [ ] **Step 2.3: Run full suite — confirm no breakage**

```bash
cd ~/projects/fiberdad-dashboard && source .venv/bin/activate && python3 -m pytest -v 2>&1 | tail -5
```

Expected: all pass.

- [ ] **Step 2.4: Commit**

```bash
git add social/auth.py social/service.py
git commit -m "feat: Google Calendar OAuth connect/callback routes and token storage"
```

---

## Task 3: Settings UI — Google Calendar Card

**Files:**
- Modify: `templates/settings_connections.html`

- [ ] **Step 3.1: Add Google Calendar card to settings_connections.html**

Find the closing `</div>` before the green "How it works" info box at the bottom of the file, and insert this block before it:

```html
<!-- Google Calendar -->
<div class="platform-card {% if tokens.google_calendar %}connected{% endif %}">
  <div class="platform-logo" style="background:#4285f4;font-size:13px">📅</div>
  <div class="platform-info">
    <div class="platform-name">Google Calendar</div>
    <div class="platform-status">
      <div class="status-dot {% if tokens.google_calendar %}connected{% endif %}"></div>
      <span class="status-text {% if tokens.google_calendar %}connected{% endif %}">
        {% if tokens.google_calendar %}Connected · {{ tokens.google_calendar.page_name }}{% else %}Not connected{% endif %}
      </span>
    </div>
    {% if tokens.google_calendar %}
      <div class="platform-meta">Read-only · Shows events in dashboard week strip</div>
    {% else %}
      <div class="platform-meta">Connect to show Google Calendar events in the dashboard</div>
    {% endif %}
  </div>
  <div style="display:flex;gap:8px">
    {% if tokens.google_calendar %}
      <form hx-post="/auth/disconnect/google_calendar" hx-target="body" hx-push-url="true"
            hx-confirm="Disconnect Google Calendar?">
        <button type="submit" class="btn btn-sm btn-danger">Disconnect</button>
      </form>
    {% else %}
      <a href="/auth/connect/google_calendar" class="btn btn-primary btn-sm">Connect →</a>
    {% endif %}
  </div>
</div>
```

- [ ] **Step 3.2: Commit**

```bash
git add templates/settings_connections.html
git commit -m "feat: Google Calendar card on settings connections page"
```

---

## Task 4: CSS Additions

**Files:**
- Modify: `static/style.css`

- [ ] **Step 4.1: Add week strip CSS before @media block**

Find `/* ── Responsive ── */` in `static/style.css` and insert before it:

```css
/* ── Calendar week strip ── */
.week-strip {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 6px;
}

.week-day {
  background: #f8fafc;
  border: 1px solid #f1f5f9;
  border-radius: 6px;
  padding: 6px 4px;
  min-height: 70px;
}

.week-day.today {
  background: #eff6ff;
  border-color: #bfdbfe;
}

.week-day-label {
  font-size: 9px;
  font-weight: 700;
  color: #94a3b8;
  text-transform: uppercase;
  text-align: center;
  margin-bottom: 2px;
}

.week-day.today .week-day-label { color: #3b82f6; }

.week-day-num {
  font-size: 12px;
  font-weight: 700;
  color: #1e293b;
  text-align: center;
  margin-bottom: 5px;
}

.week-day.today .week-day-num { color: #3b82f6; }

.cal-pill {
  display: block;
  font-size: 9px;
  padding: 2px 5px;
  border-radius: 3px;
  margin-bottom: 2px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  text-decoration: none;
  font-weight: 500;
  cursor: pointer;
}

.cal-pill.post     { background: #ede9fe; color: #6d28d9; }
.cal-pill.followup { background: #fee2e2; color: #991b1b; }
.cal-pill.job      { background: #d1fae5; color: #065f46; }
.cal-pill.gcal     { background: #dbeafe; color: #1e40af; }

.cal-pill:hover { opacity: 0.8; }

.cal-pill-more {
  font-size: 9px;
  color: #94a3b8;
  text-align: center;
  margin-top: 2px;
}

.week-strip-panel {
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 14px;
  margin-top: 16px;
}

.week-strip-title {
  font-weight: 600;
  color: #0f172a;
  font-size: 12px;
  margin-bottom: 12px;
}

.week-strip-legend {
  display: flex;
  gap: 12px;
  margin-top: 10px;
  font-size: 10px;
  color: #64748b;
}

.legend-dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 2px;
  margin-right: 3px;
  vertical-align: middle;
}
```

- [ ] **Step 4.2: Commit**

```bash
git add static/style.css
git commit -m "feat: calendar week strip CSS"
```

---

## Task 5: Routes, Template, Wire Up

**Files:**
- Create: `calendar/routes.py`
- Create: `templates/partials/week_strip.html`
- Modify: `templates/dashboard.html`
- Modify: `main.py`

- [ ] **Step 5.1: Create calendar/routes.py**

```python
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlmodel import Session

from database import get_session
from social import service as social_service
from calendar import service as calendar_service
from templates_config import templates

router = APIRouter(prefix="/calendar", tags=["calendar"])


@router.get("/week", response_class=HTMLResponse)
async def week_strip(request: Request, session: Session = Depends(get_session)):
    cal_token = social_service.get_token(session, "google_calendar")
    google_token = None
    google_refresh = None
    if cal_token:
        try:
            google_token = social_service.decrypt(cal_token.access_token)
            google_refresh = social_service.decrypt(cal_token.refresh_token) if cal_token.refresh_token else None
        except Exception:
            pass

    data = calendar_service.get_week_data(session, google_token, google_refresh)
    return templates.TemplateResponse(request, "partials/week_strip.html", data)
```

- [ ] **Step 5.2: Create templates/partials/week_strip.html**

```html
<div class="week-strip-panel">
  <div class="week-strip-title">This Week</div>
  <div class="week-strip">
    {% for day in dates %}
      {% set day_str = day.isoformat() %}
      {% set day_events = events[day_str] %}
      <div class="week-day {% if day == today %}today{% endif %}">
        <div class="week-day-label">{{ day.strftime('%a') }}</div>
        <div class="week-day-num">{{ day.day }}</div>
        {% for event in day_events[:3] %}
          <a href="{{ event.url }}" class="cal-pill {{ event.type }}" title="{{ event.label }}">
            {{ event.label[:14] }}{% if event.label | length > 14 %}…{% endif %}
          </a>
        {% endfor %}
        {% if day_events | length > 3 %}
          <div class="cal-pill-more">+{{ day_events | length - 3 }} more</div>
        {% endif %}
      </div>
    {% endfor %}
  </div>
  <div class="week-strip-legend">
    <span><span class="legend-dot" style="background:#8b5cf6"></span>Post</span>
    <span><span class="legend-dot" style="background:#ef4444"></span>Follow-up</span>
    <span><span class="legend-dot" style="background:#10b981"></span>Job</span>
    <span><span class="legend-dot" style="background:#3b82f6"></span>Google Cal</span>
  </div>
</div>
```

- [ ] **Step 5.3: Add HTMX placeholder to templates/dashboard.html**

Find the line `<div class="bottom-grid">` in `templates/dashboard.html` and insert this block immediately before it:

```html
<!-- Calendar week strip (loads async) -->
<div id="week-strip-container"
     hx-get="/calendar/week"
     hx-trigger="load"
     hx-swap="innerHTML">
  <div class="week-strip-panel" style="color:#94a3b8;font-size:11px;text-align:center;padding:20px">
    Loading calendar…
  </div>
</div>

```

- [ ] **Step 5.4: Add calendar router to main.py**

Add to imports in `main.py`:
```python
from calendar.routes import router as calendar_router
```

Add after `app.include_router(auth_router)`:
```python
app.include_router(calendar_router)
```

- [ ] **Step 5.5: Run all tests**

```bash
cd ~/projects/fiberdad-dashboard && source .venv/bin/activate && python3 -m pytest -v 2>&1 | tail -8
```

Expected: all pass (46 total).

- [ ] **Step 5.6: Smoke test — start app and check dashboard**

```bash
source .venv/bin/activate && timeout 6 uvicorn main:app --port 8004 &
sleep 3 && curl -s http://localhost:8004/ | grep -c "week-strip-container"
```

Expected: 1

- [ ] **Step 5.7: Verify week strip endpoint works**

```bash
curl -s http://localhost:8004/calendar/week | grep -c "week-strip"
```

Expected: 1 or more.

- [ ] **Step 5.8: Commit**

```bash
git add calendar/routes.py templates/partials/week_strip.html templates/dashboard.html main.py
git commit -m "feat: calendar routes, week strip template, dashboard HTMX widget"
```

---

## Task 6: Deploy + Verify

**Files:** none (shell commands)

- [ ] **Step 6.1: Deploy**

```bash
cd ~/projects/fiberdad-dashboard && ./deploy.sh
```

Expected: rsync, pip install, restart, `Active: active (running)`.

- [ ] **Step 6.2: Verify dashboard loads with week strip placeholder**

```bash
ssh paul@192.168.53.137 "curl -s http://localhost:8000/ | grep -c 'week-strip-container'"
```

Expected: 1

- [ ] **Step 6.3: Verify week strip endpoint**

```bash
ssh paul@192.168.53.137 "curl -s http://localhost:8000/calendar/week | grep -c 'week-strip'"
```

Expected: 1 or more.

- [ ] **Step 6.4: Verify settings page shows Google Calendar card**

```bash
ssh paul@192.168.53.137 "curl -s http://localhost:8000/settings/connections | grep -c 'Google Calendar'"
```

Expected: 1

- [ ] **Step 6.5: Run VM tests**

```bash
ssh paul@192.168.53.137 "cd ~/fiberdad-dashboard && source venv/bin/activate && python3 -m pytest -v 2>&1 | tail -8"
```

Expected: all pass.

- [ ] **Step 6.6: Push to GitHub**

```bash
cd ~/projects/fiberdad-dashboard && git push origin master
```

- [ ] **Step 6.7: Connect Google Calendar**

Before the widget shows GCal events, add the callback URI in Google Cloud Console:
1. Go to console.cloud.google.com → APIs & Services → Credentials
2. Edit the existing OAuth 2.0 Client
3. Add redirect URI: `https://dashboard.thefiberdad.com/auth/callback/google_calendar`
4. Save
5. Visit `https://dashboard.thefiberdad.com/settings/connections` → Connect Google Calendar

---

## Self-Review

**Spec coverage:**
- ✅ 7-day Mon–Sun strip with today highlighted
- ✅ Posts (purple): `status="scheduled"`, `scheduled_at` in week
- ✅ Follow-ups (red): `status="lead"`, `next_followup` in week
- ✅ Jobs (green): `status="booked"`, `scheduled_date` in week
- ✅ Google Calendar (blue): primary calendar, API call, graceful failure on error
- ✅ Pills truncated at 14 chars, +N more for overflow
- ✅ Pills are `<a>` tags linking to source
- ✅ HTMX async load — dashboard renders instantly, strip pops in after
- ✅ Google Calendar OAuth (`_gcal_flow`, connect, callback, disconnect via existing route)
- ✅ Token stored as `platform="google_calendar"` in PlatformToken
- ✅ `get_all_tokens()` includes "google_calendar" key
- ✅ Google Calendar card on settings page
- ✅ CSS: week-strip grid, day columns, today highlight, cal-pill colors, legend
- ✅ 5 service tests

**Placeholder check:** No TBDs. All code complete.

**Type consistency:**
- `calendar_service.get_week_data(session, google_token, google_refresh)` → returns `{"dates": list[date], "events": dict[str, list[dict]], "today": date}` — used correctly in route and template ✓
- `week_strip.html` uses `dates`, `events`, `today` — all passed from route ✓
- `events[day_str]` where `day_str = day.isoformat()` — matches dict keys in service `{d.isoformat(): [] for d in dates}` ✓
- `social_service.get_token(session, "google_calendar")` — works with existing `get_token()` which queries by platform string ✓

**Note for implementer:** Python's built-in `calendar` module conflicts with the new `calendar/` package. The import `from calendar import service as calendar_service` in routes.py will import from the LOCAL `calendar/` directory (Python searches the project root first), not the stdlib. This is correct behavior. However, if any existing code uses `import calendar` (the stdlib module for calendar utilities), that would now resolve to the local package. Check with `grep -r "import calendar" .` — if found, rename the local module to `cal/` or `week_calendar/`.
