from sqlmodel import SQLModel, create_engine, Session
from config import settings

engine = create_engine(settings.database_url, echo=settings.debug)


def get_session():
    with Session(engine) as session:
        yield session


def create_db_and_tables():
    SQLModel.metadata.create_all(engine)
