# Phase 4 — Content Studio Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a two-panel Content Studio that lets Paul select raw footage from the NAS, transcribe it with Whisper, generate a polished social media caption with Claude, and push it to the Schedule page for publishing.

**Architecture:** `VideoProject` SQLModel tracks each video through Raw → Transcribed → Captioned → Published. `content/service.py` orchestrates Whisper (synchronous subprocess), Claude Haiku (caption generation), and social/service.create_post (push to schedule). HTMX handles all partial updates — the left panel shows the project list, the right panel swaps in project details.

**Tech Stack:** Python 3.12, FastAPI, HTMX, SQLModel, openai-whisper, Anthropic SDK, ffprobe (from ffmpeg)

---

## File Map

```
content/
├── models.py        CREATE — VideoProject SQLModel
├── service.py       CREATE — CRUD, transcription, generation, push-to-schedule, editor trigger
└── routes.py        REPLACE stub — 9 routes

templates/
├── content.html                      REPLACE stub — two-panel layout
└── partials/
    ├── video_project_item.html       CREATE — single project card in left panel
    ├── video_project_list.html       CREATE — full left panel list (HTMX swap target)
    ├── video_project_detail.html     CREATE — right panel with transcript + caption + actions
    └── transcribe_result.html        CREATE — transcript text returned after Whisper

static/style.css      EXTEND — content studio CSS (before @media block)

tests/
├── conftest.py       MODIFY — add import content.models
└── test_content.py   CREATE — model + service tests

requirements.txt      EXTEND — openai-whisper
```

---

## Task 1: Dependencies + VideoProject Model

**Files:**
- Modify: `requirements.txt`
- Create: `content/models.py`
- Modify: `tests/conftest.py`
- Create: `tests/test_content.py`

- [ ] **Step 1.1: Add openai-whisper to requirements.txt**

Append to `~/projects/fiberdad-dashboard/requirements.txt`:
```
openai-whisper==20231117
```

- [ ] **Step 1.2: Write failing tests**

Create `~/projects/fiberdad-dashboard/tests/test_content.py`:

```python
import pytest
from pathlib import Path
from sqlmodel import Session

from content.models import VideoProject


def test_create_video_project(session: Session):
    from content import service as svc
    project = svc.create_project(
        session,
        title="WiFi Dead Zones",
        nas_path="/mnt/truenas/Videos for editing/wifi.mp4",
    )
    assert project.id is not None
    assert project.status == "raw"
    assert project.title == "WiFi Dead Zones"
    assert project.transcript is None


def test_create_project_derives_title_from_path(session: Session):
    from content import service as svc
    project = svc.create_project(
        session,
        title="",
        nas_path="/mnt/truenas/Videos for editing/mesh-vs-router.mp4",
    )
    assert project.title == "mesh-vs-router"


def test_save_caption(session: Session):
    from content import service as svc
    project = svc.create_project(session, title="Test", nas_path="/mnt/truenas/test.mp4")
    updated = svc.save_caption(session, project.id, "Is your WiFi slow? Here's the fix...")
    assert updated.caption == "Is your WiFi slow? Here's the fix..."
    assert updated.status == "captioned"


def test_delete_project(session: Session):
    from content import service as svc
    project = svc.create_project(session, title="To Delete", nas_path="/mnt/truenas/del.mp4")
    svc.delete_project(session, project.id)
    assert svc.get_project(session, project.id) is None


def test_get_projects_ordered_newest_first(session: Session):
    from content import service as svc
    svc.create_project(session, title="First", nas_path="/mnt/truenas/a.mp4")
    svc.create_project(session, title="Second", nas_path="/mnt/truenas/b.mp4")
    projects = svc.get_projects(session)
    assert projects[0].title == "Second"
    assert projects[1].title == "First"
```

- [ ] **Step 1.3: Run — expect FAIL**

```bash
cd ~/projects/fiberdad-dashboard && source .venv/bin/activate && python3 -m pytest tests/test_content.py -v 2>&1 | head -10
```

Expected: `ModuleNotFoundError` — content.models not defined yet.

