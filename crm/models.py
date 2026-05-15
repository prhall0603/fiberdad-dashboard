from datetime import date, datetime, timezone
from typing import Optional
from sqlmodel import Field, SQLModel


class Contact(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    status: str = "lead"          # "lead" or "client"
    stage: str = "new"            # "new", "quoted", "booked", "done", "follow-up"
    source: Optional[str] = None  # "TikTok", "referral", "website", etc.
    next_followup: Optional[date] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Job(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    contact_id: int = Field(foreign_key="contact.id")
    service: str                  # "WiFi", "NAS", "Smart Home", etc.
    quote_amount: Optional[float] = None
    status: str = "quoted"        # "quoted", "booked", "done"
    scheduled_date: Optional[date] = None


class Note(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    contact_id: int = Field(foreign_key="contact.id")
    body: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
