import pytest
from datetime import date
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from main import app
from database import get_session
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


def test_update_contact(session: Session):
    contact = _contact(session, name="Old Name", phone="000-000-0000")
    updated = crm_service.update_contact(session, contact.id, name="New Name", phone="865-555-9999")
    assert updated.name == "New Name"
    assert updated.phone == "865-555-9999"


def test_get_stage_counts(session: Session):
    _contact(session, name="A", stage="new")
    _contact(session, name="B", stage="new")
    _contact(session, name="C", stage="quoted")
    _contact(session, name="D", status="client", stage="done")
    counts = crm_service.get_stage_counts(session)
    assert counts["all"] == 4
    assert counts["new"] == 2
    assert counts["quoted"] == 1
    assert counts["client"] == 1
    assert counts["done"] == 0  # client contacts don't count in stage buckets


def test_create_contact_empty_name_raises(session: Session):
    with pytest.raises(ValueError, match="name is required"):
        crm_service.create_contact(session, name="   ", phone=None, email=None,
                                   address=None, service_interest=None, source=None,
                                   next_followup=None)


# ── route tests ───────────────────────────────────────────────────────────────

@pytest.fixture(name="client")
def client_fixture():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)

    def override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def test_crm_list_returns_200(client):
    response = client.get("/crm/")
    assert response.status_code == 200
    assert "CRM" in response.text


def test_create_contact_via_post(client):
    response = client.post("/crm/contacts", data={
        "name": "Jane Doe",
        "phone": "865-555-9999",
        "source": "TikTok",
    })
    assert response.status_code == 200
    assert "Jane Doe" in response.text


def test_crm_filter_returns_partial(client):
    client.post("/crm/contacts", data={"name": "Lead One"})
    response = client.get("/crm/?stage=new", headers={"HX-Request": "true"})
    assert response.status_code == 200
    assert "Lead One" in response.text
    # partial response should contain tbody, not the full page chrome
    assert "pipeline-tabs" not in response.text


def test_contact_detail_returns_200(client):
    client.post("/crm/contacts", data={"name": "Detail Test", "phone": "865-000-1111"})
    # get the created contact id (it's the first one)
    response = client.get("/crm/contact/1")
    assert response.status_code == 200
    assert "Detail Test" in response.text
