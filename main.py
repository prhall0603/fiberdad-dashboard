import json
from contextlib import asynccontextmanager
from datetime import date as date_type

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlmodel import Session, select, func

from config import settings
from database import create_db_and_tables, engine
from crm.models import Contact
from social.models import Post, ContentDraft
from crm.routes import router as crm_router
from social.routes import router as social_router
from content.routes import router as content_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")
app.include_router(crm_router)
app.include_router(social_router)
app.include_router(content_router)

templates = Jinja2Templates(directory="templates")
templates.env.filters["from_json"] = json.loads
templates.env.globals["today"] = date_type.today()


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    with Session(engine) as session:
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

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "active": "dashboard",
        "active_leads": active_leads,
        "posts_scheduled": posts_scheduled,
        "content_drafts": content_drafts,
        "followups_due": followups_due,
        "posts_today": posts_today,
        "followup_contacts": followup_contacts,
    })
