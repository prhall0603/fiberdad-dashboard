"""Mobile API: posts and phone video upload.

The upload-video endpoint lets the phone push a raw clip straight to the NAS and
auto-creates a Content Studio VideoProject so it shows up for transcription and
captioning.
"""
import json
from pathlib import Path

import aiofiles
from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlmodel import Session

from api.auth import get_current_user
from config import settings
from content import service as content_service
from database import get_session
from social import service as social_service

router = APIRouter(prefix="/api/v1/posts", tags=["api-posts"])


def _serialize(post) -> dict:
    return {
        "id": post.id,
        "title": post.title,
        "body": post.body,
        "platforms": json.loads(post.platforms) if post.platforms else [],
        "status": post.status,
        "media_path": post.media_path,
        "generated_by": post.generated_by,
        "scheduled_at": post.scheduled_at.isoformat() if post.scheduled_at else None,
        "created_at": post.created_at.isoformat() if post.created_at else None,
    }


@router.get("")
async def list_posts(
    limit: int = 20,
    session: Session = Depends(get_session),
    _: str = Depends(get_current_user),
):
    return [_serialize(p) for p in social_service.get_posts(session, limit=limit)]


@router.post("/upload-video")
async def upload_video(
    file: UploadFile = File(...),
    title: str = Form(""),
    session: Session = Depends(get_session),
    _: str = Depends(get_current_user),
):
    videos_dir = Path(settings.nas_path) / "content" / "videos"
    videos_dir.mkdir(parents=True, exist_ok=True)

    filename = Path(file.filename or "upload.mp4").name
    dest = videos_dir / filename
    # Avoid clobbering an existing file with the same name.
    counter = 1
    while dest.exists():
        dest = videos_dir / f"{dest.stem}_{counter}{dest.suffix}"
        counter += 1

    async with aiofiles.open(dest, "wb") as out:
        while chunk := await file.read(1024 * 1024):
            await out.write(chunk)

    project = content_service.create_project(
        session,
        title=title,
        nas_path=str(dest),
    )
    return {
        "status": "uploaded",
        "nas_path": str(dest),
        "project_id": project.id,
        "title": project.title,
    }
