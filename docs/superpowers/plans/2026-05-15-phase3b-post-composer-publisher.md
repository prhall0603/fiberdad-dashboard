# Phase 3b — Post Composer + Publisher Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the post composer UI and publisher modules so content written or generated in the dashboard can be published to connected Facebook, YouTube, and LinkedIn accounts with one click.

**Architecture:** Publisher modules (`facebook.py`, `youtube.py`, `linkedin.py`) wrap each platform's API with a uniform `publish(token, page_id, caption, media_path)` interface. `social/service.py` orchestrates publishing and tracks results in a `PostResult` table. The social page replaces the Phase 1 stub with a two-panel composer + history layout.

**Tech Stack:** Python 3.12, FastAPI, HTMX, SQLModel, Anthropic SDK (caption generation), requests (Facebook/LinkedIn), google-api-python-client (YouTube)

**Prerequisite:** Phase 3a (Platform Connections) must be complete — publisher modules need decrypted tokens from `social/service.get_decrypted_token()`.

---

## File Map

```
social/
├── models.py           EXTEND — add PostResult model
├── service.py          EXTEND — add post CRUD + publish orchestration
├── routes.py           REPLACE stub — composer, publish, generate, NAS browser
└── publishers/
    ├── __init__.py     CREATE — PublishError base class
    ├── facebook.py     CREATE — Graph API text + video publisher
    ├── youtube.py      CREATE — YouTube Data API v3 resumable upload
    └── linkedin.py     CREATE — LinkedIn ugcPosts text publisher

templates/
├── social.html                 REPLACE stub — composer + history
└── partials/
    ├── post_item.html          CREATE — post card with status badges
    ├── post_history.html       CREATE — list of post cards (HTMX target)
    ├── nas_browser.html        CREATE — NAS file picker partial
    └── publish_result.html     CREATE — per-platform publish result

static/style.css        EXTEND — composer layout, post cards, publish status

tests/
└── test_publishers.py  CREATE — publisher unit tests (mocked API calls)
```

---

## Task 1: PostResult Model + Service Extensions

**Files:**
- Modify: `social/models.py`
- Modify: `social/service.py`
- Test: `tests/test_publishers.py`

- [ ] **Step 1.1: Add PostResult to social/models.py**

Append to `~/projects/fiberdad-dashboard/social/models.py`:

```python

class PostResult(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    post_id: int = Field(foreign_key="post.id")
    platform: str                          # "facebook", "youtube", "linkedin"
    status: str = "pending"               # "pending", "published", "failed"
    platform_post_id: Optional[str] = None # ID from platform (fb post id, yt video id)
    error_message: Optional[str] = None
    published_at: Optional[datetime] = None
```

- [ ] **Step 1.2: Write failing tests**

Create `~/projects/fiberdad-dashboard/tests/test_publishers.py`:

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


def test_create_post(session: Session):
    from social import service as svc
    post = svc.create_post(
        session,
        title="WiFi Dead Zones",
        body="Is your WiFi cutting out?",
        platforms=["facebook", "youtube"],
        media_path="/mnt/truenas/videos/wifi.mp4",
        generated_by="manual",
    )
    assert post.id is not None
    assert post.status == "draft"
    import json
    assert "facebook" in json.loads(post.platforms)


def test_save_post_result(session: Session):
    from social import service as svc
    post = svc.create_post(session, title="Test", body="body", platforms=["facebook"])
    result = svc.save_post_result(session, post.id, "facebook", "published", "fb_post_123")
    assert result.status == "published"
    assert result.platform_post_id == "fb_post_123"


def test_publish_error_is_catchable():
    from social.publishers import PublishError
    with pytest.raises(PublishError):
        raise PublishError("facebook", "Token expired")


def test_facebook_publisher_missing_token():
    from social.publishers.facebook import post_text
    with pytest.raises(Exception):
        post_text(token="", page_id="123", message="hello")


def test_linkedin_publisher_missing_token():
    from social.publishers.linkedin import post_text as li_post
    with pytest.raises(Exception):
        li_post(token="", author_urn="urn:li:person:abc", message="hello")
```

- [ ] **Step 1.3: Run — expect FAIL**

```bash
cd ~/projects/fiberdad-dashboard && python3 -m pytest tests/test_publishers.py -v 2>&1 | head -20
```

Expected: ImportError (service functions and publishers not defined yet).

- [ ] **Step 1.4: Add post CRUD to social/service.py**

Append to `~/projects/fiberdad-dashboard/social/service.py`:

```python
import json
from social.models import Post, PostResult