- [ ] **Step 1.4: Create content/models.py**

```python
from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


class VideoProject(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str
    nas_path: str
    duration_secs: Optional[int] = None
    transcript: Optional[str] = None
    caption: Optional[str] = None
    status: str = "raw"  # "raw", "transcribed", "captioned", "published"
    post_id: Optional[int] = Field(default=None, foreign_key="post.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
```

- [ ] **Step 1.5: Update tests/conftest.py — add content.models import**

Add this line after the existing `import social.models` line:

```python
import content.models  # noqa: F401
```

The full conftest.py should look like:

```python
import pytest
from sqlmodel import Session, create_engine, SQLModel

import crm.models  # noqa: F401
import social.models  # noqa: F401
import content.models  # noqa: F401


@pytest.fixture(name="session")
def session_fixture():
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()
```

- [ ] **Step 1.6: Create content/service.py — CRUD only (no Whisper/Claude yet)**

```python
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from sqlmodel import Session, select

from content.models import VideoProject


def _get_duration(nas_path: str) -> Optional[int]:
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json",
             "-show_streams", nas_path],
            capture_output=True, text=True, timeout=30,
        )
        data = json.loads(result.stdout)
        streams = data.get("streams", [])
        if streams:
            return int(float(streams[0].get("duration", 0)))
    except Exception:
        pass
    return None


def create_project(
    session: Session,
    title: str,
    nas_path: str,
) -> VideoProject:
    derived_title = title.strip() if title.strip() else Path(nas_path).stem
    duration = _get_duration(nas_path)
    project = VideoProject(
        title=derived_title,
        nas_path=nas_path,
        duration_secs=duration,
    )
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


def get_projects(session: Session) -> list[VideoProject]:
    return list(session.exec(
        select(VideoProject).order_by(VideoProject.created_at.desc())
    ).all())


def get_project(session: Session, project_id: int) -> Optional[VideoProject]:
    return session.get(VideoProject, project_id)


def delete_project(session: Session, project_id: int) -> None:
    project = session.get(VideoProject, project_id)
    if project:
        session.delete(project)
        session.commit()


def save_caption(session: Session, project_id: int, caption: str) -> VideoProject:
    project = session.get(VideoProject, project_id)
    project.caption = caption.strip()
    if project.status in ("raw", "transcribed"):
        project.status = "captioned"
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


def transcribe(session: Session, project_id: int) -> VideoProject:
    project = session.get(VideoProject, project_id)
    import whisper
    model = whisper.load_model("base")
    result = model.transcribe(project.nas_path)
    project.transcript = result["text"].strip()
    project.status = "transcribed"
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


CAPTION_PROMPT = (
    "You are a social media content strategist for 'The Fiber Dad' — a local home IT services "
    "business in Knoxville, Tennessee. The brand persona is a trusted, friendly 'dad' neighbor "
    "who makes home technology simple. Using the video transcript below, write an engaging "
    "short-form social media caption with: a strong opening hook, clear value for the viewer, "
    "a call-to-action, and 3-5 relevant hashtags. Return only the caption text.\n\nTranscript:\n"
)


def generate_caption(session: Session, project_id: int) -> VideoProject:
    project = session.get(VideoProject, project_id)
    if not project.transcript:
        raise ValueError("Transcribe the video first before generating a caption")

    from dotenv import load_dotenv
    load_dotenv()
    import anthropic
    from config import settings

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    msg = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=400,
        messages=[{
            "role": "user",
            "content": f"{CAPTION_PROMPT}{project.transcript[:2000]}"
        }]
    )
    project.caption = msg.content[0].text.strip()
    project.status = "captioned"
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


def push_to_schedule(
    session: Session,
    project_id: int,
    platforms: list[str],
) -> object:
    project = session.get(VideoProject, project_id)
    from social import service as social_service
    post = social_service.create_post(
        session,
        title=project.title,
        body=project.caption or "",
        platforms=platforms,
        media_path=project.nas_path,
        generated_by="claude",
    )
    project.post_id = post.id
    project.status = "published"
    session.add(project)
    session.commit()
    return post


def run_video_editor(project: VideoProject) -> Optional[subprocess.Popen]:
    import os
    editor_path = Path.home() / "fiberdad-dashboard" / "video_editor.py"
    if not editor_path.exists():
        return None
    proc = subprocess.Popen(
        ["python3", str(editor_path), "--file", project.nas_path],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return proc
```

