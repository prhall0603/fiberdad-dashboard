import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlencode

import requests
from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from google_auth_oauthlib.flow import Flow
from sqlmodel import Session

from config import settings
from database import get_session
from social import service as social_service

router = APIRouter(prefix="/auth", tags=["auth"])

# CSRF state store — single-user dashboard, keyed by platform
_pending_states: dict[str, str] = {}

FACEBOOK_AUTH_URL = "https://www.facebook.com/v18.0/dialog/oauth"
FACEBOOK_TOKEN_URL = "https://graph.facebook.com/v18.0/oauth/access_token"
LINKEDIN_AUTH_URL = "https://www.linkedin.com/oauth/v2/authorization"
LINKEDIN_TOKEN_URL = "https://www.linkedin.com/oauth/v2/accessToken"

FACEBOOK_SCOPES = "pages_manage_posts,pages_read_engagement,pages_show_list"
YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]
LINKEDIN_SCOPES = "w_member_social,r_liteprofile"
GCAL_SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]


# ── Facebook ──────────────────────────────────────────────────────────────────

@router.get("/connect/facebook")
async def connect_facebook():
    if not settings.facebook_app_id:
        return RedirectResponse("/settings/connections?error=facebook_not_configured")
    state = secrets.token_urlsafe(32)
    _pending_states["facebook"] = state
    params = {
        "client_id": settings.facebook_app_id,
        "redirect_uri": f"{settings.base_url}/auth/callback/facebook",
        "scope": FACEBOOK_SCOPES,
        "state": state,
        "response_type": "code",
    }
    return RedirectResponse(f"{FACEBOOK_AUTH_URL}?{urlencode(params)}")


@router.get("/callback/facebook")
async def callback_facebook(
    request: Request,
    session: Session = Depends(get_session),
):
    code = request.query_params.get("code")
    state = request.query_params.get("state")
    error = request.query_params.get("error")

    if error or not code:
        return RedirectResponse("/settings/connections?error=facebook_denied")
    if state != _pending_states.pop("facebook", None):
        return RedirectResponse("/settings/connections?error=facebook_csrf")

    # Exchange code for short-lived token
    resp = requests.get(FACEBOOK_TOKEN_URL, params={
        "client_id": settings.facebook_app_id,
        "client_secret": settings.facebook_app_secret,
        "redirect_uri": f"{settings.base_url}/auth/callback/facebook",
        "code": code,
    }, timeout=10)
    resp.raise_for_status()
    short_token = resp.json()["access_token"]

    # Exchange for 60-day long-lived token
    resp2 = requests.get(FACEBOOK_TOKEN_URL, params={
        "grant_type": "fb_exchange_token",
        "client_id": settings.facebook_app_id,
        "client_secret": settings.facebook_app_secret,
        "fb_exchange_token": short_token,
    }, timeout=10)
    resp2.raise_for_status()
    data = resp2.json()
    long_token = data["access_token"]

    # Get page list and use first page's token
    pages_resp = requests.get(
        "https://graph.facebook.com/v18.0/me/accounts",
        params={"access_token": long_token},
        timeout=10,
    )
    pages_resp.raise_for_status()
    pages = pages_resp.json().get("data", [])
    page = pages[0] if pages else {}
    page_token = page.get("access_token", long_token)

    expires_in = data.get("expires_in", 5184000)
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)

    social_service.save_token(
        session,
        platform="facebook",
        access_token=social_service.encrypt(page_token),
        refresh_token=None,
        expires_at=expires_at,
        page_id=page.get("id"),
        page_name=page.get("name", "The Fiber Dad"),
        scope=FACEBOOK_SCOPES,
    )
    return RedirectResponse("/settings/connections")


@router.post("/refresh/facebook")
async def refresh_facebook(session: Session = Depends(get_session)):
    token = social_service.get_token(session, "facebook")
    if not token:
        return RedirectResponse("/settings/connections?error=not_connected", status_code=303)
    current = social_service.decrypt(token.access_token)
    resp = requests.get(FACEBOOK_TOKEN_URL, params={
        "grant_type": "fb_exchange_token",
        "client_id": settings.facebook_app_id,
        "client_secret": settings.facebook_app_secret,
        "fb_exchange_token": current,
    }, timeout=10)
    resp.raise_for_status()
    data = resp.json()
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=data.get("expires_in", 5184000))
    token.access_token = social_service.encrypt(data["access_token"])
    token.expires_at = expires_at
    session.add(token)
    session.commit()
    return RedirectResponse("/settings/connections", status_code=303)


# ── YouTube ───────────────────────────────────────────────────────────────────

def _youtube_flow() -> Flow:
    client_config = {
        "web": {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [f"{settings.base_url}/auth/callback/youtube"],
        }
    }
    return Flow.from_client_config(
        client_config,
        scopes=YOUTUBE_SCOPES,
        redirect_uri=f"{settings.base_url}/auth/callback/youtube",
    )


@router.get("/connect/youtube")
async def connect_youtube():
    if not settings.google_client_id:
        return RedirectResponse("/settings/connections?error=youtube_not_configured")
    state = secrets.token_urlsafe(32)
    _pending_states["youtube"] = state
    flow = _youtube_flow()
    auth_url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        state=state,
        prompt="consent",
    )
    return RedirectResponse(auth_url)


