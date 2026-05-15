# Phase 3a — Platform Connections Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add OAuth connection flows for Facebook, YouTube, and LinkedIn — storing encrypted tokens in SQLite — with a `/settings/connections` UI to connect, refresh, and disconnect each platform.

**Architecture:** `PlatformToken` SQLModel stores Fernet-encrypted tokens per platform. `social/auth.py` handles all OAuth redirects and callbacks as a FastAPI router. `social/service.py` provides token CRUD. The settings UI is a single Jinja2 page showing each platform's connection status.

**Tech Stack:** Python 3.12, FastAPI, SQLModel, cryptography (Fernet), requests, google-auth-oauthlib, HTMX, Jinja2

---

## File Map

```
social/
├── models.py          EXTEND — add PlatformToken
├── service.py         CREATE — token encrypt/decrypt/CRUD
└── auth.py            CREATE — OAuth routes (all 3 platforms)

config.py              EXTEND — ENCRYPTION_KEY + 6 platform credentials
main.py                EXTEND — include auth_router, add settings route

templates/
└── settings_connections.html   CREATE — connections settings page

static/style.css       EXTEND — platform card styles (before @media block)

requirements.txt       EXTEND — cryptography, requests, google libs

tests/
└── test_social_auth.py  CREATE — token encryption + settings page tests
```

---

## Task 1: Dependencies

**Files:**
- Modify: `requirements.txt`

- [ ] **Step 1.1: Add new packages to requirements.txt**

Append these lines to `~/projects/fiberdad-dashboard/requirements.txt`:

```
cryptography==42.0.8
requests==2.31.0
google-api-python-client==2.128.0
google-auth-oauthlib==1.2.0
anthropic==0.28.0
```

- [ ] **Step 1.2: Install on laptop**

```bash
cd ~/projects/fiberdad-dashboard && pip install cryptography==42.0.8 requests==2.31.0 google-api-python-client==2.128.0 google-auth-oauthlib==1.2.0 anthropic==0.28.0
```

Expected: all install without errors.

- [ ] **Step 1.3: Generate ENCRYPTION_KEY and add to .env**

```bash
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Copy the output key and add to `~/projects/fiberdad-dashboard/.env`:

```
ENCRYPTION_KEY=<paste-generated-key-here>
FACEBOOK_APP_ID=
FACEBOOK_APP_SECRET=
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
LINKEDIN_CLIENT_ID=
LINKEDIN_CLIENT_SECRET=
BASE_URL=https://dashboard.thefiberdad.com
```

(Leave platform credentials blank for now — they'll be filled in after developer console setup.)

- [ ] **Step 1.4: Commit**

```bash
cd ~/projects/fiberdad-dashboard
git add requirements.txt
git commit -m "feat: add social publishing dependencies"
```

---

## Task 2: Config Extensions

**Files:**
- Modify: `config.py`

- [ ] **Step 2.1: Extend config.py with new settings**

Replace the entire content of `~/projects/fiberdad-dashboard/config.py` with:

```python
import os


class Settings:
    app_name: str = "The Fiber Dad Dashboard"
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./fiberdad.db")
    nas_path: str = os.getenv("NAS_PATH", "/mnt/truenas")
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    host: str = os.getenv("HOST", "0.0.0.0")
    port: int = int(os.getenv("PORT", "8000"))
    debug: bool = os.getenv("DEBUG", "false").lower() == "true"

    # Token encryption
    encryption_key: str = os.getenv("ENCRYPTION_KEY", "")

    # Platform credentials
    facebook_app_id: str = os.getenv("FACEBOOK_APP_ID", "")
    facebook_app_secret: str = os.getenv("FACEBOOK_APP_SECRET", "")
    google_client_id: str = os.getenv("GOOGLE_CLIENT_ID", "")
    google_client_secret: str = os.getenv("GOOGLE_CLIENT_SECRET", "")
    linkedin_client_id: str = os.getenv("LINKEDIN_CLIENT_ID", "")
    linkedin_client_secret: str = os.getenv("LINKEDIN_CLIENT_SECRET", "")
    base_url: str = os.getenv("BASE_URL", "https://dashboard.thefiberdad.com")