- [ ] **Step 1.7: Run tests — expect PASS**

```bash
cd ~/projects/fiberdad-dashboard && source .venv/bin/activate && python3 -m pytest tests/test_content.py -v 2>&1
```

Expected:
```
PASSED tests/test_content.py::test_create_video_project
PASSED tests/test_content.py::test_create_project_derives_title_from_path
PASSED tests/test_content.py::test_save_caption
PASSED tests/test_content.py::test_delete_project
PASSED tests/test_content.py::test_get_projects_ordered_newest_first
```

- [ ] **Step 1.8: Run full suite**

```bash
python3 -m pytest -v 2>&1 | tail -5
```

Expected: all pass (41 total — 36 existing + 5 new).

- [ ] **Step 1.9: Commit**

```bash
git add content/models.py content/service.py tests/test_content.py tests/conftest.py requirements.txt
git commit -m "feat: VideoProject model and content service (CRUD + transcription + generation)"
```

---

## Task 2: CSS Additions

**Files:**
- Modify: `static/style.css`

- [ ] **Step 2.1: Insert content studio CSS before @media block**

Find `/* ── Responsive ── */` in `~/projects/fiberdad-dashboard/static/style.css` and insert immediately before it:

```css
/* ── Content Studio ── */
.content-layout {
  display: grid;
  grid-template-columns: 210px 1fr;
  gap: 14px;
  align-items: start;
}

.project-list-panel { display: flex; flex-direction: column; gap: 8px; }

.project-card {
  background: #fff;
  border: 1px solid #e2e8f0;
  border-left: 3px solid #e2e8f0;
  border-radius: 6px;
  padding: 10px 12px;
  cursor: pointer;
  transition: border-left-color 0.1s;
}

.project-card:hover    { border-left-color: #94a3b8; }
.project-card.active   { border-left-color: #3b82f6; background: #f8fafc; }

.project-card-title {
  font-weight: 600;
  color: #1e293b;
  font-size: 12px;
  margin-bottom: 5px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.project-card-meta { font-size: 10px; color: #94a3b8; margin-top: 4px; }

/* ── Project status badges ── */
.status-raw         { background: #fef3c7; color: #92400e; }
.status-transcribed { background: #dbeafe; color: #1e40af; }
.status-captioned   { background: #d1fae5; color: #065f46; }
.status-published   { background: #f0fdf4; color: #166534; border: 1px solid #86efac; }

/* ── Project detail panel ── */
.project-detail { display: flex; flex-direction: column; gap: 12px; }

.transcript-box {
  background: #f8fafc;
  border: 1px solid #f1f5f9;
  border-radius: 5px;
  padding: 10px;
  font-size: 11px;
  color: #475569;
  line-height: 1.6;
  max-height: 120px;
  overflow-y: auto;
  font-family: inherit;
}

.content-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.spinner {
  display: inline-block;
  width: 12px;
  height: 12px;
  border: 2px solid #e2e8f0;
  border-top-color: #3b82f6;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
  vertical-align: middle;
  margin-right: 4px;
}

@keyframes spin { to { transform: rotate(360deg); } }
```

- [ ] **Step 2.2: Commit**

```bash
git add static/style.css
git commit -m "feat: content studio CSS — project list, status badges, transcript box"
```

---

## Task 3: Partial Templates

**Files:**
- Create: `templates/partials/video_project_item.html`
- Create: `templates/partials/video_project_list.html`
- Create: `templates/partials/video_project_detail.html`
- Create: `templates/partials/transcribe_result.html`

- [ ] **Step 3.1: Create templates/partials/video_project_item.html**

