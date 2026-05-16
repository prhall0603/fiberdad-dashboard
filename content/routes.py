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