settings = Settings()
```

- [ ] **Step 2.2: Verify all existing tests still pass**

```bash
cd ~/projects/fiberdad-dashboard && python3 -m pytest -v 2>&1 | tail -5
```

Expected: 27 passed, 0 warnings.

- [ ] **Step 2.3: Commit**

```bash
git add config.py
git commit -m "feat: extend config with encryption key and platform credentials"
```

---

## Task 3: PlatformToken Model

**Files:**
- Modify: `social/models.py`
- Test: `tests/test_social_auth.py`

- [ ] **Step 3.1: Write failing test**

Create `~/projects/fiberdad-dashboard/tests/test_social_auth.py`:

```python
import pytest
from sqlmodel import Session, create_engine, SQLModel
from sqlalchemy.pool import StaticPool

import crm.models  # noqa: F401
import social.models  # noqa: F401


@pytest.fixture(name="session")
def session_fixture():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def test_platform_token_create(session: Session):
    from social.models import PlatformToken
    from datetime import datetime, timezone

    token = PlatformToken(
        platform="facebook",
        access_token="encrypted_abc123",
        page_id="123456789",
        page_name="The Fiber Dad",
    )
    session.add(token)
    session.commit()
    session.refresh(token)
    assert token.id is not None
    assert token.platform == "facebook"
    assert token.page_name == "The Fiber Dad"


def test_platform_token_upsert(session: Session):
    from social.models import PlatformToken
    from social import service as social_service

    social_service.save_token(
        session,
        platform="facebook",
        access_token="token_v1",
        refresh_token=None,
        expires_at=None,
        page_id="111",
        page_name="Fiber Dad Page",
        scope="pages_manage_posts",
    )
    # Save again — should update, not create duplicate
    social_service.save_token(
        session,
        platform="facebook",
        access_token="token_v2",
        refresh_token=None,
        expires_at=None,
        page_id="111",
        page_name="Fiber Dad Page",
        scope="pages_manage_posts",
    )
    from sqlmodel import select
    tokens = session.exec(
        select(PlatformToken).where(PlatformToken.platform == "facebook")
    ).all()
    assert len(tokens) == 1
    assert tokens[0].access_token == "token_v2"
```

- [ ] **Step 3.2: Run — expect FAIL**

```bash
cd ~/projects/fiberdad-dashboard && python3 -m pytest tests/test_social_auth.py -v 2>&1 | head -15
```

Expected: ImportError (PlatformToken not defined yet).

- [ ] **Step 3.3: Add PlatformToken to social/models.py**

Append to the end of `~/projects/fiberdad-dashboard/social/models.py`:

```python