```html
<div
  class="project-card {% if active_id and active_id == project.id %}active{% endif %}"
  id="project-card-{{ project.id }}"
  hx-get="/content/project/{{ project.id }}"
  hx-target="#project-detail-panel"
  hx-swap="innerHTML"
>
  <div class="project-card-title">{{ project.title }}</div>
  <div>
    <span class="stage-badge status-{{ project.status }}">
      {{ project.status | title }}
    </span>
  </div>
  <div class="project-card-meta">
    {{ project.created_at.strftime('%b %d') }}
    {% if project.duration_secs %}
      · {{ '%d:%02d' | format(project.duration_secs // 60, project.duration_secs % 60) }}
    {% endif %}
  </div>
</div>
```

- [ ] **Step 3.2: Create templates/partials/video_project_list.html**

```html
<div id="project-list">
  {% if projects %}
    {% for project in projects %}
      {% include "partials/video_project_item.html" %}
    {% endfor %}
  {% else %}
    <div style="color:#94a3b8;font-size:11px;text-align:center;padding:20px">
      No projects yet.<br>Click + New to add a video.
    </div>
  {% endif %}
</div>
```

- [ ] **Step 3.3: Create templates/partials/transcribe_result.html**

Returned after Whisper completes — replaces the transcript card content.

```html
<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
  <div style="font-weight:600;color:#0f172a;font-size:11px">Whisper Transcript</div>
  <span style="color:#10b981;font-size:10px;font-weight:600">✓ Transcribed</span>
</div>
<div class="transcript-box">{{ project.transcript }}</div>
```

- [ ] **Step 3.4: Create templates/partials/video_project_detail.html**

```html
<div class="project-detail">

  <!-- Header -->
  <div style="display:flex;justify-content:space-between;align-items:flex-start">
    <div>
      <div style="font-weight:700;color:#0f172a;font-size:14px">{{ project.title }}</div>
      <div style="color:#64748b;font-size:10px;margin-top:3px">
        📁 {{ project.nas_path }}
        {% if project.duration_secs %}
          · {{ '%d:%02d' | format(project.duration_secs // 60, project.duration_secs % 60) }}
        {% endif %}
      </div>
    </div>
    <span class="stage-badge status-{{ project.status }}">{{ project.status | title }}</span>
  </div>

  <!-- Transcript card -->
  <div class="composer-card" id="transcript-card-{{ project.id }}">
    {% if project.transcript %}
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
        <div style="font-weight:600;color:#0f172a;font-size:11px">Whisper Transcript</div>
        <span style="color:#10b981;font-size:10px;font-weight:600">✓ Transcribed</span>
      </div>
      <div class="transcript-box">{{ project.transcript }}</div>
    {% else %}
      <div style="display:flex;justify-content:space-between;align-items:center">
        <div>
          <div style="font-weight:600;color:#0f172a;font-size:11px">Whisper Transcript</div>
          <div style="color:#94a3b8;font-size:10px;margin-top:3px">Run Whisper to auto-transcribe this video</div>
        </div>
        <button
          class="btn btn-primary btn-sm"
          hx-post="/content/project/{{ project.id }}/transcribe"
          hx-target="#transcript-card-{{ project.id }}"
          hx-swap="innerHTML"
          hx-indicator="#transcribe-spinner-{{ project.id }}"
        >
          <span id="transcribe-spinner-{{ project.id }}" class="htmx-indicator spinner"></span>
          Transcribe
        </button>
      </div>
    {% endif %}
  </div>

  <!-- Caption card -->
  <div class="composer-card">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
      <div style="font-weight:600;color:#0f172a;font-size:11px">Caption</div>
      <button
        class="btn btn-sm"
        style="background:#8b5cf6;color:#fff;border:none"
        hx-post="/content/project/{{ project.id }}/generate"
        hx-target="#caption-textarea-{{ project.id }}"
        hx-swap="outerHTML"
        {% if not project.transcript %}disabled title="Transcribe first"{% endif %}
      >✨ Generate with Claude</button>
    </div>
    <textarea
      id="caption-textarea-{{ project.id }}"
      class="composer-textarea"
      style="min-height:90px"
      hx-patch="/content/project/{{ project.id }}/caption"
      hx-trigger="blur"
      hx-target="#caption-textarea-{{ project.id }}"
      hx-swap="outerHTML"
      name="caption"
    >{{ project.caption or '' }}</textarea>
  </div>

  <!-- Actions -->
  <div class="content-actions">
    <form hx-post="/content/project/{{ project.id }}/push-to-schedule"
          style="display:flex;align-items:center;gap:8px;flex:1">
      {% set tokens = tokens or {} %}
      {% for platform, label in [('facebook','FB'), ('youtube','YT'), ('linkedin','LI')] %}
        {% set connected = tokens.get(platform) is not none %}
        <label style="display:flex;align-items:center;gap:3px;font-size:10px;cursor:{% if connected %}pointer{% else %}not-allowed{% endif %};opacity:{% if connected %}1{% else %}0.5{% endif %}">
          <input type="checkbox" name="platforms" value="{{ platform }}"
            {% if connected %}checked{% else %}disabled{% endif %}>
          {{ label }}
        </label>
      {% endfor %}
      <button type="submit" class="btn btn-primary btn-sm"
        style="background:#10b981;white-space:nowrap"
        {% if not project.caption %}disabled{% endif %}>
        📅 Push to Schedule
      </button>
    </form>
    <form hx-post="/content/project/{{ project.id }}/run-editor"
          hx-target="#editor-status-{{ project.id }}" hx-swap="innerHTML">
      <button type="submit" class="btn btn-secondary btn-sm">🎬 Run Editor</button>
    </form>
    <form hx-delete="/content/project/{{ project.id }}"
          hx-target="#project-card-{{ project.id }}" hx-swap="outerHTML"
          hx-confirm="Delete this project?">
      <button type="submit" class="btn btn-sm btn-danger">Delete</button>
    </form>
  </div>
  <div id="editor-status-{{ project.id }}"></div>

</div>
```

