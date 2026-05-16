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
