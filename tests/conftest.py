import pytest
from sqlmodel import Session, create_engine, SQLModel

# Import all models so SQLModel.metadata knows about them
import crm.models  # noqa: F401
import social.models  # noqa: F401
import content.models  # noqa: F401


@pytest.fixture(name="session")
def session_fixture():
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()