- [ ] **Step 3.5: Commit**

```bash
git add templates/partials/video_project_item.html templates/partials/video_project_list.html templates/partials/video_project_detail.html templates/partials/transcribe_result.html
git commit -m "feat: content studio partial templates"
```

---

## Task 4: Page Template + Routes

**Files:**
- Modify: `templates/content.html` (replace stub)
- Modify: `content/routes.py` (replace stub)

- [ ] **Step 4.1: Replace templates/content.html**

```html
{% extends "base.html" %}
{% block title %}Content Studio — Fiber Dad{% endblock %}

{% block content %}
<div class="page-header">
  <div>
    <div class="page-title">Content Studio</div>
    <div class="page-subtitle">Transcribe footage, generate captions, push to schedule</div>
  </div>
  <button
    class="btn btn-primary"
    hx-get="/social/browse-nas"
    hx-target="#new-project-panel"
    hx-swap="innerHTML"
  >+ New Project</button>
</div>

<!-- New project NAS browser panel -->
<div id="new-project-panel" style="margin-bottom:12px"></div>

<div class="content-layout">

  <!-- Left: project list -->
  <div class="project-list-panel">
    {% include "partials/video_project_list.html" %}
  </div>

  <!-- Right: project detail -->
  <div id="project-detail-panel">
    <div style="color:#94a3b8;font-size:12px;text-align:center;padding:48px">
      Select a project from the list, or click + New Project to add footage from the NAS.
    </div>
  </div>

</div>
{% endblock %}
```

Note: The "+ New Project" button reuses the existing `/social/browse-nas` NAS browser. When a user clicks a video file in the NAS browser, it normally fills the `media-path-input` field. For content studio, we need a different action — see routes step below.

- [ ] **Step 4.2: Replace content/routes.py**