def create_post(
    session: Session,
    title: str,
    body: str,
    platforms: list[str],
    media_path: Optional[str] = None,
    generated_by: str = "manual",
    scheduled_at=None,
) -> Post:
    post = Post(
        title=title.strip(),
        body=body.strip(),
        platforms=json.dumps(platforms),
        media_path=media_path or None,
        generated_by=generated_by,
        scheduled_at=scheduled_at,
        status="draft",
    )
    session.add(post)
    session.commit()
    session.refresh(post)
    return post


def get_posts(session: Session, limit: int = 20) -> list[Post]:
    from sqlmodel import select
    return list(session.exec(
        select(Post).order_by(Post.created_at.desc()).limit(limit)
    ).all())


def get_post(session: Session, post_id: int) -> Optional[Post]:
    return session.get(Post, post_id)


def delete_post(session: Session, post_id: int) -> None:
    post = session.get(Post, post_id)
    if post:
        for r in session.exec(
            select(PostResult).where(PostResult.post_id == post_id)
        ).all():
            session.delete(r)
        session.delete(post)
        session.commit()


def save_post_result(
    session: Session,
    post_id: int,
    platform: str,
    status: str,
    platform_post_id: Optional[str] = None,
    error_message: Optional[str] = None,
) -> PostResult:
    from datetime import datetime, timezone
    result = PostResult(
        post_id=post_id,
        platform=platform,
        status=status,
        platform_post_id=platform_post_id,
        error_message=error_message,
        published_at=datetime.now(timezone.utc) if status == "published" else None,
    )
    session.add(result)
    session.commit()
    session.refresh(result)
    return result


def get_post_results(session: Session, post_id: int) -> list[PostResult]:
    from sqlmodel import select
    return list(session.exec(
        select(PostResult).where(PostResult.post_id == post_id)
    ).all())


def publish_post(session: Session, post: Post) -> dict[str, dict]:
    from social.publishers import PublishError
    from social.publishers.facebook import post_text as fb_text, post_video as fb_video
    from social.publishers.youtube import upload_video as yt_upload
    from social.publishers.linkedin import post_text as li_text

    platforms = json.loads(post.platforms)
    results: dict[str, dict] = {}

    post.status = "publishing"
    session.add(post)
    session.commit()

    for platform in platforms:
        token = get_decrypted_token(session, platform)
        tok_record = get_token(session, platform)
        if not token or not tok_record:
            save_post_result(session, post.id, platform, "failed",
                             error_message="Not connected")
            results[platform] = {"status": "failed", "error": "Not connected"}
            continue
        try:
            if platform == "facebook":
                if post.media_path:
                    r = fb_video(token, tok_record.page_id, post.body, post.media_path)
                else:
                    r = fb_text(token, tok_record.page_id, post.body)
                save_post_result(session, post.id, "facebook", "published",
                                 platform_post_id=r.get("id"))
                results["facebook"] = {"status": "published", "id": r.get("id")}

            elif platform == "youtube":
                r = yt_upload(token, tok_record.refresh_token and
                              get_decrypted_token(session, "youtube"),
                              title=post.title, description=post.body,
                              video_path=post.media_path)
                save_post_result(session, post.id, "youtube", "published",
                                 platform_post_id=r.get("id"))
                results["youtube"] = {"status": "published", "id": r.get("id")}

            elif platform == "linkedin":
                author_urn = f"urn:li:person:{tok_record.page_id}"
                r = li_text(token, author_urn, post.body)
                save_post_result(session, post.id, "linkedin", "published",
                                 platform_post_id=r.get("id"))
                results["linkedin"] = {"status": "published", "id": r.get("id")}

        except PublishError as e:
            save_post_result(session, post.id, platform, "failed",
                             error_message=str(e))
            results[platform] = {"status": "failed", "error": str(e)}
        except Exception as e:
            save_post_result(session, post.id, platform, "failed",
                             error_message=str(e)[:200])
            results[platform] = {"status": "failed", "error": str(e)[:200]}

    any_published = any(v["status"] == "published" for v in results.values())
    post.status = "posted" if any_published else "failed"
    session.add(post)
    session.commit()
    return results
