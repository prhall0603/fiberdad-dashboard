"""Mobile API: dashboard summary counts (mirrors the web dashboard)."""
from datetime import date as date_type

from fastapi import APIRouter, Depends
from sqlmodel import Session, func, select

from api.auth import get_current_user
from crm.models import Contact
from database import get_session
from social.models import ContentDraft, Post

router = APIRouter(prefix="/api/v1/dashboard", tags=["api-dashboard"])


@router.get("/summary")
async def dashboard_summary(
    session: Session = Depends(get_session),
    _: str = Depends(get_current_user),
):
    active_leads = session.exec(
        select(func.count(Contact.id)).where(Contact.status == "lead")
    ).one()
    posts_scheduled = session.exec(
        select(func.count(Post.id)).where(Post.status == "scheduled")
    ).one()
    content_drafts = session.exec(
        select(func.count(ContentDraft.id)).where(ContentDraft.status == "draft")
    ).one()
    followups_due = session.exec(
        select(func.count(Contact.id)).where(
            Contact.next_followup <= date_type.today(),
            Contact.status == "lead",
        )
    ).one()
    return {
        "active_leads": active_leads,
        "posts_scheduled": posts_scheduled,
        "content_drafts": content_drafts,
        "followups_due": followups_due,
    }
