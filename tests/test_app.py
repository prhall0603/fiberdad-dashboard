import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine, SQLModel

import crm.models  # noqa: F401
import social.models  # noqa: F401


@pytest.fixture(name="client")
def client_fixture():
    from main import app
    from database import get_session

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)

    def override_get_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()


def test_dashboard_returns_200(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Fiber Dad" in response.text


def test_crm_stub_returns_200(client):
    response = client.get("/crm/")
    assert response.status_code == 200


def test_social_stub_returns_200(client):
    response = client.get("/social/")
    assert response.status_code == 200


def test_content_stub_returns_200(client):
    response = client.get("/content/")
    assert response.status_code == 200