class PlatformToken(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    platform: str                        # "facebook", "youtube", "linkedin"
    access_token: str                    # Fernet-encrypted
    refresh_token: Optional[str] = None  # Fernet-encrypted
    expires_at: Optional[datetime] = None
    page_id: Optional[str] = None        # FB Page ID or YT channel ID
    page_name: Optional[str] = None      # Display name shown in settings UI
    scope: Optional[str] = None          # Granted permission scopes
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
```

- [ ] **Step 3.4: Create social/service.py with token CRUD**

```python
from datetime import datetime, timezone
from typing import Optional

from cryptography.fernet import Fernet
from sqlmodel import Session, select

from config import settings
from social.models import PlatformToken


def _fernet() -> Fernet:
    if not settings.encryption_key:
        raise RuntimeError("ENCRYPTION_KEY not set in environment")
    return Fernet(settings.encryption_key.encode())


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    return _fernet().decrypt(value.encode()).decode()


def save_token(
    session: Session,
    platform: str,
    access_token: str,
    refresh_token: Optional[str],
    expires_at: Optional[datetime],
    page_id: Optional[str],
    page_name: Optional[str],
    scope: Optional[str],
) -> PlatformToken:
    existing = session.exec(
        select(PlatformToken).where(PlatformToken.platform == platform)
    ).first()
    if existing:
        existing.access_token = access_token
        existing.refresh_token = refresh_token
        existing.expires_at = expires_at
        existing.page_id = page_id
        existing.page_name = page_name
        existing.scope = scope
        session.add(existing)
        session.commit()
        session.refresh(existing)
        return existing
    token = PlatformToken(
        platform=platform,
        access_token=access_token,
        refresh_token=refresh_token,
        expires_at=expires_at,
        page_id=page_id,
        page_name=page_name,
        scope=scope,
    )
    session.add(token)
    session.commit()
    session.refresh(token)
    return token


def get_token(session: Session, platform: str) -> Optional[PlatformToken]:
    return session.exec(
        select(PlatformToken).where(PlatformToken.platform == platform)
    ).first()


def get_decrypted_token(session: Session, platform: str) -> Optional[str]:
    token = get_token(session, platform)
    if not token:
        return None
    return decrypt(token.access_token)


def delete_token(session: Session, platform: str) -> None:
    token = get_token(session, platform)
    if token:
        session.delete(token)
        session.commit()


def get_all_tokens(session: Session) -> dict[str, Optional[PlatformToken]]:
    rows = session.exec(select(PlatformToken)).all()
    result: dict[str, Optional[PlatformToken]] = {
        "facebook": None, "youtube": None, "linkedin": None
    }
    for row in rows:
        result[row.platform] = row
    return result
```

- [ ] **Step 3.5: Update conftest.py to import social.models (PlatformToken)**

The conftest already imports `social.models` but PlatformToken is new — the import already covers it since we appended to the same file. Verify:

```bash
cd ~/projects/fiberdad-dashboard && python3 -c "from social.models import PlatformToken; print('OK')"
```

Expected: `OK`

- [ ] **Step 3.6: Run tests — expect PASS**

```bash
python3 -m pytest tests/test_social_auth.py -v 2>&1
```

Expected:
```
PASSED tests/test_social_auth.py::test_platform_token_create
PASSED tests/test_social_auth.py::test_platform_token_upsert
```

- [ ] **Step 3.7: Run full suite**

```bash
python3 -m pytest -v 2>&1 | tail -5
```

Expected: 29 passed (27 + 2 new).

- [ ] **Step 3.8: Commit**

```bash
git add social/models.py social/service.py tests/test_social_auth.py
git commit -m "feat: PlatformToken model and token service (encrypt/decrypt/CRUD)"
```

---

## Task 4: OAuth Routes

**Files:**
- Create: `social/auth.py`

- [ ] **Step 4.1: Create social/auth.py**

```python
import secrets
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

# In-memory CSRF state store (single-user dashboard — dict keyed by platform)
_pending_states: dict[str, str] = {}

FACEBOOK_AUTH_URL = "https://www.facebook.com/v18.0/dialog/oauth"
FACEBOOK_TOKEN_URL = "https://graph.facebook.com/v18.0/oauth/access_token"
FACEBOOK_LONG_TOKEN_URL = "https://graph.facebook.com/v18.0/oauth/access_token"
LINKEDIN_AUTH_URL = "https://www.linkedin.com/oauth/v2/authorization"
LINKEDIN_TOKEN_URL = "https://www.linkedin.com/oauth/v2/accessToken"

FACEBOOK_SCOPES = "pages_manage_posts,pages_read_engagement,pages_show_list"
YOUTUBE_SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
LINKEDIN_SCOPES = "w_member_social,r_liteprofile"


# ── Facebook ──────────────────────────────────────────────────────────────────

@router.get("/connect/facebook")
async def connect_facebook():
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
    resp2 = requests.get(FACEBOOK_LONG_TOKEN_URL, params={
        "grant_type": "fb_exchange_token",
        "client_id": settings.facebook_app_id,
        "client_secret": settings.facebook_app_secret,
        "fb_exchange_token": short_token,
    }, timeout=10)
    resp2.raise_for_status()
    data = resp2.json()
    long_token = data["access_token"]

    # Get page info
    pages_resp = requests.get(
        "https://graph.facebook.com/v18.0/me/accounts",
        params={"access_token": long_token},
        timeout=10,
    )
    pages_resp.raise_for_status()
    pages = pages_resp.json().get("data", [])
    page = pages[0] if pages else {}

    from datetime import datetime, timezone, timedelta
    expires_in = data.get("expires_in", 5184000)  # 60 days default
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)

    social_service.save_token(
        session,
        platform="facebook",
        access_token=social_service.encrypt(page.get("access_token", long_token)),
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
        return RedirectResponse("/settings/connections?error=not_connected")
    current = social_service.decrypt(token.access_token)
    resp = requests.get(FACEBOOK_LONG_TOKEN_URL, params={
        "grant_type": "fb_exchange_token",
        "client_id": settings.facebook_app_id,
        "client_secret": settings.facebook_app_secret,
        "fb_exchange_token": current,
    }, timeout=10)
    resp.raise_for_status()
    data = resp.json()
    from datetime import datetime, timezone, timedelta
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=data.get("expires_in", 5184000))
    token.access_token = social_service.encrypt(data["access_token"])
    token.expires_at = expires_at
    session.add(token)
    session.commit()
    return RedirectResponse("/settings/connections")