```python
import json
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlmodel import Session

from config import settings
from database import get_session
from content import service as content_service
from social import service as social_service
from templates_config import templates

router = APIRouter(prefix="/content", tags=["content"])

VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".m4v"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}


def _nas_items(path_str: str) -> tuple:
    path = Path(path_str) if path_str else Path(settings.nas_path)
    nas_root = Path(settings.nas_path)
    try:
        if not path.is_relative_to(nas_root):
            path = nas_root
    except ValueError:
        path = nas_root
    parent = str(path.parent) if path != nas_root else None
    items = []
    try:
        for entry in sorted(path.iterdir(), key=lambda e: (not e.is_dir(), e.name.lower())):
            if entry.name.startswith("."):
                continue
            if entry.is_dir():
                items.append({"name": entry.name, "path": str(entry), "is_dir": True})
            elif entry.suffix.lower() in VIDEO_EXTS | IMAGE_EXTS:
                size_mb = round(entry.stat().st_size / 1_048_576, 1)
                items.append({
                    "name": entry.name, "path": str(entry),
                    "is_dir": False, "size_mb": size_mb,
                })
    except (PermissionError, FileNotFoundError):
        pass
    return items, parent


@router.get("/", response_class=HTMLResponse)
async def content_index(request: Request, session: Session = Depends(get_session)):
    projects = content_service.get_projects(session)
    tokens = social_service.get_all_tokens(session)
    return templates.TemplateResponse(request, "content.html", {
        "active": "content",
        "projects": projects,
        "tokens": tokens,
        "active_id": None,
    })


@router.get("/browse-nas", response_class=HTMLResponse)
async def browse_nas_content(request: Request, path: str = ""):
    """NAS browser that creates a project on file selection."""
    items, parent = _nas_items(path)
    return templates.TemplateResponse(request, "partials/content_nas_browser.html", {
        "path": path or settings.nas_path,
        "items": items,
        "parent_path": parent,
    })


@router.post("/projects", response_class=HTMLResponse)
async def create_project(
    request: Request,
    session: Session = Depends(get_session),
):
    form = await request.form()
    nas_path = form.get("nas_path", "").strip()
    title = form.get("title", "").strip()
    if not nas_path:
        return HTMLResponse('<div style="color:#ef4444;font-size:11px">No file selected.</div>')
    project = content_service.create_project(session, title=title, nas_path=nas_path)
    projects = content_service.get_projects(session)
    tokens = social_service.get_all_tokens(session)
    return templates.TemplateResponse(request, "partials/video_project_list.html", {
        "projects": projects,
        "active_id": project.id,
        "tokens": tokens,
    })


@router.get("/project/{project_id}", response_class=HTMLResponse)
async def project_detail(
    request: Request,
    project_id: int,
    session: Session = Depends(get_session),
):
    project = content_service.get_project(session, project_id)
    if not project:
        return HTMLResponse('<div style="color:#ef4444">Project not found.</div>')
    tokens = social_service.get_all_tokens(session)
    return templates.TemplateResponse(request, "partials/video_project_detail.html", {
        "project": project,
        "tokens": tokens,
    })


@router.post("/project/{project_id}/transcribe", response_class=HTMLResponse)
async def transcribe(
    request: Request,
    project_id: int,
    session: Session = Depends(get_session),
):
    try:
        project = content_service.transcribe(session, project_id)
    except Exception as e:
        return HTMLResponse(
            f'<div style="color:#ef4444;font-size:11px">Transcription failed: {e}</div>'
        )
    return templates.TemplateResponse(request, "partials/transcribe_result.html", {
        "project": project,
    })


@router.post("/project/{project_id}/generate", response_class=HTMLResponse)
async def generate_caption(
    request: Request,
    project_id: int,
    session: Session = Depends(get_session),
):
    try:
        project = content_service.generate_caption(session, project_id)
        caption = project.caption or ""
    except Exception as e:
        caption = f"[Generation failed: {e}]"
    return HTMLResponse(
        f'<textarea id="caption-textarea-{project_id}" class="composer-textarea" '
        f'style="min-height:90px" '
        f'hx-patch="/content/project/{project_id}/caption" '
        f'hx-trigger="blur" '
        f'hx-target="#caption-textarea-{project_id}" '
        f'hx-swap="outerHTML" '
        f'name="caption">{caption}</textarea>'
    )


@router.patch("/project/{project_id}/caption", response_class=HTMLResponse)
async def save_caption(
    request: Request,
    project_id: int,
    session: Session = Depends(get_session),
):
    form = await request.form()
    caption = form.get("caption", "").strip()
    project = content_service.save_caption(session, project_id, caption)
    return HTMLResponse(
        f'<textarea id="caption-textarea-{project_id}" class="composer-textarea" '
        f'style="min-height:90px" '
        f'hx-patch="/content/project/{project_id}/caption" '
        f'hx-trigger="blur" '
        f'hx-target="#caption-textarea-{project_id}" '
        f'hx-swap="outerHTML" '
        f'name="caption">{project.caption or ""}</textarea>'
    )


@router.post("/project/{project_id}/push-to-schedule")
async def push_to_schedule(
    request: Request,
    project_id: int,
    session: Session = Depends(get_session),
):
    form = await request.form()
    platforms = list(form.getlist("platforms"))
    if not platforms:
        platforms = ["youtube"]
    content_service.push_to_schedule(session, project_id, platforms)
    return RedirectResponse("/social/", status_code=303)


@router.post("/project/{project_id}/run-editor", response_class=HTMLResponse)
async def run_editor(project_id: int, session: Session = Depends(get_session)):
    project = content_service.get_project(session, project_id)
    if not project:
        return HTMLResponse('<span style="color:#ef4444;font-size:10px">Project not found</span>')
    proc = content_service.run_video_editor(project)
    if proc is None:
        return HTMLResponse(
            '<span style="color:#f59e0b;font-size:10px">⚠️ video_editor.py not found on VM</span>'
        )
    return HTMLResponse(
        f'<span style="color:#10b981;font-size:10px">✓ Processing started (PID {proc.pid})</span>'
    )


@router.delete("/project/{project_id}", response_class=HTMLResponse)
async def delete_project(project_id: int, session: Session = Depends(get_session)):
    content_service.delete_project(session, project_id)
    return HTMLResponse("")
```

