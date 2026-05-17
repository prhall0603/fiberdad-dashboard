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


def test_platform_token_create(session: Session):
    from social.models import PlatformToken

    token = PlatformToken(
        platform="facebook",
        access_token="encrypted_abc123",
        page_id="123456789",
        page_name="The Fiber Dad",
    )
    session.add(token)
    session.commit()
    session.refresh(token)
    assert token.id is not None
    assert token.platform == "facebook"
    assert token.page_name == "The Fiber Dad"


def test_platform_token_upsert(session: Session):
    from social.models import PlatformToken
    from social import service as social_service

    social_service.save_token(
        session,
        platform="facebook",
        access_token="token_v1",
        refresh_token=None,
        expires_at=None,
        page_id="111",
        page_name="Fiber Dad Page",
        scope="pages_manage_posts",
    )
    social_service.save_token(
        session,
        platform="facebook",
        access_token="token_v2",
        refresh_token=None,
        expires_at=None,
        page_id="111",
        page_name="Fiber Dad Page",
        scope="pages_manage_posts",
    )
    from sqlmodel import select
    tokens = session.exec(
        select(PlatformToken).where(PlatformToken.platform == "facebook")
    ).all()
    assert len(tokens) == 1
    assert tokens[0].access_token == "token_v2"


def test_encrypt_decrypt_roundtrip():
    import os
    os.environ["ENCRYPTION_KEY"] = "MO_1s1_b3KqnslDbzJHFO-ywWpJsVtwZXu9AWh_ykr0="
    from social import service as svc
    original = "my_secret_token_abc123"
    encrypted = svc.encrypt(original)
    assert encrypted != original
    assert svc.decrypt(encrypted) == original


def test_get_all_tokens_returns_all_platforms(session: Session):
    from social import service as svc
    tokens = svc.get_all_tokens(session)
    assert set(tokens.keys()) == {"facebook", "youtube", "linkedin", "google_calendar"}
    assert all(v is None for v in tokens.values())