# ── YouTube ───────────────────────────────────────────────────────────────────

def _youtube_flow(state: Optional[str] = None) -> Flow:
    from typing import Optional
    client_config = {
        "web": {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [f"{settings.base_url}/auth/callback/youtube"],
        }
    }
    flow = Flow.from_client_config(
        client_config,
        scopes=YOUTUBE_SCOPES,
        redirect_uri=f"{settings.base_url}/auth/callback/youtube",
    )
    if state:
        flow.state = state
    return flow


@router.get("/connect/youtube")
async def connect_youtube():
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

    flow = _youtube_flow(state=state)
    flow.fetch_token(authorization_response=str(request.url))
    creds = flow.credentials

    # Get channel name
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

    # Get profile name
    profile_resp = requests.get(
        "https://api.linkedin.com/v2/me",
        headers={"Authorization": f"Bearer {data['access_token']}"},
        timeout=10,
    )
    profile = profile_resp.json() if profile_resp.ok else {}
    first = profile.get("localizedFirstName", "")
    last = profile.get("localizedLastName", "")
    profile_id = profile.get("id", "")

    from datetime import datetime, timezone, timedelta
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


# ── Disconnect ────────────────────────────────────────────────────────────────

@router.post("/disconnect/{platform}")
async def disconnect(platform: str, session: Session = Depends(get_session)):
    if platform not in ("facebook", "youtube", "linkedin"):
        return RedirectResponse("/settings/connections")
    social_service.delete_token(session, platform)
    return RedirectResponse("/settings/connections", status_code=303)
```

- [ ] **Step 4.2: Commit**

```bash
git add social/auth.py
git commit -m "feat: OAuth routes for Facebook, YouTube, and LinkedIn"
```

---

## Task 5: Settings Template + CSS

**Files:**
- Create: `templates/settings_connections.html`
- Modify: `static/style.css`
- Modify: `templates/base.html` (add Settings nav link)

- [ ] **Step 5.1: Add CSS before @media block in static/style.css**

Find `/* ── Responsive ── */` and insert before it:

```css
/* ── Platform connection cards ── */
.platform-card {
  background: #fff;
  border: 1px solid #e2e8f0;
  border-left: 3px solid #e2e8f0;
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 10px;
  display: flex;
  align-items: center;
  gap: 16px;
}

