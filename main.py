from dotenv import load_dotenv
load_dotenv()

from contextlib import asynccontextmanager
from datetime import date as date_type

from typing import Optional

from fastapi import FastAPI, Request, Depends
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session, select, func

from config import settings
from database import create_db_and_tables, get_session
from crm.models import Contact
from social.models import Post, ContentDraft
from crm.routes import router as crm_router
from social.routes import router as social_router
from content.routes import router as content_router
from social.auth import router as auth_router
from week_calendar.routes import router as calendar_router
from network.routes import router as network_router
from api.auth import router as api_auth_router
from api.crm import router as api_crm_router
from api.dashboard import router as api_dashboard_router
from api.social import router as api_social_router
from api.content import router as api_content_router
from api.network import router as api_network_router
from social import service as social_service
from templates_config import templates


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")
app.include_router(crm_router)
app.include_router(social_router)
app.include_router(content_router)
app.include_router(auth_router)
app.include_router(calendar_router)
app.include_router(network_router)
app.include_router(api_auth_router)
app.include_router(api_crm_router)
app.include_router(api_dashboard_router)
app.include_router(api_social_router)
app.include_router(api_content_router)
app.include_router(api_network_router)


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, session: Session = Depends(get_session)):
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
            Contact.status == "lead"
        )
    ).one()
    posts_today = session.exec(
        select(Post).where(
            Post.status == "scheduled",
            func.date(Post.scheduled_at) == date_type.today()
        )
    ).all()
    followup_contacts = session.exec(
        select(Contact).where(
            Contact.next_followup <= date_type.today(),
            Contact.status == "lead"
        ).limit(10)
    ).all()

    return templates.TemplateResponse(request, "dashboard.html", {
        "active": "dashboard",
        "active_leads": active_leads,
        "posts_scheduled": posts_scheduled,
        "content_drafts": content_drafts,
        "followups_due": followups_due,
        "posts_today": posts_today,
        "followup_contacts": followup_contacts,
        "today": date_type.today(),
    })


@app.get("/settings/connections", response_class=HTMLResponse)
async def settings_connections(
    request: Request,
    error: Optional[str] = None,
    session: Session = Depends(get_session),
):
    tokens = social_service.get_all_tokens(session)
    return templates.TemplateResponse(request, "settings_connections.html", {
        "active": "settings",
        "tokens": tokens,
        "error": error,
    })
