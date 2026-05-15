from datetime import date
from typing import Optional

from sqlmodel import Session, select, or_, col

from crm.models import Contact, Job, Note


# ── contacts ──────────────────────────────────────────────────────────────────

def get_contacts(
    session: Session,
    stage: Optional[str] = None,
    q: Optional[str] = None,
) -> list[Contact]:
    stmt = select(Contact)
    if stage and stage not in ("all", ""):
        if stage == "client":
            stmt = stmt.where(Contact.status == "client")
        else:
            stmt = stmt.where(Contact.stage == stage, Contact.status == "lead")
    if q:
        term = f"%{q.lower()}%"
        stmt = stmt.where(
            or_(
                col(Contact.name).ilike(term),
                col(Contact.phone).ilike(term),
                col(Contact.email).ilike(term),
            )
        )
    stmt = stmt.order_by(Contact.created_at.desc())
    return list(session.exec(stmt).all())


def get_contact(session: Session, contact_id: int) -> Optional[Contact]:
    return session.get(Contact, contact_id)


def create_contact(
    session: Session,
    name: str,
    phone: Optional[str],
    email: Optional[str],
    address: Optional[str],
    service_interest: Optional[str],
    source: Optional[str],
    next_followup: Optional[date],
) -> Contact:
    if not name.strip():
        raise ValueError("name is required")
    contact = Contact(
        name=name.strip(),
        phone=phone or None,
        email=email or None,
        address=address or None,
        source=source or None,
        next_followup=next_followup,
    )
    session.add(contact)
    session.commit()
    session.refresh(contact)
    if service_interest:
        note = Note(contact_id=contact.id, body=f"Interested in: {service_interest}")
        session.add(note)
        session.commit()
    return contact


def update_contact(
    session: Session,
    contact_id: int,
    name: Optional[str] = None,
    phone: Optional[str] = None,
    email: Optional[str] = None,
    address: Optional[str] = None,
    next_followup: Optional[date] = None,
) -> Contact:
    contact = session.get(Contact, contact_id)
    if contact is None:
        raise ValueError(f"Contact {contact_id} not found")
    if name is not None:
        contact.name = name.strip()
    if phone is not None:
        contact.phone = phone or None
    if email is not None:
        contact.email = email or None
    if address is not None:
        contact.address = address or None
    if next_followup is not None:
        contact.next_followup = next_followup
    session.add(contact)
    session.commit()
    session.refresh(contact)
    return contact


def update_stage(session: Session, contact_id: int, stage: str) -> Contact:
    contact = session.get(Contact, contact_id)
    if contact is None:
        raise ValueError(f"Contact {contact_id} not found")
    if stage == "client":
        contact.status = "client"
        note_body = "Marked as client"
    else:
        contact.stage = stage
        note_body = f"Stage changed to: {stage}"
    session.add(contact)
    note = Note(contact_id=contact_id, body=note_body)
    session.add(note)
    session.commit()
    session.refresh(contact)
    return contact


def delete_contact(session: Session, contact_id: int) -> None:
    contact = session.get(Contact, contact_id)
    if contact:
        for note in session.exec(select(Note).where(Note.contact_id == contact_id)).all():
            session.delete(note)
        for job in session.exec(select(Job).where(Job.contact_id == contact_id)).all():
            session.delete(job)
        session.delete(contact)
        session.commit()


# ── jobs ──────────────────────────────────────────────────────────────────────

def get_jobs(session: Session, contact_id: int) -> list[Job]:
    return list(session.exec(
        select(Job).where(Job.contact_id == contact_id).order_by(Job.id.desc())
    ).all())


def create_job(
    session: Session,
    contact_id: int,
    service: str,
    quote_amount: Optional[float],
    scheduled_date: Optional[date],
) -> Job:
    job = Job(
        contact_id=contact_id,
        service=service,
        quote_amount=quote_amount,
        scheduled_date=scheduled_date,
    )
    session.add(job)
    session.commit()
    session.refresh(job)
    return job


def update_job_status(session: Session, job_id: int, status: str) -> Job:
    job = session.get(Job, job_id)
    if job is None:
        raise ValueError(f"Job {job_id} not found")
    job.status = status
    session.add(job)
    session.commit()
    session.refresh(job)
    return job


# ── notes ─────────────────────────────────────────────────────────────────────

def get_notes(session: Session, contact_id: int) -> list[Note]:
    return list(session.exec(
        select(Note).where(Note.contact_id == contact_id).order_by(Note.created_at.desc())
    ).all())


def create_note(session: Session, contact_id: int, body: str) -> Note:
    note = Note(contact_id=contact_id, body=body.strip())
    session.add(note)
    session.commit()
    session.refresh(note)
    return note


# ── counts for pipeline tabs ──────────────────────────────────────────────────

def get_stage_counts(session: Session) -> dict[str, int]:
    all_contacts = session.exec(select(Contact)).all()
    counts: dict[str, int] = {
        "all": 0, "new": 0, "quoted": 0, "booked": 0,
        "done": 0, "follow-up": 0, "client": 0,
    }
    for c in all_contacts:
        counts["all"] += 1
        if c.status == "client":
            counts["client"] += 1
        else:
            counts[c.stage] = counts.get(c.stage, 0) + 1
    return counts
