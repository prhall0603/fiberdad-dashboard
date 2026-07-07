"""Mobile API: CRM contacts."""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session

from api.auth import get_current_user
from crm import service
from crm.models import Contact
from database import get_session

router = APIRouter(prefix="/api/v1/crm", tags=["api-crm"])


def _serialize(contact: Contact) -> dict:
    return {
        "id": contact.id,
        "name": contact.name,
        "phone": contact.phone,
        "email": contact.email,
        "address": contact.address,
        "status": contact.status,
        "stage": contact.stage,
        "source": contact.source,
        "next_followup": contact.next_followup.isoformat() if contact.next_followup else None,
        "created_at": contact.created_at.isoformat() if contact.created_at else None,
    }


class ContactCreate(BaseModel):
    name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    service_interest: Optional[str] = None
    source: Optional[str] = None
    next_followup: Optional[date] = None


@router.get("/contacts")
async def list_contacts(
    stage: Optional[str] = None,
    q: Optional[str] = None,
    session: Session = Depends(get_session),
    _: str = Depends(get_current_user),
):
    contacts = service.get_contacts(session, stage=stage, q=q)
    return [_serialize(c) for c in contacts]


@router.get("/contacts/{contact_id}")
async def get_contact(
    contact_id: int,
    session: Session = Depends(get_session),
    _: str = Depends(get_current_user),
):
    contact = service.get_contact(session, contact_id)
    if contact is None:
        raise HTTPException(status_code=404, detail="Contact not found")
    return _serialize(contact)


@router.post("/contacts")
async def create_contact(
    payload: ContactCreate,
    session: Session = Depends(get_session),
    _: str = Depends(get_current_user),
):
    try:
        contact = service.create_contact(
            session,
            name=payload.name,
            phone=payload.phone,
            email=payload.email,
            address=payload.address,
            service_interest=payload.service_interest,
            source=payload.source,
            next_followup=payload.next_followup,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _serialize(contact)
