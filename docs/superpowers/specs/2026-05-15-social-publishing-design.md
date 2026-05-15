# The Fiber Dad — Social Media Publishing Design (Phase 3)

**Date:** 2026-05-15
**Sub-project:** 3 of 4 — Social Media Publishing (Platform Connections + Post Composer/Publisher)
**Status:** Approved, ready for implementation planning

---

## Overview

Connect the dashboard to Facebook (Page), YouTube (Channel), and LinkedIn (personal profile/Company Page) to publish content directly. Built in two layers: **Platform Connections** (OAuth flows, token storage, settings UI) and **Post Composer + Publisher** (compose captions, attach NAS video, publish to selected platforms).

---

## Decisions Made

| Question | Answer | Design impact |
|---|---|---|
| Facebook | Page exists (not personal) | Full Graph API access, page_manage_posts permission |
| LinkedIn | Personal profile | OAuth built but may need MDP approval or Company Page; grayed out until connected |
| YouTube | Video uploads from NAS first | YouTube Data API v3 resumable upload; videos live at /mnt/truenas |
| OAuth approach | Direct OAuth in FastAPI | /auth/connect/{platform} + /auth/callback/{platform} routes |
| dashboard URL | dashboard.thefiberdad.com live | OAuth callbacks registered with each platform's developer console |

---

## Architecture

### New Files

```
social/
├── models.py         EXTEND — add PlatformToken model
├── service.py        CREATE — post CRUD + token management
├── routes.py         REPLACE stub — composer, history, NAS browser
├── auth.py           CREATE — OAuth flow handlers (all 3 platforms)
└── publishers/
    ├── __init__.py   CREATE
    ├── facebook.py   CREATE — Graph API page post + video upload
    ├── youtube.py    CREATE — YouTube Data API v3 video upload
    └── linkedin.py   CREATE — LinkedIn ugcPosts API

templates/
├── social.html                      REPLACE stub — composer + history
├── settings_connections.html        CREATE — platform connect/disconnect UI
└── partials/
    ├── post_item.html               CREATE — post card (status, platforms, date)
    └── nas_browser.html             CREATE — file picker from /mnt/truenas

static/style.css       EXTEND — publisher status styles, platform badge colors

config.py              EXTEND — add ENCRYPTION_KEY, per-platform app credentials
```

### Data Flow — Publishing

```
User fills composer → POST /social/publish
  → social/service.py: create Post record (status=publishing)
  → for each selected platform:
      publisher.post(token, caption, media_path) → platform API
  → update Post.status = "posted" | "failed"
  → return result partial (✅ Facebook — posted, ✅ YouTube — uploading)
```

### Data Flow — OAuth

```
User clicks "Connect" → GET /auth/connect/facebook
  → redirect to https://www.facebook.com/v18.0/dialog/oauth?...
  → user approves → Facebook redirects to /auth/callback/facebook?code=...
  → exchange code for token → encrypt → store in PlatformToken table
  → redirect to /settings/connections
```

---

## Database Changes

### Add PlatformToken to social/models.py

```python
class PlatformToken(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    platform: str                    # "facebook", "youtube", "linkedin"
    access_token: str                # Fernet-encrypted
    refresh_token: Optional[str] = None  # Fernet-encrypted
    expires_at: Optional[datetime] = None
    page_id: Optional[str] = None   # Facebook Page ID or YouTube channel ID
    page_name: Optional[str] = None # Display name (e.g. "The Fiber Dad")
    scope: Optional[str] = None     # Granted permissions
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
```

Token encryption uses Fernet (from `cryptography` package). Encryption key stored as `ENCRYPTION_KEY` in `.env` (32-byte base64 URL-safe key, generated once with `Fernet.generate_key()`).

---

## Platform Connections (Phase 3a)

### Settings Page (`/settings/connections`)

- Shows each platform as a card: logo, connection status (green dot = connected), account name, token expiry, permissions granted
- Connected: shows Refresh Token + Disconnect buttons
- Not connected: shows Connect → button
- LinkedIn card shows ⚠️ warning about personal profile API restrictions

### OAuth Routes (`social/auth.py` + registered in `main.py`)

| Route | Description |
|---|---|
| `GET /auth/connect/facebook` | Redirect to Facebook OAuth dialog |
| `GET /auth/callback/facebook` | Exchange code, store token, redirect to /settings/connections |
| `GET /auth/connect/youtube` | Redirect to Google OAuth consent screen |
| `GET /auth/callback/youtube` | Exchange code, store token, redirect |
| `GET /auth/connect/linkedin` | Redirect to LinkedIn OAuth dialog |
| `GET /auth/callback/linkedin` | Exchange code, store token, redirect |
| `POST /auth/disconnect/{platform}` | Delete token from DB |
| `POST /auth/refresh/facebook` | Exchange for new 60-day long-lived token |

### Developer Console Setup (manual, one-time per platform)

**Facebook:**
- Create App at developers.facebook.com (type: Business)
- Add "Facebook Login" product
- Add OAuth redirect URI: `https://dashboard.thefiberdad.com/auth/callback/facebook`
- Request permissions: `pages_manage_posts`, `pages_read_engagement`, `pages_show_list`
- Store App ID + App Secret in `.env` as `FACEBOOK_APP_ID`, `FACEBOOK_APP_SECRET`

