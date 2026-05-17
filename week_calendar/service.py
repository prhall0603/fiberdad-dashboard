from datetime import date, datetime, timedelta, timezone
from typing import Optional

from sqlmodel import Session, select

from crm.models import Contact, Job
from social.models import Post


def _week_dates(offset: int = 0) -> list[date]:
    today = date.today()
    monday = today - timedelta(days=today.weekday()) + timedelta(weeks=offset)
    return [monday + timedelta(days=i) for i in range(7)]


def get_week_data(
    session: Session,
    google_token: Optional[str] = None,
    google_refresh: Optional[str] = None,
    week_offset: int = 0,
) -> dict:
    dates = _week_dates(week_offset)
    monday = dates[0]
    sunday = dates[-1]
    events: dict[str, list[dict]] = {d.isoformat(): [] for d in dates}

    monday_dt = datetime(monday.year, monday.month, monday.day, tzinfo=timezone.utc)
    sunday_dt = datetime(sunday.year, sunday.month, sunday.day, 23, 59, 59, tzinfo=timezone.utc)

    # Scheduled posts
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

    # CRM follow-ups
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

    # Booked jobs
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

    # Google Calendar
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
