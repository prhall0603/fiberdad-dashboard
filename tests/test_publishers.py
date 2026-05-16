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