**YouTube:**
- Create project at console.cloud.google.com
- Enable YouTube Data API v3
- Create OAuth 2.0 credentials (Web Application type)
- Add redirect URI: `https://dashboard.thefiberdad.com/auth/callback/youtube`
- Store Client ID + Secret as `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`
- Scopes: `https://www.googleapis.com/auth/youtube.upload`

**LinkedIn:**
- Create App at developer.linkedin.com
- Add redirect URI: `https://dashboard.thefiberdad.com/auth/callback/linkedin`
- Store Client ID + Secret as `LINKEDIN_CLIENT_ID`, `LINKEDIN_CLIENT_SECRET`
- Scope: `w_member_social` (requires Marketing Developer Program for personal profiles)
- Note: Dashboard shows LinkedIn as available but warns about MDP requirement

---

## Post Composer + Publisher (Phase 3b)

### Social Page (`/social/`) — replaces stub

**Left panel — Composer:**
- Caption textarea (manual entry or Claude-generated)
- "✨ Generate with Claude" button → POST /social/generate → calls Claude API directly (Anthropic SDK, same business context as `fiberdad_content_generator.py`) → returns generated caption into textarea. Note: `fiberdad_content_generator.py` is a Tkinter GUI script — the route calls the Claude API independently, not by importing that script.
- Platform checkboxes (only connected platforms are enabled; unconnected are grayed)
- "Attach video/image" — shows current NAS path + "Browse NAS" button → opens `/social/browse-nas` partial
- Post timing: "Post now" radio OR "Schedule for" + datetime picker
- Publish button: "🚀 Publish to [selected platforms]"

**Right panel — History:**
- List of recent Posts: title, platform badges, status badge (Posted/Scheduled/Draft), date
- Each card clickable → expand to show caption + publish results per platform

### NAS Browser (`/social/browse-nas?path=/mnt/truenas`)

- Returns HTMX partial listing files/folders at the given path
- Filters to video files (.mp4, .mov, .avi) and images (.jpg, .png)
- Click file → fills `media_path` hidden input in composer and dismisses panel

### Routes (social/routes.py)

| Method | Path | Description |
|---|---|---|
| GET | `/social/` | Composer + history full page |
| POST | `/social/publish` | Publish post to selected platforms now |
| POST | `/social/save-draft` | Save as draft without publishing |
| POST | `/social/generate` | Generate caption via Claude API |
| GET | `/social/browse-nas` | NAS file browser partial |
| GET | `/social/posts` | Post history partial (HTMX) |
| DELETE | `/social/post/{id}` | Delete draft/scheduled post |
| GET | `/settings/connections` | Platform connections settings page |

### Publisher Modules

**`social/publishers/facebook.py`**
- `post_text(token, page_id, message)` → POST `/v18.0/{page_id}/feed`
- `post_video(token, page_id, message, video_path)` → POST `/v18.0/{page_id}/videos` (multipart)
- Returns `{"id": "page_post_id"}` or raises `PublishError`

**`social/publishers/youtube.py`**
- `upload_video(token, title, description, video_path, privacy="public")` → YouTube resumable upload
- Uses `google-api-python-client` + `google-auth-oauthlib`
- Returns `{"id": "youtube_video_id"}` or raises `PublishError`

**`social/publishers/linkedin.py`**
- `post_text(token, author_urn, message)` → POST `/v2/ugcPosts`
- Returns `{"id": "urn:li:share:..."}` or raises `PublishError`
- Note: video upload for LinkedIn is out of scope (requires separate Asset API flow)

### Post Status Tracking

After publishing, a `PostResult` record is stored per platform:

```python
class PostResult(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    post_id: int = Field(foreign_key="post.id")
    platform: str                     # "facebook", "youtube", "linkedin"
    status: str = "pending"           # "pending", "published", "failed"
    platform_post_id: Optional[str] = None  # ID returned by platform API
    error_message: Optional[str] = None
    published_at: Optional[datetime] = None
```

---

## CSS Additions

New classes for social module:
- `.platform-card` — connection card in settings
- `.platform-card.connected` — green left border
- `.platform-status` — dot + text status
- `.composer-panel`, `.history-panel` — two-column layout
- `.post-card` — history item card
- `.publish-status` — result badge after posting

---

## Dependencies to Add

```
# Add to requirements.txt
cryptography==42.0.8          # Fernet token encryption
google-api-python-client==2.128.0
google-auth-oauthlib==1.2.0
requests==2.31.0              # Facebook + LinkedIn API calls
```

---

## Out of Scope (Phase 3)

- TikTok (API requires separate developer program approval)
- Scheduled post auto-publishing daemon (posts are stored with `scheduled_at`; auto-dispatch is Phase 4)
- LinkedIn video upload (requires separate Asset API flow)
- Analytics / engagement metrics from platforms
- Multi-page Facebook management
- YouTube community posts (text only, video upload is the focus)
- Token auto-refresh background job (tokens refreshed on next use via middleware)