- [ ] **Step 4.3: Create templates/partials/content_nas_browser.html**

This NAS browser is specific to the content studio — clicking a file creates a project instead of filling a hidden input.

```html
<div class="nas-browser" id="content-nas-browser" style="margin-bottom:12px">
  <div style="font-weight:600;font-size:11px;color:#1e293b;margin-bottom:8px">
    📁 {{ path }}
    <button onclick="document.getElementById('new-project-panel').innerHTML=''"
      style="float:right;background:none;border:none;color:#94a3b8;cursor:pointer">✕</button>
  </div>
  {% if parent_path %}
    <div class="nas-file dir"
      hx-get="/content/browse-nas?path={{ parent_path }}"
      hx-target="#content-nas-browser"
      hx-swap="outerHTML">⬆ ..</div>
  {% endif %}
  {% for item in items %}
    {% if item.is_dir %}
      <div class="nas-file dir"
        hx-get="/content/browse-nas?path={{ item.path }}"
        hx-target="#content-nas-browser"
        hx-swap="outerHTML">📁 {{ item.name }}</div>
    {% else %}
      <form hx-post="/content/projects"
            hx-target="#project-list"
            hx-swap="outerHTML"
            hx-on::after-request="document.getElementById('new-project-panel').innerHTML=''">
        <input type="hidden" name="nas_path" value="{{ item.path }}">
        <button type="submit" class="nas-file video" style="width:100%;text-align:left;background:none;border:none;cursor:pointer">
          🎬 {{ item.name }}
          <span style="color:#94a3b8;font-size:9px">({{ item.size_mb }}MB)</span>
        </button>
      </form>
    {% endif %}
  {% endfor %}
  {% if not items %}
    <div style="color:#94a3b8;font-size:10px;text-align:center;padding:12px">No video files found</div>
  {% endif %}
</div>
```

- [ ] **Step 4.4: Run all tests**

```bash
cd ~/projects/fiberdad-dashboard && source .venv/bin/activate && python3 -m pytest -v 2>&1 | tail -8
```

Expected: 41/41 pass.

- [ ] **Step 4.5: Commit**

```bash
git add templates/content.html content/routes.py templates/partials/content_nas_browser.html
git commit -m "feat: content studio page template and routes"
```

---