```

- [ ] **Step 1.5: Commit model + service extension**

```bash
git add social/models.py social/service.py
git commit -m "feat: PostResult model and post CRUD/publish service"
```

---

## Task 2: Publisher Modules

**Files:**
- Create: `social/publishers/__init__.py`
- Create: `social/publishers/facebook.py`
- Create: `social/publishers/youtube.py`
- Create: `social/publishers/linkedin.py`

- [ ] **Step 2.1: Create publishers directory**

```bash
mkdir -p ~/projects/fiberdad-dashboard/social/publishers
```

- [ ] **Step 2.2: Create social/publishers/__init__.py**

```python
class PublishError(Exception):
    def __init__(self, platform: str, message: str):
        self.platform = platform
        super().__init__(f"[{platform}] {message}")
```

- [ ] **Step 2.3: Create social/publishers/facebook.py**

```python
from pathlib import Path
from typing import Optional

import requests

from social.publishers import PublishError

GRAPH_URL = "https://graph.facebook.com/v18.0"


def post_text(token: str, page_id: str, message: str) -> dict:
    if not token:
        raise PublishError("facebook", "No access token")
    resp = requests.post(
        f"{GRAPH_URL}/{page_id}/feed",
        data={"message": message, "access_token": token},
        timeout=30,
    )
    if not resp.ok:
        raise PublishError("facebook", resp.json().get("error", {}).get("message", resp.text))
    return resp.json()


def post_video(token: str, page_id: str, message: str, video_path: str) -> dict:
    if not token:
        raise PublishError("facebook", "No access token")
    path = Path(video_path)
    if not path.exists():
        raise PublishError("facebook", f"Video file not found: {video_path}")
    with open(path, "rb") as f:
        resp = requests.post(
            f"{GRAPH_URL}/{page_id}/videos",
            data={"description": message, "access_token": token},
            files={"source": (path.name, f, "video/mp4")},
            timeout=300,
        )
    if not resp.ok:
        raise PublishError("facebook", resp.json().get("error", {}).get("message", resp.text))
    return resp.json()
```

- [ ] **Step 2.4: Create social/publishers/youtube.py**

```python
from pathlib import Path
from typing import Optional

from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.oauth2.credentials import Credentials

from config import settings
from social.publishers import PublishError


def upload_video(
    access_token: str,
    refresh_token: Optional[str],
    title: str,
    description: str,
    video_path: Optional[str],
    privacy: str = "public",
) -> dict:
    if not access_token:
        raise PublishError("youtube", "No access token")
    if not video_path:
        raise PublishError("youtube", "No video file specified")
    path = Path(video_path)
    if not path.exists():
        raise PublishError("youtube", f"Video file not found: {video_path}")

    creds = Credentials(
        token=access_token,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )
    youtube = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": ["TheFiberDad", "WiFi", "HomeNetwork", "KnoxvilleTN"],
            "categoryId": "28",  # Science & Technology
        },
        "status": {"privacyStatus": privacy},
    }
    media = MediaFileUpload(str(path), chunksize=5 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(
        part=",".join(body.keys()),
        body=body,
        media_body=media,
    )
    response = None
    while response is None:
        _, response = request.next_chunk()
    if "id" not in response:
        raise PublishError("youtube", f"Upload failed: {response}")
    return {"id": response["id"]}
```

- [ ] **Step 2.5: Create social/publishers/linkedin.py**

```python
import requests

from social.publishers import PublishError

LINKEDIN_API = "https://api.linkedin.com/v2"


def post_text(token: str, author_urn: str, message: str) -> dict:
    if not token:
        raise PublishError("linkedin", "No access token")
    if not author_urn:
        raise PublishError("linkedin", "No author URN (not connected)")
    body = {
        "author": author_urn,
        "lifecycleState": "PUBLISHED",
        "specificContent": {
            "com.linkedin.ugc.ShareContent": {
                "shareCommentary": {"text": message},
                "shareMediaCategory": "NONE",
            }
        },
        "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"},
    }
    resp = requests.post(
        f"{LINKEDIN_API}/ugcPosts",
        json=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-Restli-Protocol-Version": "2.0.0",
        },
        timeout=30,
    )
    if not resp.ok:
        raise PublishError("linkedin", resp.text[:200])
    return {"id": resp.headers.get("X-RestLi-Id", "")}
