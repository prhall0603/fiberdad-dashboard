from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlmodel import Session

from database import get_session
from social import service as social_service
from week_calendar import service as calendar_service
from templates_config import templates

router = APIRouter(prefix="/calendar", tags=["calendar"])


@router.get("/", response_class=HTMLResponse)
async def calendar_page(
    request: Request,
    session: Session = Depends(get_session),
    offset: int = 0,
):
    cal_token = social_service.get_token(session, "google_calendar")
    google_token = None
    google_refresh = None
    if cal_token:
        try:
            google_token = social_service.decrypt(cal_token.access_token)
            google_refresh = social_service.decrypt(cal_token.refresh_token) if cal_token.refresh_token else None
        except Exception:
            pass

    data = calendar_service.get_week_data(session, google_token, google_refresh, week_offset=offset)
    data["offset"] = offset
    data["active"] = "calendar"
    return templates.TemplateResponse(request, "calendar.html", data)


@router.get("/week", response_class=HTMLResponse)
async def week_strip(request: Request, session: Session = Depends(get_session)):
    cal_token = social_service.get_token(session, "google_calendar")
    google_token = None
    google_refresh = None
    if cal_token:
        try:
            google_token = social_service.decrypt(cal_token.access_token)
            google_refresh = social_service.decrypt(cal_token.refresh_token) if cal_token.refresh_token else None
        except Exception:
            pass

    data = calendar_service.get_week_data(session, google_token, google_refresh)
    return templates.TemplateResponse(request, "partials/week_strip.html", data)