@router.get("/callback/youtube")
async def callback_youtube(
    request: Request,
    session: Session = Depends(get_session),
):
    state = request.query_params.get("state")
    error = request.query_params.get("error")

    if error:
        return RedirectResponse("/settings/connections?error=youtube_denied")
    if state != _pending_states.pop("youtube", None):
        return RedirectResponse("/settings/connections?error=youtube_csrf")

    flow = _youtube_flow()
    # Cloudflare Tunnel forwards as http internally — force https for OAuth
    auth_response = str(request.url).replace("http://", "https://", 1)
    flow.fetch_token(authorization_response=auth_response)
    creds = flow.credentials

    from googleapiclient.discovery import build
    yt = build("youtube", "v3", credentials=creds)
    ch = yt.channels().list(part="snippet", mine=True).execute()
    channel = ch.get("items", [{}])[0]
    channel_id = channel.get("id", "")
    channel_name = channel.get("snippet", {}).get("title", "The Fiber Dad")

    social_service.save_token(
        session,
        platform="youtube",
        access_token=social_service.encrypt(creds.token),
        refresh_token=social_service.encrypt(creds.refresh_token) if creds.refresh_token else None,
        expires_at=creds.expiry,
        page_id=channel_id,
        page_name=channel_name,
        scope=" ".join(YOUTUBE_SCOPES),
    )
    return RedirectResponse("/settings/connections")


# ── LinkedIn ──────────────────────────────────────────────────────────────────

@router.get("/connect/linkedin")
async def connect_linkedin():
    if not settings.linkedin_client_id:
        return RedirectResponse("/settings/connections?error=linkedin_not_configured")
    state = secrets.token_urlsafe(32)
    _pending_states["linkedin"] = state
    params = {
        "response_type": "code",
        "client_id": settings.linkedin_client_id,
        "redirect_uri": f"{settings.base_url}/auth/callback/linkedin",
        "state": state,
        "scope": LINKEDIN_SCOPES,
    }
    return RedirectResponse(f"{LINKEDIN_AUTH_URL}?{urlencode(params)}")


@router.get("/callback/linkedin")
async def callback_linkedin(
    request: Request,
    session: Session = Depends(get_session),
):
    code = request.query_params.get("code")
    state = request.query_params.get("state")
    error = request.query_params.get("error")

    if error or not code:
        return RedirectResponse("/settings/connections?error=linkedin_denied")
    if state != _pending_states.pop("linkedin", None):
        return RedirectResponse("/settings/connections?error=linkedin_csrf")

    resp = requests.post(LINKEDIN_TOKEN_URL, data={
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": f"{settings.base_url}/auth/callback/linkedin",
        "client_id": settings.linkedin_client_id,
        "client_secret": settings.linkedin_client_secret,
    }, headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=10)
    resp.raise_for_status()
    data = resp.json()

    profile_resp = requests.get(
        "https://api.linkedin.com/v2/me",
        headers={"Authorization": f"Bearer {data['access_token']}"},
        timeout=10,
    )
    profile = profile_resp.json() if profile_resp.ok else {}
    first = profile.get("localizedFirstName", "")
    last = profile.get("localizedLastName", "")
    profile_id = profile.get("id", "")

    expires_at = datetime.now(timezone.utc) + timedelta(seconds=data.get("expires_in", 5184000))

    social_service.save_token(
        session,
        platform="linkedin",
        access_token=social_service.encrypt(data["access_token"]),
        refresh_token=social_service.encrypt(data["refresh_token"]) if data.get("refresh_token") else None,
        expires_at=expires_at,
        page_id=profile_id,
        page_name=f"{first} {last}".strip() or "Paul Hall",
        scope=LINKEDIN_SCOPES,
    )
    return RedirectResponse("/settings/connections")


# ── Google Calendar ───────────────────────────────────────────────────────────

def _gcal_flow() -> Flow:
    client_config = {
        "web": {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [f"{settings.base_url}/auth/callback/google_calendar"],
        }
    }
    return Flow.from_client_config(
        client_config,
        scopes=GCAL_SCOPES,
        redirect_uri=f"{settings.base_url}/auth/callback/google_calendar",
    )


@router.get("/connect/google_calendar")
async def connect_google_calendar():
    if not settings.google_client_id:
        return RedirectResponse("/settings/connections?error=gcal_not_configured")
    state = secrets.token_urlsafe(32)
    _pending_states["google_calendar"] = state
    flow = _gcal_flow()
    auth_url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        state=state,
        prompt="consent",
    )
    return RedirectResponse(auth_url)


@router.get("/callback/google_calendar")
async def callback_google_calendar(
    request: Request,
    session: Session = Depends(get_session),
):
    state = request.query_params.get("state")
    error = request.query_params.get("error")

    if error:
        return RedirectResponse("/settings/connections?error=gcal_denied")
    if state != _pending_states.pop("google_calendar", None):
        return RedirectResponse("/settings/connections?error=gcal_csrf")

    flow = _gcal_flow()
    auth_response = str(request.url).replace("http://", "https://", 1)
    flow.fetch_token(authorization_response=auth_response)
    creds = flow.credentials

    try:
        from googleapiclient.discovery import build as gbuild
        user_info_service = gbuild("oauth2", "v2", credentials=creds)
        userinfo = user_info_service.userinfo().get().execute()
        email = userinfo.get("email", "Google Calendar")
    except Exception:
        email = "Google Calendar"

    social_service.save_token(
        session,
        platform="google_calendar",
        access_token=social_service.encrypt(creds.token),
        refresh_token=social_service.encrypt(creds.refresh_token) if creds.refresh_token else None,
        expires_at=creds.expiry,
        page_id=email,
        page_name=email,
        scope=" ".join(GCAL_SCOPES),
    )
    return RedirectResponse("/settings/connections")


# ── Disconnect ────────────────────────────────────────────────────────────────

@router.post("/disconnect/{platform}")
async def disconnect(platform: str, session: Session = Depends(get_session)):
    if platform not in ("facebook", "youtube", "linkedin", "google_calendar"):
        return RedirectResponse("/settings/connections", status_code=303)
    social_service.delete_token(session, platform)
    return RedirectResponse("/settings/connections", status_code=303)