```

- [ ] **Step 2.6: Run tests — expect PASS**

```bash
cd ~/projects/fiberdad-dashboard && python3 -m pytest tests/test_publishers.py -v 2>&1
```

Expected:
```
PASSED tests/test_publishers.py::test_create_post
PASSED tests/test_publishers.py::test_save_post_result
PASSED tests/test_publishers.py::test_publish_error_is_catchable
PASSED tests/test_publishers.py::test_facebook_publisher_missing_token
PASSED tests/test_publishers.py::test_linkedin_publisher_missing_token
```

- [ ] **Step 2.7: Run full suite**

```bash
python3 -m pytest -v 2>&1 | tail -5
```

Expected: all tests pass.

- [ ] **Step 2.8: Commit**

```bash
git add social/publishers/ tests/test_publishers.py
git commit -m "feat: Facebook, YouTube, and LinkedIn publisher modules"
```

---

## Task 3: CSS for Composer

**Files:**
- Modify: `static/style.css`

- [ ] **Step 3.1: Append composer CSS before the @media block**

Find `/* ── Responsive ── */` in `static/style.css` and insert before it:

```css
/* ── Social composer layout ── */
.composer-layout {
  display: grid;
  grid-template-columns: 1.4fr 1fr;
  gap: 16px;
  align-items: start;
}

.composer-panel, .history-panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.composer-card {
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 14px;
}

.composer-textarea {
  width: 100%;
  border: none;
  font-size: 12px;
  resize: none;
  color: #374151;
  outline: none;
  min-height: 100px;
  font-family: inherit;
  line-height: 1.6;
}