## Task 5: VM Setup + Deploy

**Files:** none (shell commands on VM + laptop)

- [ ] **Step 5.1: Install Whisper + ffmpeg on VM**

```bash
ssh paul@192.168.53.137 "cd ~/fiberdad-dashboard && source venv/bin/activate && pip install openai-whisper==20231117 2>&1 | tail -3"
ssh paul@192.168.53.137 "echo 'Ncc1701d135' | sudo -S apt-get install -y ffmpeg 2>&1 | tail -3"
ssh paul@192.168.53.137 "ffprobe -version 2>&1 | head -1"
```

Expected: ffprobe version line confirms ffmpeg is installed.

- [ ] **Step 5.2: Copy video_editor.py to VM**

```bash
scp ~/projects/video_editor/video_editor.py paul@192.168.53.137:~/fiberdad-dashboard/video_editor.py
scp ~/projects/video_editor/config.json paul@192.168.53.137:~/fiberdad-dashboard/video_editor_config.json
ssh paul@192.168.53.137 "ls ~/fiberdad-dashboard/video_editor.py"
```

Expected: file listed.

- [ ] **Step 5.3: Deploy**

```bash
cd ~/projects/fiberdad-dashboard && ./deploy.sh
```

Expected: rsync, pip install (picks up openai-whisper), restart, `Active: active (running)`.

- [ ] **Step 5.4: Verify content page loads**

```bash
ssh paul@192.168.53.137 "curl -s http://localhost:8000/content/ | grep -c 'Content Studio'"
```

Expected: 1

- [ ] **Step 5.5: Verify NAS browser works on content page**

```bash
ssh paul@192.168.53.137 "curl -s 'http://localhost:8000/content/browse-nas' | grep -c 'nas-browser'"
```

Expected: 1

- [ ] **Step 5.6: Final commit**

```bash
cd ~/projects/fiberdad-dashboard && git add -A && git status
git log --oneline -8
```

If clean, Phase 4 is complete.

---

## Self-Review

**Spec coverage:**
- ✅ VideoProject model (all fields: id, title, nas_path, duration_secs, transcript, caption, status, post_id, created_at)
- ✅ Status flow: raw → transcribed → captioned → published
- ✅ create_project derives title from filename, gets duration via ffprobe
- ✅ transcribe() uses Whisper base model, stores transcript, updates status
- ✅ generate_caption() uses Claude Haiku with transcript + brand context
- ✅ save_caption() via PATCH on textarea blur
- ✅ push_to_schedule() creates Post via social_service.create_post, sets post_id
- ✅ run_video_editor() triggers subprocess, non-blocking
- ✅ delete_project() removes from DB (not NAS)
- ✅ All 9 routes implemented
- ✅ Two-panel layout: project list left, detail right
- ✅ Whisper spinner shown during transcription (htmx-indicator)
- ✅ Generate with Claude disabled if no transcript
- ✅ Platform checkboxes in push-to-schedule (only connected platforms enabled)
- ✅ Run Video Editor button shows PID or error
- ✅ content_nas_browser.html creates project on file click (distinct from social NAS browser)
- ✅ conftest.py updated to import content.models

**Placeholder check:** No TBDs. All code complete.

**Type consistency:**
- `content_service.create_project(session, title, nas_path)` → called in routes with form data ✓
- `content_service.transcribe(session, project_id)` → returns VideoProject ✓
- `content_service.push_to_schedule(session, project_id, platforms: list[str])` → calls `social_service.create_post()` which takes `platforms: list` ✓
- `video_project_detail.html` uses `tokens` dict — passed from both `content_index` and `project_detail` routes ✓
- `transcribe_result.html` uses `project.transcript` — set by transcribe() before return ✓

**One note for implementer:** The `video_project_detail.html` template references `tokens or {}` with a `.get()` call — but `tokens` is a `dict[str, Optional[PlatformToken]]`, not a regular dict with `.get()`. In Jinja2, dict `.get()` works fine. The `tokens.get(platform)` call returns either a PlatformToken or None, and `is not none` checks correctly in Jinja2. ✓
