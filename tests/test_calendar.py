import pytest
from datetime import date, timedelta
from sqlmodel import Session

from crm.models import Contact, Job
from social.models import Post


def _monday() -> date:
    today = date.today()
    return today - timedelta(days=today.weekday())


def test_week_data_returns_seven_days(session: Session):
    from week_calendar import service as cal_svc
    data = cal_svc.get_week_data(session)
    assert len(data["dates"]) == 7
    assert len(data["events"]) == 7


def test_week_starts_on_monday(session: Session):
    from week_calendar import service as cal_svc
    data = cal_svc.get_week_data(session)
    assert data["dates"][0].weekday() == 0  # Monday


def test_contact_followup_appears_in_strip(session: Session):
    from week_calendar import service as cal_svc
    monday = _monday()
    contact = Contact(name="Test Person", status="lead", next_followup=monday)
    session.add(contact)
    session.commit()
    data = cal_svc.get_week_data(session)
    day_events = data["events"][monday.isoformat()]
    assert any(e["type"] == "followup" and "Test Person" in e["label"] for e in day_events)


def test_followup_outside_week_excluded(session: Session):
    from week_calendar import service as cal_svc
    monday = _monday()
    next_week = monday + timedelta(days=7)
    contact = Contact(name="Future Person", status="lead", next_followup=next_week)
    session.add(contact)
    session.commit()
    data = cal_svc.get_week_data(session)
    all_events = [e for events in data["events"].values() for e in events]
    assert not any("Future Person" in e["label"] for e in all_events)


def test_booked_job_appears_in_strip(session: Session):
    from week_calendar import service as cal_svc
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