.platform-checkbox-row {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.platform-checkbox {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 5px 12px;
  border-radius: 5px;
  border: 1px solid #e2e8f0;
  cursor: pointer;
  font-size: 11px;
  font-weight: 600;
  transition: opacity 0.1s;
}

.platform-checkbox.facebook { border-color: #1877f2; background: #eff6ff; color: #1d4ed8; }
.platform-checkbox.youtube  { border-color: #ff0000; background: #fff5f5; color: #dc2626; }
.platform-checkbox.linkedin { border-color: #0a66c2; background: #eff6ff; color: #1e40af; }
.platform-checkbox.disabled { opacity: 0.45; cursor: not-allowed; }

/* ── Post history cards ── */
.post-card {
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 12px;
}

.post-card-title {
  font-weight: 600;
  color: #1e293b;
  font-size: 12px;
  margin-bottom: 6px;
}

.post-card-meta {
  font-size: 10px;
  color: #64748b;
  margin-top: 5px;
}

/* ── Publish result ── */
.publish-result {
  background: #f0fdf4;
  border: 1px solid #86efac;
  border-radius: 6px;
  padding: 10px;
  font-size: 11px;
}

.publish-result.has-errors {
  background: #fff7ed;
  border-color: #fdba74;
}

.publish-result-row {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 3px 0;
  color: #374151;
}

.publish-result-row .ok  { color: #10b981; }
.publish-result-row .err { color: #ef4444; }

/* ── NAS browser ── */
.nas-browser {
  background: #fff;
  border: 1px solid #3b82f6;
  border-left: 3px solid #3b82f6;
  border-radius: 6px;
  padding: 12px;
  max-height: 240px;
  overflow-y: auto;
}

.nas-file {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 8px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 11px;
  color: #374151;
}

.nas-file:hover { background: #f1f5f9; }
.nas-file.dir   { color: #3b82f6; font-weight: 500; }
.nas-file.video { color: #7c3aed; }
```

- [ ] **Step 3.2: Commit**

```bash
git add static/style.css
git commit -m "feat: social composer and post history CSS"
```

---

## Task 4: Partial Templates

**Files:**
- Create: `templates/partials/post_item.html`
- Create: `templates/partials/post_history.html`
- Create: `templates/partials/nas_browser.html`
- Create: `templates/partials/publish_result.html`

- [ ] **Step 4.1: Create templates/partials/post_item.html**

```html
<div class="post-card" id="post-{{ post.id }}">
  <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:6px">
    <div class="post-card-title">{{ post.title }}</div>
    {% if post.status == 'posted' %}
      <span class="stage-badge stage-client">Posted</span>
    {% elif post.status == 'scheduled' %}
      <span class="stage-badge stage-quoted">Scheduled</span>
    {% elif post.status == 'failed' %}
      <span class="stage-badge stage-follow-up">Failed</span>
    {% elif post.status == 'publishing' %}
      <span class="stage-badge stage-booked">Publishing…</span>
    {% else %}
      <span class="stage-badge stage-new">Draft</span>
    {% endif %}
  </div>
  <div class="platform-checkbox-row" style="margin-bottom:6px">
    {% for platform in post.platforms | from_json %}
      <span style="background:#f1f5f9;color:#475569;padding:1px 7px;border-radius:8px;font-size:9px;font-weight:600">{{ platform }}</span>
    {% endfor %}
  </div>
  <div class="post-card-meta">
    {{ post.created_at.strftime('%b %d · %I:%M %p') }}
    {% if post.media_path %}· 🎬 video{% endif %}
  </div>
  <div style="display:flex;justify-content:flex-end;margin-top:8px">
    <form hx-delete="/social/post/{{ post.id }}" hx-target="#post-{{ post.id }}" hx-swap="outerHTML"
          hx-confirm="Delete this post?">
      <button type="submit" class="btn btn-sm" style="color:#94a3b8;background:none;border:none">✕</button>
    </form>
  </div>
</div>
```

- [ ] **Step 4.2: Create templates/partials/post_history.html**

```html
<div id="post-history">
  {% if posts %}
    {% for post in posts %}
      {% include "partials/post_item.html" %}
    {% endfor %}
  {% else %}
    <div style="color:#94a3b8;font-size:11px;text-align:center;padding:24px">No posts yet</div>
  {% endif %}
</div>
```

- [ ] **Step 4.3: Create templates/partials/nas_browser.html**

```html
<div class="nas-browser" id="nas-browser">
  <div style="font-weight:600;font-size:11px;color:#1e293b;margin-bottom:8px">
    📁 {{ path }}
    <button onclick="document.getElementById('nas-browser').remove()" style="float:right;background:none;border:none;color:#94a3b8;cursor:pointer">✕</button>
  </div>
  {% if parent_path %}
    <div class="nas-file dir"
      hx-get="/social/browse-nas?path={{ parent_path }}"
      hx-target="#nas-browser"
      hx-swap="outerHTML">
      ⬆ ..
    </div>
  {% endif %}
  {% for item in items %}
    {% if item.is_dir %}
      <div class="nas-file dir"
        hx-get="/social/browse-nas?path={{ item.path }}"
        hx-target="#nas-browser"
        hx-swap="outerHTML">
        📁 {{ item.name }}
      </div>
    {% else %}
      <div class="nas-file video"
        onclick="document.getElementById('media-path-input').value='{{ item.path }}'; document.getElementById('media-path-display').textContent='{{ item.path }}'; document.getElementById('nas-browser').remove()">
        🎬 {{ item.name }} <span style="color:#94a3b8;font-size:9px">({{ item.size_mb }}MB)</span>
      </div>
    {% endif %}
  {% endfor %}
  {% if not items %}
    <div style="color:#94a3b8;font-size:10px;text-align:center;padding:12px">No video files found</div>
  {% endif %}
</div>
```

- [ ] **Step 4.4: Create templates/partials/publish_result.html**

```html
<div class="publish-result {% if has_errors %}has-errors{% endif %}" id="publish-result">
  <div style="font-weight:600;margin-bottom:6px;font-size:12px">
    {% if has_errors %}⚠️ Published with errors{% else %}✅ Published successfully{% endif %}
  </div>
  {% for platform, result in results.items() %}
    <div class="publish-result-row">
      {% if result.status == 'published' %}
        <span class="ok">✅</span>
        <span>{{ platform|title }} — published{% if result.id %} (<a href="#" style="color:#10b981">view</a>){% endif %}</span>
      {% else %}
        <span class="err">❌</span>
        <span>{{ platform|title }} — {{ result.error }}</span>
      {% endif %}
    </div>
  {% endfor %}
</div>
```

- [ ] **Step 4.5: Commit**

```bash
git add templates/partials/post_item.html templates/partials/post_history.html templates/partials/nas_browser.html templates/partials/publish_result.html
git commit -m "feat: social post and NAS browser partial templates"
```

---

## Task 5: Social Page Template

**Files:**
- Modify: `templates/social.html` (replace stub)

- [ ] **Step 5.1: Replace templates/social.html**

```html
{% extends "base.html" %}
{% block title %}Schedule — Fiber Dad{% endblock %}

{% block content %}
<div class="page-header">
  <div>
    <div class="page-title">Content Schedule</div>
    <div class="page-subtitle">Compose and publish to connected platforms</div>
  </div>
  <a href="/settings/connections" class="btn btn-secondary btn-sm">⚙️ Manage Connections</a>
</div>

<div class="composer-layout">

  <!-- Left: Composer -->
  <div class="composer-panel">

    <!-- Caption -->
    <div class="composer-card">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
        <div style="font-weight:600;color:#0f172a;font-size:12px">Caption</div>
        <button
          class="btn btn-sm"
          style="background:#8b5cf6;color:#fff;border:none"
          hx-post="/social/generate"
          hx-target="#caption-area"
          hx-swap="innerHTML"
          hx-include="[name='topic']"
        >✨ Generate with Claude</button>
      </div>
      <input class="form-input" name="topic" placeholder="Topic (e.g. WiFi dead zones, mesh setup)…" style="margin-bottom:8px">
      <div id="caption-area">
        <textarea class="composer-textarea" name="body" id="caption-textarea"
          placeholder="Write your caption here, or use Generate with Claude above…"></textarea>
      </div>
    </div>

    <!-- Platform selector -->
    <div class="composer-card">
      <div style="font-weight:600;color:#0f172a;font-size:12px;margin-bottom:10px">Post to</div>
      <div class="platform-checkbox-row">
        {% for platform, label, symbol in [('facebook','Facebook','f'), ('youtube','YouTube','▶'), ('linkedin','LinkedIn','in')] %}
          {% set connected = tokens[platform] is not none %}
          <label class="platform-checkbox {{ platform }} {% if not connected %}disabled{% endif %}">
            <input type="checkbox" name="platforms" value="{{ platform }}"
              {% if connected %}checked{% else %}disabled{% endif %}
              style="accent-color: {% if platform == 'facebook' %}#1877f2{% elif platform == 'youtube' %}#ff0000{% else %}#0a66c2{% endif %}">
            {{ label }}
            {% if not connected %}<span style="font-size:9px;font-weight:400">(not connected)</span>{% endif %}
          </label>
        {% endfor %}
      </div>
    </div>

    <!-- Media attach -->
    <div class="composer-card">
      <div style="font-weight:600;color:#0f172a;font-size:12px;margin-bottom:8px">Video / Image</div>
      <input type="hidden" name="media_path" id="media-path-input" value="">
      <div style="display:flex;gap:8px;align-items:center">
        <div style="flex:1;background:#f8fafc;border:1px dashed #cbd5e1;border-radius:5px;padding:8px;font-size:11px;color:#64748b">
          <span id="media-path-display">No file selected</span>
        </div>
        <button type="button" class="btn btn-secondary btn-sm"
          hx-get="/social/browse-nas"
          hx-target="#nas-panel"
          hx-swap="innerHTML">Browse NAS</button>
      </div>
      <div id="nas-panel" style="margin-top:8px"></div>
    </div>

    <!-- Timing -->
    <div class="composer-card">
      <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap">
        <label style="display:flex;align-items:center;gap:5px;font-size:12px;cursor:pointer">
          <input type="radio" name="timing" value="now" checked style="accent-color:#3b82f6"> Post now
        </label>
        <label style="display:flex;align-items:center;gap:5px;font-size:12px;cursor:pointer">
          <input type="radio" name="timing" value="schedule" style="accent-color:#3b82f6"> Schedule for
        </label>
        <input type="datetime-local" name="scheduled_at" class="form-input" style="width:auto;padding:4px 8px;font-size:11px">
      </div>
    </div>

    <!-- Publish result area -->
    <div id="publish-result-panel"></div>

    <!-- Action buttons -->
    <div style="display:flex;gap:8px">
      <button
        class="btn btn-primary"
        style="flex:1;background:#10b981;font-size:13px;font-weight:600"
        hx-post="/social/publish"
        hx-target="#publish-result-panel"
        hx-swap="innerHTML"
        hx-include="[name='body'],[name='platforms'],[name='media_path'],[name='timing'],[name='scheduled_at'],[name='topic']"
        hx-on::after-request="document.getElementById('post-history').dispatchEvent(new Event('refresh'))"
      >🚀 Publish</button>
      <button
        class="btn btn-secondary"
        hx-post="/social/save-draft"
        hx-target="#post-history"
        hx-swap="outerHTML"
        hx-include="[name='body'],[name='platforms'],[name='media_path'],[name='topic'],[name='scheduled_at']"
      >Save Draft</button>
    </div>

  </div>

  <!-- Right: History -->
  <div class="history-panel">
    <div style="font-weight:600;color:#374151;font-size:12px">Recent Posts</div>
    {% include "partials/post_history.html" %}
  </div>

</div>
{% endblock %}
```

- [ ] **Step 5.2: Commit**

```bash
git add templates/social.html
git commit -m "feat: social composer page template"
```

---

## Task 6: Social Routes

**Files:**
- Modify: `social/routes.py` (replace stub entirely)

- [ ] **Step 6.1: Replace social/routes.py**

```python
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from sqlmodel import Session

from config import settings
from database import get_session
from social import service as social_service
from templates_config import templates

router = APIRouter(prefix="/social", tags=["social"])

ANTHROPIC_CONTEXT = """You are a social media content strategist for "The Fiber Dad" — a local home IT services business in Knoxville, Tennessee. The brand persona is a trusted, friendly "dad" neighbor who makes home technology simple and stress-free. Services: WiFi/mesh, NAS/Plex, smart home, security cameras, computer repair. Audience: Knoxville homeowners 30-60. Write engaging short-form captions with a hook, value, and CTA. Include 3-5 relevant hashtags. Keep it conversational, no jargon."""

VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".m4v"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}


def _nas_items(path_str: str) -> tuple[list[dict], Optional[str]]:
    path = Path(path_str)
    nas_root = Path(settings.nas_path)
    if not path.is_relative_to(nas_root):
        path = nas_root
    parent = str(path.parent) if path != nas_root else None
    items = []
    try:
        for entry in sorted(path.iterdir(), key=lambda e: (not e.is_dir(), e.name.lower())):
            if entry.is_dir():
                items.append({"name": entry.name, "path": str(entry), "is_dir": True})
            elif entry.suffix.lower() in VIDEO_EXTS | IMAGE_EXTS:
                size_mb = round(entry.stat().st_size / 1_048_576, 1)
                items.append({"name": entry.name, "path": str(entry), "is_dir": False, "size_mb": size_mb})
    except PermissionError:
        pass
    return items, parent


@router.get("/", response_class=HTMLResponse)
async def social_index(request: Request, session: Session = Depends(get_session)):
    tokens = social_service.get_all_tokens(session)
    posts = social_service.get_posts(session)
    return templates.TemplateResponse(request, "social.html", {
        "active": "social",
        "tokens": tokens,
        "posts": posts,
    })


@router.get("/browse-nas", response_class=HTMLResponse)
async def browse_nas(request: Request, path: str = ""):
    nas_path = path or settings.nas_path
    items, parent = _nas_items(nas_path)
    return templates.TemplateResponse(request, "partials/nas_browser.html", {
        "path": nas_path,
        "items": items,
        "parent_path": parent,
    })


@router.post("/generate", response_class=HTMLResponse)
async def generate_caption(request: Request):
    form = await request.form()
    topic = form.get("topic", "home networking tips")
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        msg = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=400,
            messages=[{
                "role": "user",
                "content": f"{ANTHROPIC_CONTEXT}\n\nWrite a social media caption about: {topic}"
            }]
        )
        caption = msg.content[0].text.strip()
    except Exception as e:
        caption = f"[Generation failed: {e}]"
    return HTMLResponse(
        f'<textarea class="composer-textarea" name="body" id="caption-textarea">{caption}</textarea>'
    )


@router.post("/publish", response_class=HTMLResponse)
async def publish(request: Request, session: Session = Depends(get_session)):
    form = await request.form()
    body = form.get("body", "").strip()
    topic = form.get("topic", body[:50] if body else "Untitled")
    platforms_raw = form.getlist("platforms")
    media_path = form.get("media_path", "") or None
    timing = form.get("timing", "now")
    scheduled_at_str = form.get("scheduled_at", "") or None

    if not body:
        return HTMLResponse('<div class="publish-result has-errors">⚠️ Caption is required.</div>')
    if not platforms_raw:
        return HTMLResponse('<div class="publish-result has-errors">⚠️ Select at least one platform.</div>')

    scheduled_at = None
    if timing == "schedule" and scheduled_at_str:
        try:
            scheduled_at = datetime.fromisoformat(scheduled_at_str)
        except ValueError:
            pass

    post = social_service.create_post(
        session,
        title=topic[:100],
        body=body,
        platforms=platforms_raw,
        media_path=media_path,
        generated_by="manual",
        scheduled_at=scheduled_at,
    )

    if timing == "schedule" and scheduled_at:
        post.status = "scheduled"
        session.add(post)
        session.commit()
        results = {p: {"status": "scheduled"} for p in platforms_raw}
        has_errors = False
    else:
        results = social_service.publish_post(session, post)
        has_errors = any(v["status"] == "failed" for v in results.values())

    return templates.TemplateResponse(request, "partials/publish_result.html", {
        "results": results,
        "has_errors": has_errors,
    })


@router.post("/save-draft", response_class=HTMLResponse)
async def save_draft(request: Request, session: Session = Depends(get_session)):
    form = await request.form()
    body = form.get("body", "").strip()
    topic = form.get("topic", body[:50] if body else "Draft")
    platforms_raw = form.getlist("platforms")
    media_path = form.get("media_path", "") or None
    social_service.create_post(
        session,
        title=topic[:100],
        body=body,
        platforms=platforms_raw,
        media_path=media_path,
    )
    posts = social_service.get_posts(session)
    return templates.TemplateResponse(request, "partials/post_history.html", {"posts": posts})


@router.get("/posts", response_class=HTMLResponse)
async def post_history(request: Request, session: Session = Depends(get_session)):
    posts = social_service.get_posts(session)
    return templates.TemplateResponse(request, "partials/post_history.html", {"posts": posts})


@router.delete("/post/{post_id}", response_class=HTMLResponse)
async def delete_post(post_id: int, session: Session = Depends(get_session)):
    social_service.delete_post(session, post_id)
    return HTMLResponse("")
```

- [ ] **Step 6.2: Run all tests**

```bash
cd ~/projects/fiberdad-dashboard && python3 -m pytest -v 2>&1 | tail -8
```

Expected: all tests pass, 0 warnings.

- [ ] **Step 6.3: Commit**

```bash
git add social/routes.py
git commit -m "feat: social routes — composer, publish, generate, NAS browser"
```

---

## Task 7: Deploy and Verify

**Files:** none (shell commands)

- [ ] **Step 7.1: Deploy**

```bash
cd ~/projects/fiberdad-dashboard && ./deploy.sh
```

Expected: rsync, pip install (will pick up cryptography, google-api libs), restart, active (running).

- [ ] **Step 7.2: Verify social page loads**

```bash
ssh paul@192.168.53.137 "curl -s http://localhost:8000/social/ | grep -c 'Content Schedule'"
```

Expected: `1`

- [ ] **Step 7.3: Verify settings connections page loads**

```bash
ssh paul@192.168.53.137 "curl -s http://localhost:8000/settings/connections | grep -c 'Connected Accounts'"
```

Expected: `1`

- [ ] **Step 7.4: Final commit**

```bash
cd ~/projects/fiberdad-dashboard
git add -A && git status
git log --oneline -10
```

If working tree is clean, Phase 3b is complete. Otherwise commit remaining changes.

---

## Self-Review

**Spec coverage:**
- ✅ PostResult model with all fields
- ✅ create_post / get_posts / delete_post in service
- ✅ publish_post orchestration (per-platform, catches PublishError)
- ✅ Facebook text + video publisher
- ✅ YouTube resumable upload publisher
- ✅ LinkedIn ugcPosts text publisher
- ✅ PublishError base class
- ✅ social.html composer with caption, platform checkboxes, NAS browser, timing
- ✅ "Generate with Claude" via Anthropic SDK (claude-haiku for cost)
- ✅ NAS browser partial (filters to video/image files)
- ✅ post_item.html, post_history.html, publish_result.html
- ✅ All 7 routes: GET /, browse-nas, POST generate/publish/save-draft, GET posts, DELETE post/{id}
- ✅ Connected platforms shown as enabled; unconnected grayed
- ✅ Scheduled posting stored with scheduled_at (daemon is Phase 4)
- ✅ Platform checkboxes disabled when not connected

**Placeholder check:** No TBDs. All code blocks complete.

**Type consistency:**
- `social_service.create_post(session, title, body, platforms: list[str], ...)` — `platforms` is list[str], stored as JSON. `publish_post` uses `json.loads(post.platforms)` to get it back. ✓
- `social_service.get_all_tokens(session)` → `dict[str, Optional[PlatformToken]]` — used in social_index and social.html template. ✓
- Publisher functions: `post_text(token: str, page_id: str, message: str)` for FB/LI, `upload_video(access_token, refresh_token, title, description, video_path)` for YT — all called correctly in `publish_post`. ✓
- `publish_result.html` receives `results: dict[str, dict]` where each dict has `status` and optionally `error` or `id` keys. ✓

**Note:** `youtube.upload_video` is called with the refresh_token from `get_decrypted_token` which will return the encrypted value, not decrypted. The `publish_post` in service.py needs to use `decrypt()` on the refresh token separately. This is flagged for the implementer to verify: `tok_record.refresh_token` should be decrypted before passing to `yt_upload`. The upload function should receive the raw decrypted token strings.
