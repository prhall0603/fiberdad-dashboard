"""Mobile API: Content Studio video projects (transcribe + caption)."""
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from api.auth import get_current_user
from content import service
from content.models import VideoProject
from database import get_session

router = APIRouter(prefix="/api/v1/content", tags=["api-content"])


def _serialize(project: VideoProject) -> dict:
    return {
        "id": project.id,
        "title": project.title,
        "nas_path": project.nas_path,
        "duration_secs": project.duration_secs,
        "transcript": project.transcript,
        "caption": project.caption,
        "status": project.status,
        "post_id": project.post_id,
        "created_at": project.created_at.isoformat() if project.created_at else None,
    }


@router.get("/projects")
async def list_projects(
    session: Session = Depends(get_session),
    _: str = Depends(get_current_user),
):
    return [_serialize(p) for p in service.get_projects(session)]


@router.get("/projects/{project_id}")
async def get_project(
    project_id: int,
    session: Session = Depends(get_session),
    _: str = Depends(get_current_user),
):
    project = service.get_project(session, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return _serialize(project)


@router.post("/projects/{project_id}/transcribe")
async def transcribe_project(
    project_id: int,
    session: Session = Depends(get_session),
    _: str = Depends(get_current_user),
):
    if service.get_project(session, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    project = service.transcribe(session, project_id)
    return _serialize(project)


@router.post("/projects/{project_id}/caption")
async def caption_project(
    project_id: int,
    session: Session = Depends(get_session),
    _: str = Depends(get_current_user),
):
    if service.get_project(session, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    try:
        project = service.generate_caption(session, project_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _serialize(project)
