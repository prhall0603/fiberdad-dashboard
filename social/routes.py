import json
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlmodel import Session

from config import settings
from database import get_session
from social import service as social_service
from templates_config import templates

router = APIRouter(prefix="/social", tags=["social"])

VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".m4v"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}

ANTHROPIC_CONTEXT = (
    "You are a social media content strategist for 'The Fiber Dad' — a local home IT services "
    "business in Knoxville, Tennessee. The brand persona is a trusted, friendly 'dad' neighbor "
    "who makes home technology simple. Services: WiFi/mesh, NAS/Plex, smart home, security cameras, "
    "computer repair. Audience: Knoxville homeowners 30-60. Write an engaging short-form caption "
    "with a hook, clear value, and call-to-action. Include 3-5 relevant hashtags. Keep it "
    "conversational, no jargon. Return only the caption text, nothing else."
)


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
                items.append({"name": entry.name, "path": str(entry), "is_dir": False, "size_mb": size_mb})
    except (PermissionError, FileNotFoundError):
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
    items, parent = _nas_items(path)
    return templates.TemplateResponse(request, "partials/nas_browser.html", {
        "path": path or settings.nas_path,
        "items": items,
        "parent_path": parent,
    })


@router.post("/generate", response_class=HTMLResponse)
async def generate_caption(request: Request):
    form = await request.form()
    topic = (form.get("topic") or "home networking tips").strip()
    try:
        import anthropic
        from dotenv import load_dotenv
        load_dotenv()
        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        msg = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=400,
            messages=[{
                "role": "user",
                "content": f"{ANTHROPIC_CONTEXT}\n\nTopic: {topic}"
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
    body = (form.get("body") or "").strip()
    topic = (form.get("topic") or body[:50] or "Untitled").strip()
    platforms_raw = list(form.getlist("platforms"))
    media_path = form.get("media_path") or None
    timing = form.get("timing", "now")
    scheduled_at_str = form.get("scheduled_at") or None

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
        has_errors = any(v.get("status") == "failed" for v in results.values())

    return templates.TemplateResponse(request, "partials/publish_result.html", {
        "results": results,
        "has_errors": has_errors,
    })


@router.post("/save-draft", response_class=HTMLResponse)
async def save_draft(request: Request, session: Session = Depends(get_session)):
    form = await request.form()
    body = (form.get("body") or "").strip()
    topic = (form.get("topic") or body[:50] or "Draft").strip()
    platforms_raw = list(form.getlist("platforms"))
    media_path = form.get("media_path") or None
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
