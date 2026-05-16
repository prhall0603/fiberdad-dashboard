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
    if project.status == "raw":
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
    if project.status != "published":
        project.status = "captioned"
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


def push_to_schedule(
    session: Session,
    project_id: int,
    platforms: list,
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
    editor_path = Path.home() / "fiberdad-dashboard" / "video_editor.py"
    if not editor_path.exists():
        return None
    proc = subprocess.Popen(
        ["python3", str(editor_path), "--file", project.nas_path],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return proc