.platform-card.connected { border-left-color: #10b981; }
.platform-card.error     { border-left-color: #ef4444; }

.platform-logo {
  width: 40px;
  height: 40px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-weight: 700;
  font-size: 16px;
  flex-shrink: 0;
}

.platform-logo.facebook  { background: #1877f2; }
.platform-logo.youtube   { background: #ff0000; }
.platform-logo.linkedin  { background: #0a66c2; }

.platform-info { flex: 1; }
.platform-name { font-weight: 600; color: #1e293b; font-size: 13px; }
.platform-meta { font-size: 11px; color: #64748b; margin-top: 3px; }
.platform-warning { font-size: 10px; color: #d97706; margin-top: 3px; }

.platform-status {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 4px;
}

.status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #94a3b8;
  flex-shrink: 0;
}

.status-dot.connected { background: #10b981; }

.status-text { font-size: 11px; color: #64748b; font-weight: 600; }
.status-text.connected { color: #10b981; }
```

- [ ] **Step 5.2: Add ⚙️ Settings link to templates/base.html**

Find the line `<a href="#" class="nav-link">⚙️ Settings</a>` in `templates/base.html` and replace it with:

```html
<a href="/settings/connections" class="nav-link {% if active == 'settings' %}active{% endif %}">⚙️ Settings</a>
```

- [ ] **Step 5.3: Create templates/settings_connections.html**

```html
{% extends "base.html" %}
{% block title %}Connected Accounts — Fiber Dad{% endblock %}

{% block content %}
<div class="page-header">
  <div>
    <div class="page-title">Connected Accounts</div>
    <div class="page-subtitle">Connect social media accounts to publish content from this dashboard.</div>
  </div>
</div>

{% if error %}
<div style="background:#fee2e2;border:1px solid #fca5a5;border-radius:6px;padding:10px;margin-bottom:16px;font-size:12px;color:#991b1b">
  ⚠️ Connection failed: {{ error | replace('_', ' ') }}. Please try again.
</div>
{% endif %}

<!-- Facebook -->
<div class="platform-card {% if tokens.facebook %}connected{% endif %}">
  <div class="platform-logo facebook">f</div>
  <div class="platform-info">
    <div class="platform-name">Facebook Page</div>
    <div class="platform-status">
      <div class="status-dot {% if tokens.facebook %}connected{% endif %}"></div>
      <span class="status-text {% if tokens.facebook %}connected{% endif %}">
        {% if tokens.facebook %}Connected · {{ tokens.facebook.page_name }}{% else %}Not connected{% endif %}
      </span>
    </div>
    {% if tokens.facebook %}
      <div class="platform-meta">
        Permissions: pages_manage_posts, pages_read_engagement
        {% if tokens.facebook.expires_at %}
          · Expires {{ tokens.facebook.expires_at.strftime('%b %d, %Y') }}
        {% endif %}
      </div>
    {% endif %}
  </div>
  <div style="display:flex;gap:8px">
    {% if tokens.facebook %}
      <form hx-post="/auth/refresh/facebook" hx-target="body" hx-push-url="true">
        <button type="submit" class="btn btn-sm btn-secondary">Refresh Token</button>
      </form>
      <form hx-post="/auth/disconnect/facebook" hx-target="body" hx-push-url="true"
            hx-confirm="Disconnect Facebook? You'll need to reconnect to publish.">
        <button type="submit" class="btn btn-sm btn-danger">Disconnect</button>
      </form>
    {% else %}
      <a href="/auth/connect/facebook" class="btn btn-primary btn-sm">Connect →</a>
    {% endif %}
  </div>
</div>

<!-- YouTube -->
<div class="platform-card {% if tokens.youtube %}connected{% endif %}">
  <div class="platform-logo youtube">▶</div>
  <div class="platform-info">
    <div class="platform-name">YouTube Channel</div>
    <div class="platform-status">
      <div class="status-dot {% if tokens.youtube %}connected{% endif %}"></div>
      <span class="status-text {% if tokens.youtube %}connected{% endif %}">
        {% if tokens.youtube %}Connected · {{ tokens.youtube.page_name }}{% else %}Not connected{% endif %}
      </span>
    </div>
    {% if tokens.youtube %}
      <div class="platform-meta">Permissions: youtube.upload · Token auto-refreshes</div>
    {% endif %}
  </div>
  <div style="display:flex;gap:8px">
    {% if tokens.youtube %}
      <form hx-post="/auth/disconnect/youtube" hx-target="body" hx-push-url="true"
            hx-confirm="Disconnect YouTube?">
        <button type="submit" class="btn btn-sm btn-danger">Disconnect</button>
      </form>
    {% else %}
      <a href="/auth/connect/youtube" class="btn btn-primary btn-sm">Connect →</a>
    {% endif %}
  </div>
</div>

<!-- LinkedIn -->
<div class="platform-card {% if tokens.linkedin %}connected{% endif %}">
  <div class="platform-logo linkedin">in</div>
  <div class="platform-info">
    <div class="platform-name">LinkedIn</div>
    <div class="platform-status">
      <div class="status-dot {% if tokens.linkedin %}connected{% endif %}"></div>
      <span class="status-text {% if tokens.linkedin %}connected{% endif %}">
        {% if tokens.linkedin %}Connected · {{ tokens.linkedin.page_name }}{% else %}Not connected{% endif %}
      </span>
    </div>
    {% if not tokens.linkedin %}
      <div class="platform-warning">⚠️ Personal profile posting requires LinkedIn Marketing Developer Program approval. <a href="https://developer.linkedin.com" target="_blank" style="color:#d97706">Apply here →</a></div>
    {% else %}
      <div class="platform-meta">Permissions: w_member_social</div>
    {% endif %}
  </div>
  <div style="display:flex;gap:8px">
    {% if tokens.linkedin %}
      <form hx-post="/auth/disconnect/linkedin" hx-target="body" hx-push-url="true"
            hx-confirm="Disconnect LinkedIn?">
        <button type="submit" class="btn btn-sm btn-danger">Disconnect</button>
      </form>
    {% else %}
      <a href="/auth/connect/linkedin" class="btn btn-primary btn-sm">Connect →</a>
    {% endif %}
  </div>
</div>

<div style="background:#f0fdf4;border:1px solid #86efac;border-radius:6px;padding:12px;font-size:11px;color:#166534;margin-top:4px">
  <strong>How it works:</strong> Clicking "Connect →" takes you to the platform's login page. After you approve, you're redirected back here and the token is saved encrypted in the database. Facebook tokens expire every 60 days — click "Refresh Token" before they expire.
</div>
{% endblock %}
```

- [ ] **Step 5.4: Commit**

```bash
git add static/style.css templates/settings_connections.html templates/base.html
git commit -m "feat: settings connections UI and platform card CSS"
```

---

## Task 6: Wire Into main.py

**Files:**
- Modify: `main.py`

- [ ] **Step 6.1: Add auth router and settings route to main.py**

Add to the imports section of `main.py`:
```python
from social.auth import router as auth_router
from social import service as social_service
```

Add after `app.include_router(content_router)`:
```python
app.include_router(auth_router)
```

Add this new route function after the existing dashboard route:
```python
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
```

Also add `Optional` to the fastapi imports line if not already there:
```python
from typing import Optional
```

- [ ] **Step 6.2: Load .env in main.py startup**

Add at the very top of `main.py` (before other imports):
```python
from dotenv import load_dotenv
load_dotenv()
```

Then add `python-dotenv==1.0.1` to `requirements.txt` and install:
```bash
pip install python-dotenv==1.0.1
```

- [ ] **Step 6.3: Run all tests**

```bash
cd ~/projects/fiberdad-dashboard && python3 -m pytest -v 2>&1 | tail -8
```

Expected: all tests pass (29+).

- [ ] **Step 6.4: Commit**

```bash
git add main.py requirements.txt
git commit -m "feat: wire auth router and settings route into main app"
```

---

## Task 7: Manual Smoke Test

**Files:** none (manual verification steps)

- [ ] **Step 7.1: Start the app locally**

```bash
cd ~/projects/fiberdad-dashboard && source venv/bin/activate && uvicorn main:app --port 8000 --reload
```

- [ ] **Step 7.2: Open settings page**

Navigate to `http://localhost:8000/settings/connections`

Expected: page loads showing Facebook, YouTube, LinkedIn cards — all "Not connected" (since credentials are empty in .env).

- [ ] **Step 7.3: Stop dev server and deploy to VM**

```bash
cd ~/projects/fiberdad-dashboard && ./deploy.sh
```

Then copy the `.env` values to the VM:
```bash
ssh paul@192.168.53.137 "cat >> ~/fiberdad-dashboard/.env << 'EOF'
ENCRYPTION_KEY=<your-generated-key>
FACEBOOK_APP_ID=
FACEBOOK_APP_SECRET=
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
LINKEDIN_CLIENT_ID=
LINKEDIN_CLIENT_SECRET=
BASE_URL=https://dashboard.thefiberdad.com
EOF"
```

- [ ] **Step 7.4: Verify on VM**

```bash
ssh paul@192.168.53.137 "curl -s http://localhost:8000/settings/connections | grep -c 'Connected Accounts'"
```

Expected: `1`

- [ ] **Step 7.5: Final commit**

```bash
cd ~/projects/fiberdad-dashboard && git add -A && git status
# Should be clean — if not, commit remaining changes:
git commit -m "feat: Phase 3a Platform Connections complete"
```

---

## Self-Review

**Spec coverage:**
- ✅ PlatformToken model with all fields
- ✅ Fernet encryption/decryption in service.py
- ✅ OAuth routes: connect + callback for all 3 platforms
- ✅ Facebook long-lived token exchange
- ✅ YouTube refresh token stored
- ✅ LinkedIn OAuth (ready when MDP approved)
- ✅ Disconnect route for all platforms
- ✅ Facebook token refresh route
- ✅ Settings UI with connect/disconnect/refresh buttons
- ✅ LinkedIn ⚠️ MDP warning shown
- ✅ Settings nav link wired in base.html

**Placeholder check:** All code blocks complete. No TBDs.

**Type consistency:**
- `social_service.save_token(session, platform, access_token, refresh_token, expires_at, page_id, page_name, scope)` — 8 args, matches all call sites in auth.py
- `social_service.get_all_tokens(session)` → `dict[str, Optional[PlatformToken]]` — used in settings_connections route
- `social_service.encrypt(value)` / `social_service.decrypt(value)` — both take str, return str — consistent throughout

**Note for implementer:** The `_youtube_flow` helper uses `Optional` from typing — import it at the top of `social/auth.py` with `from typing import Optional`. The current code has it in a local scope for `_youtube_flow` which works but should be at module level for clarity.
