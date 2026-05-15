import pytest
from sqlmodel import Session, create_engine, SQLModel

from crm.models import Contact, Job, Note


def test_create_contact(session):
    contact = Contact(name="John Davidson", phone="865-555-0142", status="lead", stage="new")
    session.add(contact)
    session.commit()
    session.refresh(contact)
    assert contact.id is not None
    assert contact.status == "lead"
    assert contact.stage == "new"


def test_contact_becomes_client(session):
    contact = Contact(name="Mary Sutton", status="lead", stage="quoted")
    session.add(contact)
    session.commit()
    contact.status = "client"
    contact.stage = "done"
    session.add(contact)
    session.commit()
    session.refresh(contact)
    assert contact.status == "client"


def test_create_job_linked_to_contact(session):
    contact = Contact(name="Bob Hendricks", status="client", stage="done")
    session.add(contact)
    session.commit()
    job = Job(contact_id=contact.id, service="WiFi Mesh", quote_amount=250.00, status="done")
    session.add(job)
    session.commit()
    session.refresh(job)
    assert job.contact_id == contact.id
    assert job.quote_amount == 250.00


def test_create_note(session):
    contact = Contact(name="Tom Bradley", status="lead", stage="new")
    session.add(contact)
    session.commit()
    note = Note(contact_id=contact.id, body="Called about dead zone in basement")
    session.add(note)
    session.commit()
    session.refresh(note)
    assert note.id is not None
    assert "basement" in note.body


import json
from social.models import Post, ContentDraft


def test_create_post(session):
    post = Post(
        title="WiFi Dead Zones Explained",
        body="Is your WiFi cutting out in the back bedroom? Here's why...",
        platforms=json.dumps(["tiktok", "facebook"]),
        status="scheduled",
    )
    session.add(post)
    session.commit()
    session.refresh(post)
    assert post.id is not None
    assert "tiktok" in json.loads(post.platforms)


def test_create_content_draft(session):
    draft = ContentDraft(
        topic="5 Signs Your Router Is Dying",
        platform="tiktok",
        script="Hook: Is your internet slow? It might not be your provider...",
        hooks=json.dumps(["Is your internet slow?", "Stop blaming your ISP"]),
        status="draft",
    )
    session.add(draft)
    session.commit()
    session.refresh(draft)
    assert draft.id is not None
    assert draft.platform == "tiktok"


def test_draft_links_to_post(session):
    post = Post(title="Router Tips", body="caption text", status="draft")
    session.add(post)
    session.commit()
    draft = ContentDraft(topic="Router Tips", platform="youtube", post_id=post.id, status="approved")
    session.add(draft)
    session.commit()
    session.refresh(draft)
    assert draft.post_id == post.id
