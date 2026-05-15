import pytest
from datetime import date
from sqlmodel import Session

from crm.models import Contact, Job, Note
from crm import service as crm_service


def _contact(session: Session, **kwargs) -> Contact:
    defaults = {"name": "Test User", "status": "lead", "stage": "new"}
    c = Contact(**{**defaults, **kwargs})
    session.add(c)
    session.commit()
    session.refresh(c)
    return c


def test_get_contacts_empty(session: Session):
    assert crm_service.get_contacts(session) == []


def test_create_contact(session: Session):
    contact = crm_service.create_contact(
        session,
        name="John Davidson",
        phone="865-555-0142",
        email=None,
        address=None,
        service_interest="WiFi Mesh",
        source="TikTok",
        next_followup=None,
    )
    assert contact.id is not None
    assert contact.name == "John Davidson"
    assert contact.stage == "new"
    assert contact.status == "lead"


def test_filter_by_stage(session: Session):
    _contact(session, name="Alice", stage="new")
    _contact(session, name="Bob", stage="quoted")
    results = crm_service.get_contacts(session, stage="new")
    assert len(results) == 1
    assert results[0].name == "Alice"


def test_search_by_name(session: Session):
    _contact(session, name="John Davidson")
    _contact(session, name="Mary Sutton")
    results = crm_service.get_contacts(session, q="john")
    assert len(results) == 1
    assert results[0].name == "John Davidson"


def test_update_stage_auto_logs_note(session: Session):
    contact = _contact(session, stage="new")
    updated = crm_service.update_stage(session, contact.id, "quoted")
    assert updated.stage == "quoted"
    notes = crm_service.get_notes(session, contact.id)
    assert len(notes) == 1
    assert "quoted" in notes[0].body


def test_mark_as_client(session: Session):
    contact = _contact(session, stage="done")
    updated = crm_service.update_stage(session, contact.id, "client")
    assert updated.status == "client"
    notes = crm_service.get_notes(session, contact.id)
    assert any("client" in n.body for n in notes)


def test_add_note(session: Session):
    contact = _contact(session)
    note = crm_service.create_note(session, contact.id, "Called back, very interested")
    assert note.id is not None
    assert note.contact_id == contact.id
    notes = crm_service.get_notes(session, contact.id)
    assert len(notes) == 1


def test_add_job(session: Session):
    contact = _contact(session)
    job = crm_service.create_job(
        session,
        contact_id=contact.id,
        service="WiFi Mesh",
        quote_amount=350.0,
        scheduled_date=None,
    )
    assert job.id is not None
    assert job.contact_id == contact.id
    assert job.quote_amount == 350.0


def test_delete_contact(session: Session):
    contact = _contact(session)
    crm_service.delete_contact(session, contact.id)
    assert crm_service.get_contact(session, contact.id) is None
