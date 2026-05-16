# The Fiber Dad — Content Studio Design (Phase 4)

**Date:** 2026-05-16
**Sub-project:** 4 of 4 — Content Studio (replaces content stub)
**Status:** Approved, ready for implementation planning

---

## Overview

Post-production tracker for The Fiber Dad short-form videos. Paul films on his phone, drops footage to the NAS, then comes to the dashboard to: create a video project, run Whisper transcription, generate a polished caption with Claude (using the transcript as context), and push the caption + video to the Schedule page for publishing.

---

## Workflow

```
Film on phone → drop to NAS (/mnt/truenas/Videos for editing/)
  → dashboard: New Project → browse NAS → select file
  → click Transcribe → Whisper runs on VM → transcript stored
  → click Generate with Claude → transcript fed to Claude API → caption returned
  → edit caption if needed
  → Push to Schedule → creates Post record → lands in social composer ready to publish
  → (optional) Run Video Editor → triggers video_editor.py → adds branding + auto-captions
```

---

## Status Flow

```
Raw → Transcribed → Captioned → Published
```

| Status | Meaning |
|---|---|
| Raw | NAS file linked, no transcript yet |
| Transcribed | Whisper ran, transcript stored |
| Captioned | Claude generated a caption (may be edited) |
| Published | Pushed to Schedule and posted to platform |

---

## Architecture

### New Files

```
content/
├── models.py      CREATE — VideoProject model
├── service.py     CREATE — CRUD, Whisper transcription, Claude generation, video editor trigger
└── routes.py      REPLACE stub — 9 routes

templates/
├── content.html                        REPLACE stub — two-panel layout
└── partials/
    ├── video_project_item.html         CREATE — project list card
    ├── video_project_detail.html       CREATE — right panel (transcript + caption + actions)
    ├── video_project_list.html         CREATE — full left panel (HTMX swap target)
    └── transcribe_result.html          CREATE — transcript text after Whisper completes

static/style.css   EXTEND — content studio styles (project list, transcript panel)
tests/
└── test_content.py  CREATE — model + service tests
```

---

## Database Model

### VideoProject

```python
class VideoProject(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str                           # auto-derived from filename, editable
    nas_path: str                        # full path e.g. /mnt/truenas/Videos for editing/wifi.mp4
    duration_secs: Optional[int] = None  # video duration in seconds (from ffprobe)
    transcript: Optional[str] = None     # Whisper output text
    caption: Optional[str] = None        # generated or hand-written caption
    status: str = "raw"                  # "raw", "transcribed", "captioned", "published"
    post_id: Optional[int] = Field(default=None, foreign_key="post.id")  # linked Post
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
```

---

## Routes

| Method | Path | Description |
|---|---|---|
| GET | `/content/` | Two-panel page — project list + empty detail pane |
| POST | `/content/projects` | Create project from NAS path, return updated list |
| GET | `/content/project/{id}` | Return project detail partial (HTMX swap) |
| POST | `/content/project/{id}/transcribe` | Run Whisper, store transcript, return transcribe_result partial |
| POST | `/content/project/{id}/generate` | Call Claude API with transcript, store caption, return detail partial |
| PATCH | `/content/project/{id}/caption` | Save edited caption text |
| POST | `/content/project/{id}/push-to-schedule` | Create Post record linked to this project, redirect to /social/ |
| POST | `/content/project/{id}/run-editor` | Trigger video_editor.py subprocess on NAS file |
| DELETE | `/content/project/{id}` | Delete project (does not delete NAS file) |

---

## Service Layer (content/service.py)

### CRUD
- `create_project(session, title, nas_path) -> VideoProject` — derives title from filename if blank, gets duration via ffprobe
- `get_projects(session) -> list[VideoProject]` — ordered by created_at desc
- `get_project(session, project_id) -> Optional[VideoProject]`
- `delete_project(session, project_id) -> None`
- `save_caption(session, project_id, caption) -> VideoProject`

### Transcription
- `transcribe(session, project_id) -> VideoProject`
  - Runs `whisper` Python library on `project.nas_path`
  - Uses `base` model (fast, accurate enough for captions)
  - Stores result in `project.transcript`, sets status → `"transcribed"`
  - Returns updated project

### Caption Generation
- `generate_caption(session, project_id) -> VideoProject`
  - Calls Claude API (claude-haiku-4-5 for cost) with transcript + Fiber Dad brand context
  - Prompt: generate a short-form social caption with hook, value, CTA, 3-5 hashtags
  - Stores result in `project.caption`, sets status → `"captioned"`
  - Returns updated project

### Push to Schedule
- `push_to_schedule(session, project_id, platforms) -> Post`
  - Creates a `Post` record with caption as body, nas_path as media_path, platforms list
  - Sets `project.post_id = post.id`, `project.status = "published"`
  - Returns the created Post

### Video Editor
- `run_video_editor(project) -> subprocess.Popen`
  - Runs `~/fiberdad-dashboard/video_editor.py --file {nas_path}` as background subprocess
  - Returns the process (caller logs PID, doesn't block)
  - video_editor.py must be copied to VM as part of deployment

---

## UI Design

### Left Panel — Project List
- "+ New" button opens NAS browser partial (reuses social/nas_browser logic)
- Each project card: title, status badge, duration, date
- Click card → loads project detail in right panel via HTMX
- Active card highlighted with blue left border

### Right Panel — Project Detail
- **Header**: title + status badge + NAS path + duration
- **Transcript card**: shows transcript text if available; if not, shows "Transcribe" button
  - Clicking Transcribe → POST /transcribe → HTMX shows spinner → returns transcript text
  - Whisper runs synchronously (30-60s for a 1-min video) — spinner shown during wait
- **Caption card**: textarea with current caption; "✨ Generate with Claude" button above
  - Generate feeds transcript to Claude → fills textarea
  - Textarea is editable — changes saved via PATCH on blur or explicit Save button
- **Actions row**:
  - "📅 Push to Schedule" — small platform checkboxes (only connected platforms enabled, same as social composer) + button → creates Post with caption + nas_path → redirect to /social/
  - "🎬 Run Video Editor" — triggers video_editor.py in background, shows "Processing…" badge

---

## CSS Additions

New classes (added before @media block in static/style.css):
- `.content-layout` — two-column grid (200px left, 1fr right)
- `.project-card` — project list item with left border indicator
- `.project-card.active` — blue left border
- `.status-raw`, `.status-transcribed`, `.status-captioned`, `.status-published` — colored badges
- `.transcript-box` — scrollable transcript text area
- `.content-actions` — flex row of action buttons

---

## Note on video_editor.py

`video_editor.py` at `~/projects/video_editor/video_editor.py` on the laptop must be copied to the VM at `~/fiberdad-dashboard/video_editor.py` during deployment. It requires `ffmpeg`, `whisper`, `Pillow`, `numpy` installed on the VM. The "Run Video Editor" button is a convenience trigger — it runs in the background and outputs to the NAS output folder. Status tracking of the editor process is out of scope for Phase 4.

---

## Out of Scope (Phase 4)

- Real-time video editor progress tracking (process runs in background, no status polling)
- Video preview/playback in the browser
- Bulk transcription of multiple videos
- Editing the Whisper transcript before passing to Claude
- TikTok publishing (platform not supported yet)
